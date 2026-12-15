import base64
from io import BytesIO
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from PIL import Image
from demo import make_demo
from review import write_review
from split_audit import audit


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "data"
        self.root.mkdir()
        self.out = self.root.parent / "review.html"
        self.result = make_demo(self.root)

    def render(self, limit=50):
        write_review(self.root, self.result, self.out, limit)
        return self.out.read_text(encoding="utf8")

    def test_gallery(self):
        page = self.render()
        self.assertEqual(page.count("<article "), 3)
        self.assertIn("Label issues (2)", page)
        self.assertLess(page.index("Label conflict"), page.index("Missing label"))
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("<script", page)
        self.assertNotIn(str(self.root), page)
        self.assertNotIn("square", page)
        cards = re.findall("<figure>(.*?)</figure>", page, re.S)
        self.assertEqual(len(cards), 3)
        for card in cards:
            ET.fromstring(card)
            images = re.findall('href="data:image/jpeg;base64,([^"]+)"', card)
            self.assertEqual(len(images), 2)
            for data in images:
                with Image.open(BytesIO(base64.b64decode(data))) as im:
                    self.assertLessEqual(im.width, 600)
                    self.assertFalse(im.getexif())
                    im.verify()

    def test_cap_and_refusal(self):
        page = self.render(1)
        self.assertIn("Showing 1 of 3", page)
        self.assertEqual(page.count("<article "), 1)
        with self.assertRaises(FileExistsError):
            self.render()

    def test_changed_after_scan(self):
        p = self.root / "train" / "bubbles.png"
        Image.new("RGB", (30, 30)).save(p)
        self.assertIn("Changed or unreadable", self.render())

    def test_many_copies_and_escaping(self):
        p = self.root / "train" / "a&b.png"
        p.write_bytes((self.root / "val" / "copy.png").read_bytes())
        self.result = audit(self.root)
        page = self.render()
        self.assertIn("All 3 files", page)
        self.assertIn("train/a&amp;b.png", page)
        self.assertIn("Near matching was off", page)
        self.assertIn(">copy.png<", page)

    def test_cli_output_conflicts(self):
        dest = self.root.parent / "report.json"
        cmd = [sys.executable, "split_audit.py", str(self.root), "--report", str(dest), "--review"]
        for path in (dest, self.root / "inside.html"):
            proc = subprocess.run(cmd + [str(path)], capture_output=True)
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(dest.exists())
            self.assertFalse(path.exists())
        proc = subprocess.run(cmd + [str(self.out), "--near"], capture_output=True)
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(self.out.exists())
        self.assertNotIn("base64", dest.read_text(encoding="utf8"))

    def test_incomplete_scan(self):
        self.result["errors"].append(dict(path="bad", error="OSError"))
        self.assertIn("Incomplete scan", self.render())
