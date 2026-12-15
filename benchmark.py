import json
import random
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from PIL import Image, ImageDraw

if __package__:
    from .split_audit import audit
else:
    from split_audit import audit


def sample(seed):
    rng = random.Random(seed)
    image = Image.new("RGB", (240, 180), (245, 241, 233))
    draw = ImageDraw.Draw(image)
    for _ in range(20):
        x, y = rng.randrange(200), rng.randrange(140)
        draw.ellipse((x, y, x + rng.randrange(10, 70), y + rng.randrange(10, 70)),
                     fill=tuple(rng.randrange(220) for _ in range(3)))
    return image


def benchmark(n):
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        a, b = root / "train", root / "val"
        a.mkdir()
        b.mkdir()
        for i in range(n):
            im = sample(i)
            im.save(a / f"{i}.png")
            im.resize((160, 120)).save(b / f"{i}.jpg", quality=75)
            sample(n+i).save(b / f"{n+i}.png")
        start = perf_counter()
        result = audit(root, near=True)
        assert not result["errors"] and not result["duplicates"]
        matches = {tuple(sorted(Path(row[k][0]["path"]).stem for k in ("left", "right")))
                   for row in result["near_candidates"]}
        expected = {(str(i), str(i)) for i in range(n)}
        return dict(images=3*n, expected=n, found=len(expected & matches),
                    false_positives=len(matches - expected), missed=len(expected - matches),
                    seconds=round(perf_counter() - start, 3))


if __name__ == "__main__":
    print(json.dumps(benchmark(int(sys.argv[1]) if len(sys.argv) > 1 else 100)))
