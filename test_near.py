import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from benchmark import sample
from split_audit import audit


class NearTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "data"
        self.a = self.root / "train" / "a.png"
        self.b = self.root / "val" / "b.jpg"
        self.a.parent.mkdir(parents=True)
        self.b.parent.mkdir()
        im = sample(71)
        im.save(self.a)
        im.resize((160, 120)).save(self.b, quality=75)

    def test_modes(self):
        for i, (flags, code) in enumerate([([], 0), (["--near"], 0), (["--fail-on-near"], 1)]):
            dest = self.root.parent / f"{i}.json"
            cmd = [sys.executable, "split_audit.py", str(self.root), "--report", str(dest), *flags]
            self.assertEqual(subprocess.run(cmd).returncode, code)
            data = json.loads(dest.read_text(encoding="utf8"))
            if flags:
                self.assertEqual(len(data["near_candidates"]), 1)
            else:
                self.assertNotIn("near_candidates", data)

    def test_conflict(self):
        self.a.with_suffix(".txt").write_text("one")
        self.b.with_suffix(".txt").write_text("two")
        result = audit(self.root, near=True)
        self.assertTrue(result["near_candidates"][0]["label_conflict"])
        self.assertEqual(result["duplicates"], [])

    def test_same_split(self):
        self.b.rename(self.a.parent / "b.jpg")
        self.assertFalse(audit(self.root, near=True)["near_candidates"])

    def test_flat(self):
        Image.new("RGB", (64, 64), (182, 100, 90)).save(self.a)
        Image.new("RGB", (64, 64), (186, 100, 90)).save(self.b)
        result = audit(self.root, near=True)
        self.assertFalse(result["near_candidates"])
        self.assertEqual(result["low_detail_unique_skipped"], 2)
        self.b.with_suffix(".png").write_bytes(self.a.read_bytes())
        self.assertEqual(audit(self.root, near=True)["cross_split_groups"], 1)

    def test_transparency(self):
        im = sample(71)
        im.putalpha(128)
        im.save(self.a)
        self.assertFalse(audit(self.root, near=True)["near_candidates"])
