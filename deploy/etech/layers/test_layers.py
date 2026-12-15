import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import patch_loader as m

SEARCH = "app/models/queries/work_packages/selects/property_select.rb"
EN = "config/locales/en.yml"
ZH = "config/locales/crowdin/zh-CN.yml"


class LayerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.profile = self.d / "profile.json"
        self.registry = json.loads((m.HERE / "approved.json").read_text())
        self.registry.update(json.loads((m.HERE / "fixtures/approved.json").read_text()))
        (self.d / "approved.json").write_text(json.dumps(self.registry))
        for base in (m.HERE, m.HERE / "fixtures"):
            for file in (base / "patches").glob("*.patch"):
                shutil.copy(file, self.d)

    def config(self, **kwargs):
        self.profile.write_text(json.dumps(kwargs))
        return m.read_config(self.profile)

    def test_defaults(self):
        self.assertEqual(m.read_config(), m.read_config(m.HERE / "default.json"))
        self.assertEqual(m.read_config()["extensions"], m.EXTENSIONS)
        self.assertIn("search-order.patch", m.read_config()["patches"])
        self.assertNotIn("example-zh.patch", m.read_config()["patches"])

    def test_exclude(self):
        cfg = self.config(exclude=["search-order.patch", "column-filters"])
        self.assertNotIn("search-order.patch", cfg["patches"])
        self.assertEqual(cfg["extensions"], ["employee-login"])
        self.assertEqual(self.config(patches=[], extensions=[])["patches"], [])

    def test_independent(self):
        with patch.object(m, "HERE", self.d):
            for exclude, expected in [([], {SEARCH, EN, ZH}), (["example-en.patch"], {SEARCH, ZH}),
                                      (["example-zh.patch", "search-order.patch"], {EN})]:
                result = m.build_patches(self.config(exclude=exclude)["patches"], directory=self.d)
                self.assertEqual(set(result), expected)
                if SEARCH in result:
                    self.assertIn(b"scheduling_mode_adjusted", result[SEARCH])

    def test_discovery(self):
        folder = self.d / "incoming"
        folder.mkdir()
        for locale in ("zh", "en"):
            shutil.copy(self.d / ("example-" + locale + ".patch"), folder)
        (self.d / "approved.json").write_text("{}")
        with patch.object(m, "HERE", self.d):
            names = self.config()["patches"]
            self.assertEqual(names, ["example-en.patch", "example-zh.patch"])
            outputs = m.build_patches(names)
            self.assertEqual(set(outputs), {EN, ZH})
            self.assertIn("工作包（OP18）".encode(), outputs[ZH])
            self.assertIn(b'Work packages (OP18)', outputs[EN])
            self.assertEqual(self.config(exclude=["example-en.patch"])["patches"], ["example-zh.patch"])
            with self.assertRaises(SystemExit):
                m.build_patches(names, source=lambda target: b"changed")
            (folder / "bad.patch").write_bytes((self.d / "search-order.patch").read_bytes())
            with self.assertRaises(SystemExit):
                m.build_patches(["bad.patch"])

    def test_legacy(self):
        self.assertEqual(self.config(patches=["a.patch", {"file": "b.patch"},
                                             {"file": "c.patch", "enabled": False}])["patches"],
                         ["a.patch", "b.patch"])

    def test_reject(self):
        (self.d / "new.patch").write_bytes(b"unknown")
        for name in ("new.patch", "../new.patch", "missing.patch"):
            with self.assertRaises(SystemExit):
                m.build_patches([name], directory=self.d)
        for items in (["a.patch", "a.patch"], [{"file": "a.patch", "enabled": "false"}]):
            with self.assertRaises(SystemExit):
                self.config(patches=items)

    def test_conflict(self):
        with self.assertRaisesRegex(SystemExit, "Extension conflict"):
            m.build_patches(["search-order.patch"], [Path("/app/app/models")])
        with self.assertRaisesRegex(SystemExit, "Base or patch order conflict"):
            m.build_patches(["search-order.patch"], source=lambda target: b"changed")

    def test_protected(self):
        for target in ("../wrong.rb", "app/models/enterprise_token.rb", "config/initializers/test.rb"):
            registry = {m.sha(b"x"): {"version": "18.0.2", "files": {target: {}}}}
            with self.assertRaises(SystemExit):
                m.review(b"x", registry)


if __name__ == "__main__":
    unittest.main()
