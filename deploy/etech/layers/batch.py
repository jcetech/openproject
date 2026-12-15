"""Discover release patches, authenticate one publisher manifest and verify each input."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate manifest key")
        result[key] = value
    return result


def regular(path, limit):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError("Missing or unsafe input: " + path.name)
    data = path.read_bytes()
    if not data or len(data) > limit:
        raise ValueError("Invalid input size: " + path.name)
    return data


def verify(manifest, signature, keyring):
    # Only the administrator's independent keyring is trusted. Verify the bytes parsed below.
    with tempfile.TemporaryDirectory() as home:
        key = Path(home) / "trusted.gpg"
        key.write_bytes(regular(keyring, 4194304))
        sig = Path(home) / "release.sig"
        sig.write_bytes(signature)
        result = subprocess.run(["gpgv", "--homedir", home, "--keyring", str(key), str(sig), "-"],
                                input=manifest, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode:
            raise ValueError("Invalid release signature")


def discover_release(root, version):
    folder = root / "releases"
    if folder.is_symlink():
        raise ValueError("Unsafe release directory")
    if not folder.exists():
        return {}
    if not folder.is_dir():
        raise ValueError("Not a release directory")
    names = {f.name for f in folder.iterdir() if f.name.endswith(".patch")}
    if not names and not (folder / "release.json").exists():
        return {}
    data = regular(folder / "release.json", 1048576)
    verify(data, regular(folder / "release.sig", 65536), root / "publisher.gpg")
    records = json.loads(data, object_pairs_hook=unique_pairs)
    if not isinstance(records, dict) or not records or len(records) > 128:
        raise ValueError("Invalid patch list")
    seen = set()
    for digest, spec in records.items():
        if not re.fullmatch("[0-9a-f]{64}", digest) or not isinstance(spec, dict):
            raise ValueError("Invalid patch digest or record")
        name = spec.get("file")
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.patch", name) or name in seen:
            raise ValueError("Invalid or duplicate patch name")
        if spec.get("version") != version or not isinstance(spec.get("files"), dict) or not spec["files"]:
            raise ValueError("Incorrect patch version or missing targets")
        seen.add(name)
    if seen != names:
        raise ValueError("Release files do not match signed inventory")
    return records


def verified_inputs(root, version, excluded=()):
    records = discover_release(root, version)
    inputs = {}
    for digest, spec in records.items():
        name = spec["file"]
        if name in excluded:
            continue
        data = regular(root / "releases" / name, 2097152)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Modified patch: " + name)
        inputs[name] = (data, spec)
    return inputs
