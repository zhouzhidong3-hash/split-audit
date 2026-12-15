"""Resolve image/label pairs without inferring a dataset layout from folder names."""
from decimal import Decimal, InvalidOperation
import re

LAYOUTS = ("adjacent", "images-first", "split-first")


def safe(p):
    return not p.is_symlink() and not getattr(p, "is_junction", lambda: False)() and p.name.casefold() != "downloads"


def splits(root, layout):
    if layout not in LAYOUTS:
        raise ValueError("Unknown layout")
    base = root / "images" if layout == "images-first" else root
    if not safe(base) or not base.is_dir():
        raise ValueError("Expected an accessible image directory for the selected layout")
    for split in sorted(base.iterdir()):
        if not safe(split) or not split.is_dir():
            continue
        if layout == "images-first":
            yield split.name, split, root / "labels" / split.name
        elif layout == "split-first":
            images = split / "images"
            if safe(images) and images.is_dir():
                yield split.name, images, split / "labels"
        else:
            yield split.name, split, split


def read_label(root, label):
    current = root
    for part in label.relative_to(root).parts:
        current = current / part
        if not safe(current):
            raise ValueError("Linked or excluded label path")
    try:
        return label.read_text(encoding="utf-8-sig").strip()
    except FileNotFoundError:
        return None


def number(s):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?", s):
        raise ValueError
    x = Decimal(s)
    if not x.is_finite() or not 0 <= x <= 1:
        raise ValueError
    if not x:
        return "0"
    # Avoid rounding or expansion of arbitrary exponents during canonicalization.
    sign, digits, exponent = x.as_tuple()
    raw = "".join(map(str, digits))
    compact = raw.rstrip("0")
    return compact + "e" + str(exponent + len(raw) - len(compact))


def boxes(text):
    rows = []
    for line, row in enumerate(text.splitlines(), 1):
        if not row.strip():
            continue
        fields = row.split()
        try:
            if len(fields) != 5 or not re.fullmatch("[0-9]+", fields[0]):
                raise ValueError
            coords = [number(x) for x in fields[1:]]
            if "0" in coords[2:]:
                raise ValueError
            rows.append(" ".join([fields[0].lstrip("0") or "0", *coords]))
        except (ValueError, InvalidOperation):
            raise ValueError(f"Invalid detection box on line {line}") from None
    return "\n".join(sorted(rows))
