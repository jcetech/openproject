#!/usr/bin/env python3
from batch import discover_release, verified_inputs
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
IMAGE = "openproject/openproject:18.0.2-slim"
IMAGE_ID = "sha256:32b1a066a73bfddb192003f64f5883562cfa15fcfbdd492622fec5b4046702d0"
DEFAULT = {"edition": "community"}
EXTENSIONS = ["employee-login", "column-filters"]


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*cmd, cwd=ROOT):
    return subprocess.check_output(cmd, cwd=cwd)


def discover():
    folder = HERE / "incoming"
    require(not folder.is_symlink(), "Invalid incoming directory")
    if not folder.exists():
        return []
    require(folder.is_dir(), "Invalid incoming directory")
    return enabled_names(sorted(f.name for f in folder.iterdir() if f.name.endswith(".patch")))


def apply_labels(data, outputs, reserved, source):
    # Treat uploaded diffs as data. Only replace existing, single-line UI label values.
    lines = data.decode("utf-8").splitlines()
    removed, added, target = [], [], None
    headers = []
    for line in lines:
        if line.startswith("--- a/"):
            headers.append(line[6:])
        elif line.startswith("+++ b/"):
            target = line[6:]
            headers.append(target)
        elif line.startswith("-"):
            removed.append(line[1:])
        elif line.startswith("+"):
            added.append(line[1:])
        else:
            require(line.startswith(("diff --git ", "index ", "@@ ", " ")), "Invalid diff")
    require(target and headers == [target, target] and
            re.fullmatch(r"config/locales/(?:en|crowdin/[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?)\.yml", target),
            "Only a single server locale file is supported per incoming patch")
    full = Path("/app") / target
    require(not any(full == p or p in full.parents or full in p.parents for p in reserved),
            "Extension conflict")
    require(0 < len(removed) == len(added) <= 500, "Invalid label change count")
    base = outputs[target] if target in outputs else source(target)
    content = base.decode("utf-8").splitlines(keepends=True)
    replacements = {}
    pattern = re.compile(r'(  label_[a-z0-9_]+: )("?)([\w\u3400-\u9fff][\w .，。()（）/、-]{0,180})\2')
    for old, new in zip(removed, added):
        a, b = pattern.fullmatch(old), pattern.fullmatch(new)
        require(a and b and a[1] == b[1] and a[1] not in replacements
                and not re.search(r"auth|license|enterprise|password|token|permission|login|security", a[1]),
                "Only plain UI labels with unchanged keys are accepted")
        replacements[a[1]] = (old, a[1] + '"' + b[3] + '"')
    for i, line in enumerate(content):
        key = line.partition(": ")[0] + ": "
        if key in replacements:
            old, new = replacements.pop(key)
            require(line.rstrip("\r\n") == old, "Label context mismatch: " + key)
            content[i] = new + line[len(old):]
    require(not replacements, "Missing label")
    outputs[target] = "".join(content).encode("utf-8")


def read_config(path=None):
    raw = json.loads(path.read_text()) if path else DEFAULT.copy()
    require(isinstance(raw, dict) and set(raw) <= {"edition", "patches", "extensions", "exclude"},
            "Invalid profile keys")
    edition_name = raw.get("edition", "community")
    require(edition_name in ("community", "trial", "paid"), "Unknown edition")
    registry = json.loads((HERE / "approved.json").read_text())
    defaults = [spec["file"] for spec in registry.values()]
    names = enabled_names(raw.get("patches", defaults))
    signed = [spec["file"] for spec in discover_release(HERE, "18.0.2").values()]
    require(not set(signed) & set(defaults + names), "Duplicate release name")
    names.extend(signed)
    incoming = discover()
    require(not set(incoming) & set(defaults + names), "Duplicate incoming name")
    names.extend(incoming)
    extensions = raw.get("extensions", EXTENSIONS)
    exclude = raw.get("exclude", [])
    for items in (extensions, exclude):
        require(isinstance(items, list) and all(isinstance(i, str) for i in items)
                and len(set(items)) == len(items), "Invalid or duplicate entry")
    require(set(extensions) <= set(EXTENSIONS), "Unknown extension")
    require(set(exclude) <= set(defaults + names + EXTENSIONS), "Unknown exclusion")
    return {"edition": edition_name, "patches": [n for n in names if n not in exclude],
            "extensions": [n for n in extensions if n not in exclude]}


