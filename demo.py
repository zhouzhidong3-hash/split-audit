"""Create a self-contained report using only deterministic synthetic fixtures."""
from pathlib import Path
import argparse
import tempfile

if __package__:
    from .benchmark import sample
else:
    from benchmark import sample
if __package__:
    from .review import write_review
else:
    from review import write_review
if __package__:
    from .split_audit import audit
else:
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("demo.html"))
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_review(folder, make_demo(folder), args.output)
    except OSError as exc:
        parser.error(str(exc))
    print(f"Created {args.output}")


if __name__ == "__main__":
    main()
