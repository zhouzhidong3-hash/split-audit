import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from layouts import boxes
from split_audit import audit


class LayoutTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "dataset"

    def make(self, layout):
        self.labels = []
        self.images = []
        for name in ["train", "val"]:
            def directory(kind):
                return self.root / kind / name if layout == "images-first" else self.root / name / kind
            image = directory("images") / "scene" / "sample.png"
            label = directory("labels") / "scene" / "sample.txt"
            image.parent.mkdir(parents=True)
            label.parent.mkdir(parents=True)
            Image.new("RGB", (80, 40), "brown").save(image)
            label.write_text("0 0.4 .4 .1 .2\n1 0.8 .8 .2 .3")
            self.images.append(image)
            self.labels.append(label)

    def test_both_layouts(self):
        for layout in ("images-first", "split-first"):
            self.root = self.root / layout
            self.make(layout)
            self.labels[1].write_text("1 0.80 .8 .2 .3\n0 4e-1 0.4 .1 .20")
            report = audit(self.root, layout=layout, yolo_boxes=True)
            self.assertEqual(report["counts"], {"train": 1, "val": 1})
            self.assertEqual(report["label_stats"]["train"]["labeled"], 1)
            self.assertEqual(report["cross_split_groups"], 1)
            self.assertFalse(report["duplicates"][0]["label_conflict"])
            self.assertTrue(audit(self.root, layout=layout)["duplicates"][0]["label_conflict"])
            self.labels[1].write_text("2 .5 .5 .2 .3")
            self.assertTrue(audit(self.root, layout=layout, yolo_boxes=True)["duplicates"][0]["label_conflict"])

    def test_absent_or_empty(self):
        self.make("split-first")
        self.labels[0].unlink()
        self.labels[1].write_text("")
        result = audit(self.root, layout="split-first", yolo_boxes=True)
        self.assertFalse(result["errors"])
        self.assertEqual(result["label_stats"]["train"]["absent"], 1)
        self.assertEqual(result["label_stats"]["val"]["empty"], 1)
        self.assertTrue(result["duplicates"][0]["partial_labels"])

    def test_bad_box_preserves_leak(self):
        self.make("images-first")
        self.labels[0].write_text("0 .5 .5 .1 .1\n0 nan .4 .1 .1")
        out = self.root.parent / "data.json"
        cmd = [sys.executable, "split_audit.py", str(self.root), "--layout", "images-first",
               "--yolo-boxes", "--report", str(out)]
        self.assertEqual(subprocess.run(cmd).returncode, 2)
        result = json.loads(out.read_text(encoding="utf8"))
        self.assertEqual(result["cross_split_groups"], 1)
        self.assertEqual(result["label_stats"]["train"]["invalid"], 1)
        self.assertIn("line 2", result["errors"][0]["error"])
        self.assertNotIn("nan", out.read_text(encoding="utf8"))

    def test_bad_formats(self):
        for row in ["-1 .5 .5 .2 .2", "1 0 2 .1 .1", "2 .1 .2 0 .1", "1 inf 0 .1 .1",
                    "0 .5 .5 .2", "a .2 .2 .3 .2", "1 .5 .5 .1 .1 .3", "1 .5 .5 -.2 .1"]:
            with self.assertRaises(ValueError):
                boxes(row)

    def test_distinct_precisions_and_counts(self):
        first = "0 .40 .40 .10 .20"
        self.assertNotEqual(boxes(first), boxes(first + "\n" + first))
        self.assertNotEqual(boxes(first), boxes("0 .400000000000000000000000001 .40 .10 .20"))

    def test_shared_stem(self):
        self.make("split-first")
        Image.new("RGB", (40, 20), "green").save(self.images[0].with_suffix(".jpg"))
        result = audit(self.root, layout="split-first")
        self.assertEqual(result["errors"][0]["error"], "AmbiguousLabel")

    def test_no_adjacent_fallback(self):
        self.make("images-first")
        self.labels[0].unlink()
        self.images[0].with_suffix(".txt").write_text("incorrect fallback")
        result = audit(self.root, layout="images-first")
        self.assertEqual(result["label_stats"]["train"]["absent"], 1)

    def test_html_label_coverage(self):
        from review import write_review
        self.make("images-first")
        for label in self.labels:
            label.unlink()
        result = audit(self.root, layout="images-first")
        out = self.root.parent / "report.html"
        write_review(self.root, result, out)
        html = out.read_text(encoding="utf8")
        self.assertIn("No readable label files", html)
        self.assertIn("1 absent", html)

    def test_linked_directory(self):
        self.make("images-first")
        parent = self.labels[0].parent
        real = parent.with_name("elsewhere")
        parent.rename(real)
        try:
            parent.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("Creating symbolic links is unavailable")
        result = audit(self.root, layout="images-first")
        self.assertEqual(result["label_stats"]["train"]["invalid"], 1)
        self.assertEqual(result["errors"][0]["error"], "ValueError")