def enabled_names(items):
    require(isinstance(items, list), "patches must be an array")
    seen, enabled = set(), []
    for item in items:
        if isinstance(item, str):  # An explicit filename in the old profile was enabled.
            item = {"file": item, "enabled": True}
        require(isinstance(item, dict) and set(item) <= {"file", "enabled"}, "Invalid patch entry")
        name = item.get("file")
        require(isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_-]+\.patch", name),
                "Invalid patch filename")
        require(name not in seen, "Duplicate patch " + name)
        seen.add(name)
        active = item.get("enabled", True)
        require(type(active) is bool, "enabled must be boolean")
        if active:
            enabled.append(name)
    return enabled


def checked_file(directory, name):
    path = directory / name
    require(not directory.is_symlink() and not path.is_symlink() and path.is_file()
            and path.stat().st_size <= 2097152, "Invalid patch file " + name)
    return path.read_bytes()


def image_file(target):
    return run("docker", "run", "--rm", "--network=none", "--read-only", "--entrypoint",
               "cat", IMAGE_ID, "/app/" + target)


def review(data, registry):
    record = registry.get(sha(data))
    require(record and record.get("version") == "18.0.2", "Unreviewed patch or wrong version")
    files = record.get("files")
    require(isinstance(files, dict) and files, "Missing target metadata")
    for path, spec in files.items():
        require(re.fullmatch(r"(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)+", path),
                "Unsafe path")
        require(all(isinstance(spec.get(k), str) and re.fullmatch("[0-9a-f]{64}", spec[k])
                    for k in ("base", "result")), "Missing fingerprint")
        require(not re.search(r"auth|token|enterprise|permission|password|session|license|initializer|secret",
                              path, re.I), "Protected target")
        require(path.startswith(("config/locales/", "public/", "app/models/queries/work_packages/",
                                 "app/views/work_packages/", "app/components/work_packages/")),
                "Target outside reviewed areas")
    return files


def build_patches(items, reserved=(), directory=HERE / "patches", source=image_file):
    names = enabled_names(items)
    if not names:
        return {}
    registry = json.loads((HERE / "approved.json").read_text())
    release = discover_release(HERE, "18.0.2")
    skipped = {r["file"] for r in release.values()} - set(names)
    signed = verified_inputs(HERE, "18.0.2", skipped)
    require(not set(signed) & (set(discover()) | {r["file"] for r in registry.values()}),
            "Ambiguous release name")
    outputs = {}
    hashes = set()
    for name in names:
        if name in discover():
            apply_labels(checked_file(HERE / "incoming", name), outputs, reserved, source)
            continue
        if name in signed:
            data, spec = signed[name]
            registry[sha(data)] = spec
        else:
            data = checked_file(directory, name)
        require(sha(data) not in hashes, "Duplicate patch contents")
        hashes.add(sha(data))
        files = review(data, registry)
        with tempfile.TemporaryDirectory() as tmp:
            for target, spec in files.items():
                full = Path("/app") / target
                require(not any(full == p or p in full.parents or full in p.parents for p in reserved),
                        "Extension conflict: " + target)
                base = outputs[target] if target in outputs else source(target)
                require(sha(base) == spec["base"], "Base or patch order conflict: " + target)
                dest = Path(tmp) / target
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(base)
            for options in (["--check"], []):
                subprocess.run(["git", "apply", "--whitespace=error", *options, "-"],
                               cwd=tmp, input=data, check=True)
            actual = set()
            for path in Path(tmp).rglob("*"):
                require(not path.is_symlink(), "Symlink in patch")
                if not path.is_dir():
                    actual.add(path.relative_to(tmp).as_posix())
            require(actual == set(files), "Unexpected patch targets")
            for target, spec in files.items():
                result = (Path(tmp) / target).read_bytes()
                require(sha(result) == spec["result"], "Unexpected result: " + target)
                outputs[target] = result
    return outputs
