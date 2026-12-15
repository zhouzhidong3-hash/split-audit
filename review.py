"""Offline, script-free visual review of scan results. Only use fresh scan data."""
import base64
import hashlib
from html import escape
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps


def clean(text):
    return escape("".join(c if c.isprintable() else "?" for c in text))


def thumb(root, item, expected):
    path = root / item["path"]
    try:
        if not path.resolve(strict=True).is_relative_to(root.resolve()) or path.is_symlink():
            return None
        with Image.open(path) as im:
            image = ImageOps.exif_transpose(im).convert("RGBA")
        digest = hashlib.sha256(str(image.size).encode())
        digest.update(image.tobytes())
        if digest.hexdigest() != expected:
            return None
        size = f"{image.width} × {image.height}"
        image.thumbnail((600, 340), Image.Resampling.LANCZOS)
        # Flatten on a fresh canvas. Do not pass original EXIF or color profiles.
        tile = Image.new("RGB", image.size, "#f6f6f3")
        tile.paste(image, mask=image.getchannel("A"))
        stream = BytesIO()
        tile.save(stream, format="JPEG", quality=85)
        return size, base64.b64encode(stream.getvalue()).decode("ascii")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def select(group):
    if "files" in group:
        items = group["files"]
        a = items[0]
        b = next((x for x in items if x["split"] != a["split"]), items[1])
        return [(a, group["pixel_sha256"]), (b, group["pixel_sha256"])]
    left, right = group["left"], group["right"]
    a, b = left[0], right[0]
    if a["split"] == b["split"]:
        b = next((x for x in right if x["split"] != a["split"]), b)
        if a["split"] == b["split"]:
            a = next(x for x in left if x["split"] != b["split"])
    return list(zip((a, b), group["pixel_hashes"]))


