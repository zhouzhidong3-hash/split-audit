"""Compare the index against exhaustive matching without hash buckets."""
from itertools import combinations
import random
import unittest

from PIL import Image, ImageChops, ImageStat

from similarity import pairs


def exhaustive(features, groups):
    for a, b in combinations(sorted(features), 2):
        x, left, w = features[a]
        y, right, h = features[b]
        distance = (x ^ y).bit_count()
        if distance > 14 or max(w, h) > min(w, h) * 1.03:
            continue
        if len({item["split"] for item in groups[a] + groups[b]}) < 2:
            continue
        diff = ImageChops.difference(Image.frombytes("RGBA", (16, 16), left),
                                     Image.frombytes("RGBA", (16, 16), right))
        error = max(ImageStat.Stat(diff).mean)
        if error <= 8:
            yield a, b, distance, round(error, 3)


class SimilarityTests(unittest.TestCase):
    def test_only_one_matching_bucket(self):
        # Hit each possible surviving bucket with exactly 14 bit changes.
        thumb = bytes(1024)
        features = {"a": (0, thumb, 1)}
        groups = {"a": [dict(split="train", label_sha256=None)]}
        for i in range(15):
            raw = bytearray(60)
            for j in range(15):
                if i != j:
                    raw[j + 15 * (j % 4)] = 128
            key = f"b{i:02}"
            features[key] = (int.from_bytes(raw, "big"), thumb, 1)
            groups[key] = [dict(split="val", label_sha256="text")]
        results = list(pairs(features, groups))
        self.assertEqual([row["pixel_hashes"] for row in results],
                         [["a", f"b{i:02}"] for i in range(15)])
        self.assertTrue(all(row["bit_distance"] == 14 and row["partial_labels"]
                            for row in results))

    def test_channel_limit(self):
        groups = {i: [dict(split=str(i), label_sha256=None)] for i in (0, 1)}
        for channel in range(4):
            delta = bytearray(1024)
            delta[channel::4] = bytes([8]) * 256
            features = {0: (0, bytes(1024), 1), 1: (0, bytes(delta), 1.03)}
            self.assertEqual(list(pairs(features, groups))[0]["max_channel_mae"], 8)
            delta[channel] += 1
            features[1] = (0, bytes(delta), 1.03)
            self.assertFalse(list(pairs(features, groups)))

    def test_exhaustive_equivalence(self):
        rng = random.Random(1234)
        features, groups = {}, {}
        for base in (0, (1 << 480) - 1, rng.getrandbits(480)):
            for changes in range(18):
                bits = base
                for bit in rng.sample(range(480), changes):
                    bits ^= 1 << bit
                key = len(features)
                thumb = bytes(rng.randrange(18) for _ in range(1024))
                features[key] = bits, thumb, rng.choice([1, 1.03, 1.04])
                groups[key] = [dict(split=str(key % 3), label_sha256=None)]
                if key % 5 == 0:
                    groups[key].append(dict(split="extra", label_sha256="x"))
        expected = sorted(exhaustive(features, groups), key=lambda row: (row[1], row[0]))
        actual = [(*row["pixel_hashes"], row["bit_distance"], row["max_channel_mae"])
                  for row in pairs(features, groups)]
        self.assertGreater(len(expected), 30)
        self.assertEqual(actual, expected)
