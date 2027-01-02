"""Stage 6E offline checks with synthetic score maps and no model weights."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from landcover import ai_segment as ai
from landcover.edge_reconciliation import EdgeEvidence
from landcover.settings import apply_overrides, build_classes, load_config
from landcover.tiling import make_tiles, paste_max
from tile_edge_experiments import plan, verify_inference


class Reconciliation(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.cfg["tiling"].update(tile_size=64, overlap=16)
        apply_overrides(self.cfg, ["ai.edge_reconciliation.enabled=true"])
        self.rgb = np.zeros((40, 112, 3), np.uint8)
        self.loader = self.enterContext(patch.object(ai, "load_model"))
        self.enterContext(patch.dict(os.environ, LANDCOVER_BOX_LOG="1"))

    def classify(self, predictions, names=("road",)):
        self.logs = []
        self.progress = []
        classes = build_classes(names, self.cfg)
        values = iter(predictions)

        def segment(model, image, *args):
            score = np.broadcast_to(next(values), image.shape[:2]).astype(np.float32)
            return score, int(score.any()), 0, 0

        with patch.object(ai, "_segment_tile", side_effect=segment):
            result = ai.classify_ai(self.rgb, classes, self.cfg, self.cfg["tiling"],
                                    self.logs.append, self.progress.append)
        self.stats, = [json.loads(s[6:]) for s in self.logs if s.startswith("EDGES ")]
        self.assertEqual(self.progress[-1], 1)
        return result

    def test_crossing_three_tiles_and_spacing(self):
        self.rgb = np.zeros((40, 150, 3), np.uint8)
        mask = np.zeros((40, 150), np.float32)
        mask[12:18, 5:143] = .5
        for spacing in ("legacy", "even"):
            self.cfg["tiling"]["spacing"] = spacing
            tiles = make_tiles(*mask.shape, **self.cfg["tiling"])
            self.assertEqual(len(tiles), 3)
            result = self.classify([mask[t.slices] for t in tiles])[1]
            np.testing.assert_array_equal(result > 0, mask > 0)
            for tile in tiles[1:]:
                self.assertGreater(result[14, tile.col], .5)
            self.assertEqual(self.stats["reduced"], 0)

    def test_agreement_and_distance(self):
        s = self.classify([.5, .4])[1]
        self.assertAlmostEqual(s[10, 63], .52)
        self.assertAlmostEqual(s[10, 60], .5125)
        self.assertEqual(s[10, 64], .4)
        self.assertEqual(self.stats["agreement"], 38*16)
        self.assertEqual(self.stats["regions"], 1)
        self.assertEqual(self.stats["conflict_pixels"], 0)

    def test_competing_classes(self):
        scores = self.classify([.51, 0, 0, .5], ["road", "forest"])
        self.assertEqual(self.stats["conflict_pixels"], 38*16)
        self.assertLess(scores[1][10, 63], scores[2][10, 63])
        self.assertGreater(scores[1][10, 48], scores[2][10, 48])
        self.assertEqual(self.stats["agreement"], 0)

    def test_unsupported_margin_and_isolated_object(self):
        left = np.zeros((40, 64), np.float32)
        left[3:5, 20:25] = .5
        left[20:23, 60:] = .5
        s = self.classify([left, 0])[1]
        self.assertAlmostEqual(s[21, 63], .475)
        self.assertEqual(s[3, 22], .5)
        self.assertEqual(np.count_nonzero(s), 22)
        self.assertEqual(self.stats["reduced"], 12)
        self.assertEqual(self.stats["regions"], 1)

    def test_real_outer_boundary(self):
        self.rgb = np.zeros((112, 112, 3), np.uint8)
        s = self.classify([.5]*4)[1]
        for border in (s[0], s[-1], s[:, 0], s[:, -1]):
            np.testing.assert_array_equal(border, .5)
        self.assertGreater(s[63, 15], .5)
        self.assertGreater(s[15, 63], .5)

    def test_zero_overlap(self):
        self.rgb = np.zeros((40, 128, 3), np.uint8)
        self.cfg["tiling"]["overlap"] = 0
        s = self.classify([.5, .4])[1]
        np.testing.assert_array_equal(s[:, :64], .5)
        self.assertEqual(self.stats["reason"], "no_shared_margin")

    def test_actual_overlap_despite_requested_zero(self):
        self.cfg["tiling"]["overlap"] = 0
        s = self.classify([.5, .5])[1]
        self.assertGreater(s[10, 63], .5)

    def test_nearly_coincident_last_tile_cannot_support_opposite_side(self):
        self.rgb = np.zeros((40, 193, 3), np.uint8)
        self.cfg["tiling"]["overlap"] = 0
        # Origins 0, 64, 128, 129. Only the final pair overlaps.
        s = self.classify([0, 0, .5, 0])[1]
        self.assertEqual(s[10, 130], .5)
        self.assertAlmostEqual(s[10, 191], .475)
        self.assertEqual(self.stats["reduced"], 38*8)

    def test_single_tile(self):
        self.rgb = self.rgb[:, :64]
        self.cfg["ai"]["full_image"]["enabled"] = True
        np.testing.assert_array_equal(self.classify([.5])[1], .5)
        self.assertEqual(self.stats["reason"], "single_tile")
        self.assertEqual(self.progress, [1])

    def test_four_neighbors_order_independent(self):
        shape = (112, 112)
        tiles = make_tiles(*shape, **self.cfg["tiling"])
        classes = build_classes(["building"], self.cfg)
        def run(order):
            target = np.zeros(shape, np.float32)
            edges = EdgeEvidence(tiles, shape, classes)
            for i in order:
                tile = tiles[i]
                s = np.full((64, 64), [.1, .3, .6, .5][i], np.float32)
                edges.start_tile(tile)
                edges.observe(1, target[tile.slices], s)
                edges.finish_tile()
                paste_max(target, tile, s)
            stats = edges.apply({1: target})
            return target, stats
        forward, a = run(range(4))
        reverse, b = run(reversed(range(4)))
        self.assertEqual(a, b)
        np.testing.assert_array_equal(forward, reverse)
        self.assertAlmostEqual(forward[63, 63], .62)

    def test_full_support_veto_only(self):
        tiled = self.classify([.5, 0])[1]
        self.cfg["ai"]["full_image"]["enabled"] = True
        full = np.zeros(tiled.shape, np.float32)
        full[10:14, 60:65] = .8
        s = self.classify([.5, 0, full])[1]
        self.assertLess(tiled[10, 63], .5)
        self.assertEqual(s[10, 63], .5)
        self.assertEqual(s[15, 63], tiled[15, 63])
        self.assertAlmostEqual(s[10, 64], .8)
        self.assertEqual(self.progress, [1/3, 2/3, 1])

    def test_water_phrases_one_vote_and_one_colour_addition(self):
        extra = np.zeros(self.rgb.shape[:2], np.float32)
        extra[20, 90] = 1
        with patch("landcover.classic.color_check_masks", return_value={}), \
             patch("landcover.classic.classify_classic", return_value={1: extra}) as rule:
            s = self.classify([.4, .5, 0, 0], ["waterbody"])[1]
        rule.assert_called_once()
        self.assertEqual(self.stats["agreement"], 0)
        self.assertAlmostEqual(s[10, 63], .475)
        self.assertEqual(s[20, 90], 1)

    def test_disconnected_and_empty_masks(self):
        left = np.zeros((40, 64), np.float32)
        left[10, 62:64] = .5
        right = np.zeros_like(left)
        right[12, 0:2] = .6
        s = self.classify([left, right])[1]
        self.assertEqual(np.count_nonzero(s), 4)
        self.assertEqual(self.stats["regions"], 2)
        self.assertEqual(self.stats["agreement"], 0)
        self.assertFalse(self.classify([0, 0])[1].any())
        self.assertEqual(self.stats["regions"], 0)

    def test_disabled_stage_6d(self):
        self.assertFalse(load_config()["ai"]["edge_reconciliation"]["enabled"])
        for full in (False, True):
            self.cfg["ai"]["full_image"]["enabled"] = full
            self.cfg["ai"]["edge_reconciliation"] = {"enabled": False}
            predictions = [.5, .4] + ([.9] if full else [])
            with patch.object(ai.edge_reconciliation, "EdgeEvidence") as constructor:
                result = self.classify(predictions)[1]
                self.assertEqual(self.stats["reason"], "disabled")
                del self.cfg["ai"]["edge_reconciliation"]
                np.testing.assert_array_equal(result, self.classify(predictions)[1])
                constructor.assert_not_called()
            self.assertEqual(result[10, 63], .5)

    def test_invalid_before_model(self):
        for bad in (1, None, [], {"enabled": "yes"}, {"enabled": 0}, {"enable": True}):
            self.cfg["ai"]["edge_reconciliation"] = bad
            with self.assertRaisesRegex(ValueError, "edge_reconciliation"):
                self.classify([])
        self.loader.assert_not_called()

    def test_matched_experiments_and_log_verification(self):
        self.rgb = np.zeros((100, 700, 3), np.uint8)
        for mode in ("even", "even-full"):
            base = plan("sample", mode, 700, 100)
            record = plan("sample", mode+"-edge", 700, 100)
            self.cfg = load_config()
            apply_overrides(self.cfg, record["overrides"])
            self.assertEqual(self.cfg, record["config"])
            self.assertEqual(base["tiles"], record["tiles"])
            base["config"]["ai"]["edge_reconciliation"]["enabled"] = True
            self.assertEqual(base["config"], record["config"])
            self.classify([.5]*15, record["prompt"].split(", "))
            text = "\n".join(self.logs)
            verify_inference(record, text)
            self.assertEqual(record["coverage"]["calls"], 10 if mode == "even" else 15)
            with self.assertRaises(ValueError):
                verify_inference(record, text.replace("EDGES ", "LOST "))


if __name__ == "__main__":
    unittest.main()
