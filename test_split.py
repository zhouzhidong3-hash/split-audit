import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from split_audit import audit


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "data"
        self.a = self.root / "train" / "cat.png"
        self.b = self.root / "val" / "nested" / "other.bmp"
        for p in (self.a, self.b):
            p.parent.mkdir(parents=True)
            Image.new("RGB", (32, 32), "navy").save(p)

    def run_cli(self, code):
        report = self.root.parent / "result.json"
        cmd = [sys.executable, "split_audit.py", str(self.root), "--report", str(report)]
        self.assertEqual(subprocess.run(cmd).returncode, code)
        return json.loads(report.read_text(encoding="utf8"))

    def test_cross_format_labels(self):
        self.a.with_suffix(".txt").write_text("cat")
        self.b.with_suffix(".txt").write_text("dog")
        result = self.run_cli(1)
        self.assertTrue(result["duplicates"][0]["label_conflict"])
        self.assertEqual(result["cross_split_groups"], 1)
        self.assertNotIn(str(self.root), str(result))

    def test_missing_label(self):
        self.a.with_suffix(".txt").write_text("bird")
        self.assertTrue(audit(self.root)["duplicates"][0]["partial_labels"])

    def test_same_split(self):
        self.b.rename(self.a.with_name("copy.bmp"))
        result = self.run_cli(2)
        self.assertFalse(result["duplicates"][0]["cross_split"])

    def test_unreadable_directory(self):
        from unittest.mock import patch

        def inaccessible(folder, onerror):
            onerror(PermissionError(13, "denied", str(folder)))
            return iter(())

        with patch("split_audit.os.walk", side_effect=inaccessible):
            errors = audit(self.root)["errors"]
        self.assertEqual({x["path"] for x in errors}, {"train", "val"})
        self.assertTrue(all(x["error"] == "PermissionError" for x in errors))

    def test_corrupt(self):
        self.b.write_bytes(b"bad")
        self.assertEqual(len(self.run_cli(2)["errors"]), 1)

    def test_shape(self):
        Image.new("RGB", (16, 64), "navy").save(self.b)
        self.assertEqual(self.run_cli(0)["duplicates"], [])
