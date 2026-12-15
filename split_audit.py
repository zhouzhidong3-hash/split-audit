"""Audit split folders for decoded duplicates and conflicting text labels."""
import argparse
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageOps


def safe(p):
    return not p.is_symlink() and not getattr(p, "is_junction", lambda: False)() and p.name.casefold() != "downloads"


def audit(root, near=False):
    from similarity import feature, pairs
    features = {}
    low_detail = set()
    groups = defaultdict(list)
    bad = []
    counts = {}
    for split in sorted(root.iterdir()):
        if not safe(split) or not split.is_dir():
            continue
        counts[split.name] = 0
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
                    label = p.with_suffix(".txt")
                    if not safe(label):
                        raise ValueError("Linked label")
                    content = label.read_text(encoding="utf-8-sig").strip() if label.is_file() else None
                    digest = hashlib.sha256(content.encode()).hexdigest() if content is not None else None
                    groups[h.hexdigest()].append(dict(split=split.name, path=rel, label_sha256=digest))
                    key = h.hexdigest()
                    if near and key not in features and key not in low_detail:
                        signature = feature(rgba)
                        if signature is None:
                            low_detail.add(key)
                        else:
                            features[key] = signature
                    counts[split.name] += 1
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

    if near:
        report["low_detail_unique_skipped"] = len(low_detail)
        report["near_candidates"] = list(pairs(features, groups))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--report", required=True, type=Path)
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
    result = audit(root, near=args.near or args.fail_on_near)
    try:
        with dest.open("x", encoding="utf8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        if args.review:
            from review import write_review
            write_review(root, result, args.review, args.review_limit)
    except OSError as exc:
        parser.error(str(exc))
    if len([n for n in result["counts"].values() if n]) < 2 or result["errors"]:
        return 2
    if args.fail_on_near and result["near_candidates"]:
        return 1
    return int(bool(result["cross_split_groups"] or any(
        g["label_conflict"] or g["partial_labels"] for g in result["duplicates"])))


if __name__ == "__main__":
    raise SystemExit(main())
