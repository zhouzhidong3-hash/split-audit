"""Audit split folders for decoded duplicates and conflicting text labels."""
import argparse
import csv
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageOps

if __package__:
    from .layouts import LAYOUTS, boxes, read_label, safe, splits
else:
    from layouts import LAYOUTS, boxes, read_label, safe, splits


def source_overlap(path, groups):
    """Join CSV paths to scanned images as strings. Never open paths from the CSV."""
    remaining = {row["path"]: row["split"] for files in groups.values() for row in files}
    sources = defaultdict(list)
    if not safe(path) or not path.is_file():
        raise ValueError("Expected a regular source map file")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        try:
            if next(rows, None) != ["path", "source"]:
                raise ValueError("Expected source map header: path,source")
            for row in rows:
                if len(row) != 2 or not row[1].strip() or not row[1].isprintable():
                    raise ValueError(f"Invalid source map row at line {rows.line_num}")
                relative, source = row
                if relative not in remaining:
                    raise ValueError(f"Unknown or repeated image at source map line {rows.line_num}")
                sources[source.strip()].append(dict(path=relative, split=remaining.pop(relative)))
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV at source map line {rows.line_num}") from exc
    if remaining:
        raise ValueError(f"Source map missing {len(remaining)} scanned images")
    shared = []
    for files in sources.values():
        splits_used = sorted({item["split"] for item in files})
        if len(splits_used) > 1:
            shared.append(dict(splits=splits_used, files=sorted(files, key=lambda item: item["path"])))
    shared.sort(key=lambda group: group["files"][0]["path"])
    return dict(total=len(sources), shared=shared)


def audit(root, near=False, layout="adjacent", yolo_boxes=False, source_map=None):
    if __package__:
        from .similarity import feature, pairs
    else:
        from similarity import feature, pairs
    features = {}
    low_detail = set()
    groups = defaultdict(list)
    bad = []
    counts = {}
    stats = {}
    label_owners = {}
    for split_name, split, label_root in splits(root, layout):
        counts[split_name] = 0
        stats[split_name] = dict(labeled=0, empty=0, absent=0, invalid=0)

        def unreadable(exc):
            path = Path(exc.filename or split)
            bad.append(dict(path=path.relative_to(root).as_posix(), error=type(exc).__name__))

        for directory, dirs, files in os.walk(split, onerror=unreadable):
            base = Path(directory)
            dirs[:] = sorted(d for d in dirs if safe(base / d))
            for name in sorted(files):
                p = base / name
                if not safe(p) or p.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
                    continue
                rel = p.relative_to(root).as_posix()
                try:
                    with Image.open(p) as im:
                        if getattr(im, "is_animated", False):
                            raise ValueError("Animated image")
                        rgba = ImageOps.exif_transpose(im).convert("RGBA")
                        h = hashlib.sha256(str(rgba.size).encode())
                        h.update(rgba.tobytes())
                    label = (label_root / p.relative_to(split)).with_suffix(".txt")
                    fingerprint = None
                    try:
                        content = read_label(root, label)
                        if content is not None:
                            if layout != "adjacent" or yolo_boxes:
                                owner = label_owners.setdefault(label, rel)
                                if owner != rel:
                                    bad.append(dict(path=rel, error="AmbiguousLabel", other=owner))
                            canonical = boxes(content) if yolo_boxes else content
                            fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
                        state = "absent" if content is None else "labeled" if content else "empty"
                    except (ValueError, OSError) as exc:
                        state = "invalid"
                        error = str(exc) if str(exc).startswith("Invalid detection box on line ") else type(exc).__name__
                        bad.append(dict(path=label.relative_to(root).as_posix(), error=error))
                    stats[split_name][state] += 1
                    groups[h.hexdigest()].append(dict(split=split_name, path=rel, label_sha256=fingerprint))
                    key = h.hexdigest()
                    if near and key not in features and key not in low_detail:
                        signature = feature(rgba)
                        if signature is None:
                            low_detail.add(key)
                        else:
                            features[key] = signature
                    counts[split_name] += 1
                except (ValueError, OSError, Image.DecompressionBombError) as exc:
                    bad.append(dict(path=rel, error=type(exc).__name__))
    findings = []
    for key, items in sorted(groups.items()):
        if len(items) < 2:
            continue
        labels = {item["label_sha256"] for item in items}
        findings.append(dict(pixel_sha256=key, cross_split=len({i["split"] for i in items}) > 1,
                             label_conflict=len(labels - {None}) > 1,
                             partial_labels=None in labels and len(labels) > 1, files=items))
    report = dict(counts=counts, errors=bad, duplicates=findings,
                cross_split_groups=sum(x["cross_split"] for x in findings))

    if source_map is not None:
        report["sources"] = source_overlap(Path(source_map), groups)
    if layout != "adjacent" or yolo_boxes:
        report.update(layout=layout, label_stats=stats, label_mode="yolo-boxes" if yolo_boxes else "text")
    if near:
        report["low_detail_unique_skipped"] = len(low_detail)
        report["near_candidates"] = list(pairs(features, groups))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--layout", choices=LAYOUTS, default="adjacent")
    parser.add_argument("--yolo-boxes", action="store_true", help="Validate detection boxes and ignore row order")
    parser.add_argument("--source-map", type=Path, help="CSV mapping every relative image path to a source ID")
    parser.add_argument("--near", action="store_true", help="Report visually similar cross-split pairs")
    parser.add_argument("--fail-on-near", action="store_true", help="Enable --near and fail on candidates")
    parser.add_argument("--review", type=Path, help="New private HTML file with embedded thumbnails")
    parser.add_argument("--review-limit", type=int, default=50)
    args = parser.parse_args()
    root = args.root.resolve()
    dest = args.report.resolve()
    if root in dest.parents or not root.is_dir():
        parser.error("Use an existing split root and a report outside it")
    outputs = [dest]
    if args.review:
        outputs.append(args.review.resolve())
    if (args.review_limit < 1 or len(set(outputs)) != len(outputs)
            or any(root in p.parents or p.exists() or not p.parent.is_dir() for p in outputs)
            or any(p.is_symlink() for p in [args.report, args.review] if p)):
        parser.error("Use separate new files outside the dataset and a positive review limit")
    try:
        result = audit(root, near=args.near or args.fail_on_near,
                       layout=args.layout, yolo_boxes=args.yolo_boxes, source_map=args.source_map)
        with dest.open("x", encoding="utf8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        if args.review:
            if __package__:
                from .review import write_review
            else:
                from review import write_review
            write_review(root, result, args.review, args.review_limit)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if len([n for n in result["counts"].values() if n]) < 2 or result["errors"]:
        return 2
    if args.source_map is not None and result["sources"]["shared"]:
        return 1
    if args.fail_on_near and result["near_candidates"]:
        return 1
    return int(bool(result["cross_split_groups"] or any(
        g["label_conflict"] or g["partial_labels"] for g in result["duplicates"])))


if __name__ == "__main__":
    raise SystemExit(main())
