"""Local, deterministic similarity shortlist. Never treats a hash as proof."""
from collections import defaultdict

from PIL import Image, ImageChops, ImageStat


def feature(image):
    # Two orientations reduce collisions on stripes. Ignore tiny gradient changes.
    small = image.resize((16, 16), Image.Resampling.LANCZOS)
    # A flat swatch has no reliable visual fingerprint. Keep exact matches only.
    if max(ImageStat.Stat(small).stddev) < 4:
        return None
    gray = small.convert("L")
    bits = 0
    for view in (gray, gray.transpose(Image.Transpose.TRANSPOSE)):
        pixels = view.tobytes()
        for start in range(0, 256, 16):
            for i in range(start, start + 15):
                bits = (bits << 1) | (pixels[i] > pixels[i + 1] + 3)
    return bits, small.tobytes(), image.width / image.height


def pairs(features, groups):
    # Split all 480 bits into 15 disjoint 32-bit keys. Interleave bytes
    # from distant rows and both orientations to avoid blank border runs.
    # With <=14 flipped bits at least one key is still identical.
    buckets = [defaultdict(list) for _ in range(15)]
    for key, (bits, thumb, ratio) in sorted(features.items()):
        signature = bits.to_bytes(60, "big")
        candidates = set()
        for i, bucket in enumerate(buckets):
            matches = bucket[signature[i::15]]
            candidates.update(matches)
            matches.append(key)
        for other in sorted(candidates):
            prior, preview, shape = features[other]
            distance = (bits ^ prior).bit_count()
            if distance > 14 or max(shape, ratio) > min(shape, ratio) * 1.03:
                continue
            left, right = groups[other], groups[key]
            if len({f["split"] for f in left + right}) < 2:
                continue
            diff = ImageChops.difference(Image.frombytes("RGBA", (16, 16), thumb),
                                         Image.frombytes("RGBA", (16, 16), preview))
            # The thumbnail has exactly 256 pixels and four RGBA channels.
            delta = diff.tobytes()
            error = max(sum(delta[i::4]) for i in range(4)) / 256
            if error > 8:
                continue
            labels = {f["label_sha256"] for f in left + right}
            yield dict(pixel_hashes=[other, key], bit_distance=distance,
                       max_channel_mae=round(error, 3), label_conflict=len(labels - {None}) > 1,
                       partial_labels=None in labels and len(labels) > 1, left=left, right=right)
