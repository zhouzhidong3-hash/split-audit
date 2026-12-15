import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from benchmark import sample
from review import write_review
from split_audit import audit


class SourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "data"
        self.mapping = self.folder / "sources.csv"
        self.rows = [("train/clip & 1.png", "A,private"), ("val/帧.png", "A,private"),
                     ("test/later.png", "B")]
        for seed, (name, _) in enumerate(self.rows):
            file = self.root / name
            file.parent.mkdir(parents=True)
            sample(seed).save(file)
        self.save(self.rows)

    def save(self, rows):
        with self.mapping.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["path", "source"])
            writer.writerows(rows)

    def test_unrelated_pixels_and_stable_order(self):
        plain = audit(self.root, near=True)
        self.assertNotIn("sources", plain)
        self.assertEqual(plain["near_candidates"], [])
        self.assertEqual(plain["duplicates"], [])
        report = audit(self.root, near=True, source_map=self.mapping)
        self.assertEqual(report["sources"]["total"], 2)
        shared, = report["sources"]["shared"]
        self.assertEqual(shared["splits"], ["train", "val"])
        self.assertEqual([row["path"] for row in shared["files"]], [r[0] for r in self.rows[:2]])
        self.save(reversed(self.rows))
        self.assertEqual(audit(self.root, near=True, source_map=self.mapping), report)
        html = self.folder / "private.html"
        write_review(self.root, report, html)
        page = html.read_text(encoding="utf8")
        self.assertIn("Shared sources: 1 of 2", page)
        self.assertIn("clip &amp; 1.png", page)
        self.assertNotIn("A,private", page + json.dumps(report))

    def test_strict_coverage(self):
        for rows in [self.rows[:-1], self.rows + self.rows[:1],
                     self.rows + [("../unrelated.png", "B")],
                     [(self.rows[0][0], "   "), *self.rows[1:]]]:
            self.save(rows)
            with self.assertRaises(ValueError):
                audit(self.root, source_map=self.mapping)
        for text in ['path,source\n"unterminated', 'image,video\n']:
            self.mapping.write_text(text, encoding="utf8")
            with self.assertRaises(ValueError):
                audit(self.root, source_map=self.mapping)

    def test_yolo_layouts(self):
        for layout in ["images-first", "split-first"]:
            root = self.folder / layout
            rows = []
            for i, split in enumerate(["train", "val", "test"]):
                rel = f"images/{split}/a.jpg" if layout == "images-first" else f"{split}/images/a.jpg"
                target = root / rel
                target.parent.mkdir(parents=True)
                sample(i).save(target)
                rows.append((rel, "same"))
            self.save(rows)
            result = audit(root, layout=layout, source_map=self.mapping, yolo_boxes=True)
            self.assertEqual(result["errors"], [])
            self.assertEqual(result["sources"]["shared"][0]["splits"], ["test", "train", "val"])

    def test_exit_codes(self):
        for code, rows in [(1, self.rows), (0, [(name, str(i)) for i, (name, _) in enumerate(self.rows)]),
                           (2, self.rows[1:])]:
            self.save(rows)
            output = self.folder / f"{code}.json"
            run = subprocess.run([sys.executable, "split_audit.py", self.root,
                                  "--source-map", self.mapping, "--report", output], capture_output=True)
            self.assertEqual(run.returncode, code, run.stderr)
            self.assertEqual(output.exists(), code != 2)
