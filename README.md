# Split Audit

[Report a problem](https://github.com/zhouzhidong3-hash/split-audit/issues/new?template=report.yml) · English or 中文. Do not attach dataset images, HTML reports, label contents, hashes, or private filenames.

[简体中文](README.zh-CN.md) · [Test runs](../../actions/workflows/tests.yml)

Catch train/validation overlap even when filenames differ. Exact pixel matches, possible resized copies and conflicting captions go into separate fields. The scanner never moves your files. This is an early CLI release.

![Synthetic review card showing a resized copy with different text labels](docs/synthetic-example.png)

## Try the offline review

    python -m pip install -r requirements.txt
    python demo.py demo.html

Open demo.html locally. It uses six generated images and needs no personal data. Filter by label issues, exact copies or possible matches. Expand a group for every relative path and label fingerprint. A card previews two representatives. Warnings apply to the entire group. Label fingerprints are shortened on cards. The full list distinguishes hashes with similar prefixes.

    python split_audit.py data --near --report report.json --review private.html

Use two new output paths outside the dataset. The HTML is optional, script-free and self-contained. **It contains thumbnails and relative paths. Keep it private.** Text labels are represented by hashes. Previews are resized and flattened on a light background. If pixels changed since scanning, the affected thumbnail is withheld. Rescan if you edit the dataset.

By default up to 50 groups appear, prioritizing label conflicts, then partial labels. Filters apply to the displayed groups only. Use --review-limit 100 for more. The cap does not limit JSON or detection. If the audit returns 1, check the reports for findings. Exit 2 means the scan or output needs attention.

## Synthetic benchmark

    python -m pip install -r requirements.txt
    python benchmark.py 100

For a real dataset, use the following layout. Direct children must represent splits, not classes.

    data/
      train/cat.png
      train/cat.txt
      val/animals/copy.jpg
      val/animals/copy.txt

## Scan your data

Use Python 3.12+ and Pillow. Point the tool at a folder whose immediate children are dataset splits, for example data/train and data/val. It searches nested JPG, PNG, WebP and BMP files and optional same-stem UTF-8 text labels.

    python split_audit.py data --report report.json
    python -m unittest -v

Exit 0 means no detected cross-split duplicates or label conflicts. Exit 1 flags overlapping splits, inconsistent labels or partially labeled copies. Exit 2 indicates invalid input, unreadable data or fewer than two usable splits. Review the report before taking action. Reports include relative names and hashes. Do not publish them without review.

Matching compares EXIF-oriented decoded RGBA pixels plus dimensions. It will miss visually similar recompressed or cropped copies. Text labels are compared after stripping outer whitespace. Different labels can be intentional. Animated files are flagged for review. Use a trusted local input tree.

## Recompressed copies

    python -m pip install Pillow
    python split_audit.py data --near --report review.json
    python split_audit.py data --fail-on-near --report strict.json
    python benchmark.py 100

Use a new report name for each run. --near adds review candidates but preserves the exact audit exit code. --fail-on-near also exits 1 for candidates. Check the left and right lists in near_candidates. They group paths by exact decoded content, and may include several copies per side. Compare label_conflict and partial_labels before moving any data. The JSON excludes label contents and image data.

The optional shortlist compares 240 gradient bits and 16x16 thumbnails. It allows up to 14 bit differences, a maximum per-channel mean absolute difference of 8 on a 0–255 scale and at most 3% aspect ratio variation. Low-detail images with all channel standard deviations below 4 are excluded from this stage and counted in low_detail_unique_skipped. Exact scanning still covers them. Crops, mirrors and substantial edits can be missed. Similar layouts can trigger false positives. Large groups of similar images can cost quadratic time and report space.

The synthetic benchmark measures resized JPEG variants of deterministic drawings, not real-world accuracy. Run from the project directory. No model, cloud account or GPU is required.