def card(root, group, number):
    exact = "files" in group
    kind = ("Exact · across splits" if group.get("cross_split") else "Exact · within split") if exact else "Possible match"
    detail = "Identical decoded pixels" if exact else (
        f"Bit distance {group['bit_distance']} / 240   ·   Channel MAE {group['max_channel_mae']}")
    if group["label_conflict"]:
        status, color = "Label conflict", "#bb432a"
    elif group["partial_labels"]:
        status, color = "Missing label", "#9c5814"
    else:
        status, color = "Review pair", "#146357"
    rows = [f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
        viewBox="0 0 920 450" width="920" height="450" role="img" aria-label="{kind}, {status}">
        <rect width="920" height="450" rx="15" fill="#fff"/>
        <g font-family="Arial, sans-serif" fill="#172c35">
        <rect x="24" y="22" width="68" height="31" rx="6" fill="#153f42"/>
        <text x="58" y="44" text-anchor="middle" font-size="17" fill="white">#{number:03}</text>
        <text x="108" y="45" font-size="23" font-weight="bold">{kind}</text>
        <text x="895" y="44" font-size="19" font-weight="bold" text-anchor="end" fill="{color}">{status}</text>
        <text x="25" y="80" font-size="16" fill="#46606a">{detail}</text>"""]
    for col, (item, key) in enumerate(select(group)):
        x = 24 + col * 445
        preview = thumb(root, item, key)
        rows.append(f'<rect x="{x}" y="100" width="427" height="248" rx="6" fill="#edf1f1"/>')
        if preview:
            size, img = preview
            rows.append(f'<image x="{x+4}" y="104" width="419" height="240" preserveAspectRatio="xMidYMid meet" xlink:href="data:image/jpeg;base64,{img}"/>')
        else:
            size = "Unavailable"
            rows.append(f'<text x="{x+25}" y="225" font-size="17">Changed or unreadable. Scan again.</text>')
        name = clean(Path(item["path"]).name)
        name = clean(Path(item["path"]).name[:21] + "…") if len(name) > 22 else name
        split = clean(item["split"][:18])
        label = (item["label_sha256"] or "none")[:10]
        rows.append(f"""<svg x="{x}" y="355" width="427" height="90">
            <text x="2" y="28" font-size="19" font-weight="bold">{name}</text>
            <text x="2" y="58" font-size="15" fill="#46606a">{split}   ·   {size}   ·   label {label}</text>
            </svg>""")
    return "".join(rows) + "</g></svg>"


STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:32px 16px 80px;max-width:952px;background:#eff3f3;
color:#172c35;font:16px/1.5 system-ui,sans-serif}header{background:#123b3d;color:white;padding:22px 28px;border-radius:16px}
h1{font-size:28px;margin:0}header p{margin:6px 0;color:#dbefec}strong{color:#93391b}
article{margin-top:20px;background:white;border-radius:16px;box-shadow:0 1px 3px #0001;overflow:hidden}
figure{margin:0;overflow:auto}figure>svg{display:block;width:100%;min-width:650px;height:auto}
details{border-top:1px solid #dae4e4;padding:12px 24px;overflow-wrap:anywhere}
summary,label,input{cursor:pointer}label{margin-right:14px}input{accent-color:#146357}
#issues:checked~article:not(.issue),#near:checked~article:not(.near),#exact:checked~article:not(.exact){display:none}
code{color:#245e60}li{margin:6px 0} @media print{article{break-inside:avoid}}
"""


def write_review(root, result, output, limit=50):
    if limit < 1:
        raise ValueError("Review limit must be positive")
    exact = result["duplicates"]
    near = result.get("near_candidates", [])
    groups = sorted(exact + near, key=lambda g: (not g["label_conflict"], not g["partial_labels"],
                                                  not g.get("cross_split", False)))
    shown = groups[:limit]
    errors = len(result["errors"])
    total = sum(result["counts"].values())
    with output.open("x", encoding="utf8") as f:
        f.write(f"""<!doctype html><html lang="en"><meta charset="utf-8">
        <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Split Audit · Local review</title><style>{STYLE}</style><body>
        <header><h1>Split Audit / Local review</h1>
        <p>{total} images · {len(exact)} exact groups · {len(near)} possible pairs · {errors} read errors</p>
        <p>Showing {len(shown)} of {len(groups)} groups. Label conflicts appear first.</p></header>
        <p>Private report with thumbnails and relative paths. Review before sharing.</p>""")
        if "sources" in result:
            sources = result["sources"]
            shared = sources["shared"]
            f.write(f'<h2>Shared sources: {len(shared)} of {sources["total"]}</h2>')
            f.write("<p>Based on your source map, independent of pixel matches. "
                    "Showing up to five paths per split for each listed source. See JSON for all paths.</p>")
            for index, source in enumerate(shared[:limit], 1):
                files = source["files"]
                f.write(f"<details><summary>Source {index} · {len(files)} images</summary><ul>")
                counts = {}
                for entry in files:
                    split = entry["split"]
                    counts[split] = counts.get(split, 0) + 1
                    if counts[split] <= 5:
                        f.write(f'<li><bdi>{clean(entry["path"])}</bdi></li>')
                f.write("</ul></details>")
            if len(shared) > limit:
                f.write(f"<p>Only the first {limit} shared sources are shown.</p>")
        if "label_stats" in result:
            f.write(f'<details><summary>Labels · {clean(result["layout"])} · {clean(result["label_mode"])}</summary><ul>')
            for split, stats in result["label_stats"].items():
                f.write(f'<li><bdi>{clean(split)}</bdi> · {stats["labeled"]} labeled · {stats["empty"]} empty · '
                        f'{stats["absent"]} absent · {stats["invalid"]} invalid</li>')
            f.write("</ul></details>")
            if not any(v["labeled"] + v["empty"] for v in result["label_stats"].values()):
                f.write("<p><strong>No readable label files. Check the selected layout.</strong></p>")
        if errors or sum(n > 0 for n in result["counts"].values()) < 2:
            f.write("<p><strong>Incomplete scan. Check the JSON report before drawing conclusions.</strong></p>")
        if "near_candidates" not in result:
            f.write("<p>Near matching was off.</p>")
        else:
            f.write(f"<p>Low-detail images skipped by near matching: {result['low_detail_unique_skipped']} unique.</p>")
        if len(shown) < len(groups):
            f.write("<p><strong>Only the first groups are shown. Use --review-limit to include more.</strong></p>")
        for key, title in (("all", "All"), ("issues", "Label issues"), ("exact", "Exact"), ("near", "Possible")):
            flag = " checked" if key == "all" else ""
            n = sum(key == "all" or (key == "issues" and (g["label_conflict"] or g["partial_labels"]))
                    or (key == "exact" and "files" in g) or (key == "near" and "left" in g) for g in shown)
            f.write(f'<input type="radio" name="filter" id="{key}"{flag}><label for="{key}">{title} ({n})</label>')
        for i, group in enumerate(shown, 1):
            files = group["files"] if "files" in group else group["left"] + group["right"]
            classes = "exact" if "files" in group else "near"
            if group["label_conflict"] or group["partial_labels"]:
                classes += " issue"
            f.write(f'<article class="{classes}"><figure>{card(root, group, i)}</figure>')
            f.write(f'<details><summary>All {len(files)} files and label fingerprints</summary><ul>')
            for entry in files:
                label = entry["label_sha256"] or "none"
                f.write(f'<li><bdi>{clean(entry["path"])}</bdi> · <code>{label}</code></li>')
            f.write("</ul></details></article>")
        f.write("</body></html>")
