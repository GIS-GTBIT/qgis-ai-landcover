"""Offline checks for the legacy and evenly spaced tile grids."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from landcover.tiling import Tile, make_tiles, paste_max


class Tiling(unittest.TestCase):
    def check_grid(self, height, width, size, overlap, mode):
        tiles = make_tiles(height, width, size, overlap, mode)
        self.assertEqual(tiles, make_tiles(height, width, size, overlap, mode))
        size = max(64, size)
        overlap = max(0, min(overlap, size // 2))
        rows = sorted({t.row for t in tiles})
        cols = sorted({t.col for t in tiles})
        self.assertEqual([(t.row, t.col) for t in tiles], [(r, c) for r in rows for c in cols])
        for t in tiles:
            self.assertEqual((t.height, t.width), (min(height, size), min(width, size)))
            self.assertLessEqual(t.row + t.height, height)
            self.assertLessEqual(t.col + t.width, width)
        for length, origins in ((height, rows), (width, cols)):
            end = max(0, length - size)
            self.assertEqual(origins[0], 0)
            self.assertEqual(origins[-1], end)
            step = size - overlap
            self.assertEqual(len(origins), 1 + (end + step - 1) // step)
            gaps = np.diff(origins)
            self.assertTrue(np.all((gaps > 0) & (gaps <= step)))
            if mode == "even" and len(gaps):
                self.assertLessEqual(max(gaps) - min(gaps), 1)
            if mode == "legacy":
                self.assertEqual(origins, [*range(0, end, step), end])
        if height * width < 5_000_000:
            covered = np.zeros((height, width), dtype=bool)
            for tile in tiles:
                covered[tile.slices] = True
            self.assertTrue(covered.all())

    def test_small_exact_and_one_pixel_larger(self):
        for mode in ("even", "legacy"):
            for h, w in ((1, 1), (313, 515), (640, 640), (640, 641), (641, 641)):
                self.check_grid(h, w, 640, 128, mode)
            self.assertEqual(make_tiles(313, 515, 640, 128, mode), [Tile(0, 0, 313, 515)])
            self.assertEqual(make_tiles(640, 640, 640, 128, mode), [Tile(0, 0, 640, 640)])

    def test_non_square_and_clamps(self):
        for mode in ("even", "legacy"):
            for h, w in ((29, 1903), (1903, 29), (799, 1161), (855, 1656), (900, 801)):
                for overlap in (-1, 0, 128, 320, 400):
                    with self.subTest(mode=mode, h=h, w=w, overlap=overlap):
                        self.check_grid(h, w, 640, overlap, mode)
            self.check_grid(123, 201, 16, 999, mode)
            self.check_grid(513, 790, 127, 64, mode)

    def test_large_grid(self):
        for mode in ("even", "legacy"):
            self.check_grid(31017, 100003, 640, 128, mode)

    def test_legacy_default_and_exact_stride(self):
        self.assertEqual(make_tiles(799, 1161, 640, 128), make_tiles(799, 1161, 640, 128, "legacy"))
        self.assertEqual(make_tiles(512, 1024), [Tile(0, 0, 512, 1024)])
        for mode in ("even", "legacy"):
            self.assertEqual([t.col for t in make_tiles(100, 1664, 640, 128, mode)], [0, 512, 1024])

    def test_city_and_village(self):
        for h, w, legacy, even in ((799, 1161, [0, 512, 521], [0, 260, 521]),
                                   (855, 1656, [0, 512, 1016], [0, 508, 1016])):
            for mode, cols in (("legacy", legacy), ("even", even)):
                tiles = make_tiles(h, w, 640, 128, mode)
                self.assertEqual(tiles, [Tile(r, c, 640, 640) for r in [0, h - 640] for c in cols])

    def test_bad_inputs(self):
        for mode in ("", "auto", None, "EVEN"):
            with self.assertRaisesRegex(ValueError, "spacing"):
                make_tiles(1, 1, spacing=mode)
        for h, w in ((0, 100), (1, -1)):
            with self.assertRaises(ValueError):
                make_tiles(h, w)

    def test_paste_max(self):
        for mode in ("even", "legacy"):
            tiles = make_tiles(50, 136, 64, 16, mode)
            layers = []
            for i, tile in enumerate(tiles):
                layer = np.zeros((50, 136), dtype=np.float32)
                layer[tile.slices] = [0.7, 0.2, 0.9][i]
                layers.append(layer)
            for order in (range(3), reversed(range(3))):
                scores = np.zeros_like(layers[0])
                for i in order:
                    paste_max(scores, tiles[i], layers[i][tiles[i].slices])
                np.testing.assert_array_equal(scores, np.maximum.reduce(layers))


if __name__ == "__main__":
    unittest.main()
