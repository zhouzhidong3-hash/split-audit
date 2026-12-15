"""Create a self-contained report using only deterministic synthetic fixtures."""
from pathlib import Path
import sys
import tempfile

from benchmark import sample
from review import write_review
from split_audit import audit


def make_demo(root):
    train, val = root / "train", root / "val"
    train.mkdir()
    val.mkdir()
    for i, name in enumerate(("bubbles", "pebbles", "orbits")):
        image = sample(i + 7)
        image.save(train / f"{name}.png")
        if i == 1:
            image.save(val / "copy.png")
        else:
            image.resize((160, 120)).save(val / f"{name}-small.jpg", quality=75)
    (train / "bubbles.txt").write_text("round")
    (val / "bubbles-small.txt").write_text("square")
    (train / "pebbles.txt").write_text("dots")
    return audit(root, near=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        write_review(folder, make_demo(folder), Path(sys.argv[1] if len(sys.argv) > 1 else "demo.html"))
