import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from batch import verified_inputs


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "releases"
        self.folder.mkdir()

    def test_empty(self):
        self.assertEqual(verified_inputs(self.root, "18.0.2"), {})

    def test_unsigned(self):
        (self.folder / "one.patch").write_bytes(b"sample")
        with self.assertRaises(ValueError):
            verified_inputs(self.root, "18.0.2")

    @unittest.skipUnless(shutil.which("gpg") and shutil.which("gpgv"), "GnuPG unavailable")
    def test_signed_batch(self):
        home = self.root / "test-key"
        home.mkdir(mode=0o700)
        gpg = ["gpg", "--homedir", str(home), "--batch", "--pinentry-mode", "loopback", "--passphrase", ""]
        self.addCleanup(subprocess.call, ["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"])
        subprocess.check_call(gpg + ["--quick-generate-key", "Fixture <test@example.invalid>", "ed25519", "sign", "1d"])
        (self.root / "publisher.gpg").write_bytes(subprocess.check_output(gpg + ["--export"]))
        records = {}
        for name in ("a.patch", "b.patch"):
            data = name.encode()
            (self.folder / name).write_bytes(data)
            records[hashlib.sha256(data).hexdigest()] = dict(file=name, version="18.0.2", files={"sample": {}})
        manifest = self.folder / "release.json"
        manifest.write_text(json.dumps(records))
        subprocess.check_call(gpg + ["--output", str(self.folder / "release.sig"), "--detach-sign", str(manifest)])
        self.assertEqual(list(verified_inputs(self.root, "18.0.2")), ["a.patch", "b.patch"])
        self.assertEqual(list(verified_inputs(self.root, "18.0.2", ["a.patch"])), ["b.patch"])
        with self.assertRaises(ValueError):
            verified_inputs(self.root, "18.0.3")
        (self.folder / "a.patch").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Modified"):
            verified_inputs(self.root, "18.0.2")
        manifest.write_bytes(manifest.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "signature"):
            verified_inputs(self.root, "18.0.2")


if __name__ == "__main__":
    unittest.main()
