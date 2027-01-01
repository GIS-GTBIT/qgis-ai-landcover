"""Offline Stage 6B and 6C checks. No model downloads."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from landcover import ai_segment
from landcover.settings import build_classes, load_config
from tile_edge_experiments import VARIANTS, plan, seams, summary


class Experiments(unittest.TestCase):
    def test_one_setting(self):
        base = plan("sample", "baseline", 1024, 768)
        self.assertEqual(base["config"], load_config())
        self.assertEqual(plan("sample", "default", 1024, 768)["prompt"], load_config()["default_prompt"])
        self.assertIn("building", base["prompt"])
        for variant, override in VARIANTS.items():
            if not override or variant == "legacy":
                continue
            with self.subTest(variant=variant):
                run = plan("sample", variant, 1024, 768)
                self.assertEqual(run["prompt"], base["prompt"])
                original, changed = base["config"], run["config"]
                *path, key = override.split("=")[0].split(".")
                for part in path:
                    original, changed = original[part], changed[part]
                self.assertNotEqual(original[key], changed[key])
                changed[key] = original[key]
                self.assertEqual(run["config"], base["config"])
                if variant.startswith("D"):
                    self.assertEqual(run["tiles"], base["tiles"])
        self.assertEqual(plan("sample", "B", 1024, 768)["tile_count"], 1)
        self.assertEqual(plan("village", "C", 1656, 855)["classes"][-1]["ai_prompts"], ["house roof"])

    def test_spacing_pair_and_repeated_pixels(self):
        for case, w, h in (("city", 1161, 799), ("village", 1656, 855),
                           ("sample", 1024, 768), ("satellite", 515, 313)):
            legacy = plan(case, "legacy", w, h)
            even = plan(case, "even", w, h)
            self.assertEqual(legacy["classes"], even["classes"])
            for record in (legacy, even):
                self.assertEqual(record["config"]["tiling"].pop("spacing"), record["variant"])
                counts = np.zeros((h, w), dtype=np.uint8)
                for tile in record["tiles"]:
                    y, x = tile["row"], tile["col"]
                    counts[y:y+tile["height"], x:x+tile["width"]] += 1
                geometry = record["geometry"]
                self.assertEqual(geometry["repeated_pixels"], np.count_nonzero(counts > 1))
                self.assertEqual(geometry["extra_visits"], int(counts.sum()) - w*h)
                self.assertEqual(geometry["peak_coverage"], int(counts.max()))
            self.assertEqual(legacy["config"], even["config"])
            self.assertEqual(legacy["tiles"] == even["tiles"], case in ("sample", "satellite"))
        self.assertEqual(plan("city", "even", 1161, 799)["geometry"]["x"]["overlaps"], [380, 379])

    def test_ai_uses_selected_windows(self):
        import json
        from landcover.settings import apply_overrides

        rgb = np.zeros((799, 1161, 3), dtype=np.uint8)
        cfg = load_config()
        classes = build_classes(["building"], cfg)
        with patch.dict(os.environ, LANDCOVER_BOX_LOG="1"), \
             patch.object(ai_segment, "load_model"), \
             patch.object(ai_segment, "_segment_tile", return_value=(np.zeros((640, 640)), 0, 0, 0)):
            for mode in ("legacy", "even"):
                expected = plan("city", mode, 1161, 799)
                apply_overrides(cfg, [expected["override"]])
                logs = []
                ai_segment.classify_ai(rgb, classes, cfg, cfg["tiling"], log=logs.append)
                windows = [json.loads(s[6:])["window"] for s in logs if s.startswith("BOXES ")]
                self.assertEqual(windows, expected["tiles"])

    def test_seams(self):
        labels = np.zeros((768, 1024), dtype=np.uint8)
        labels[4:20] = 1  # longer line away from the grid
        labels[128:130, 5:19] = 2
        result = seams(labels, plan("sample", "baseline", 1024, 768)["tiles"])
        self.assertEqual(result["horizontal"], dict(boundary=128, start=5, stop=19, length=14))
        self.assertEqual(result["vertical"]["length"], 0)
        self.assertIsNone(seams(labels, plan("sample", "B", 1024, 768)["tiles"])["horizontal"])

    def test_absent_building_vs_zero(self):
        record = dict(case="sample", variant="default", seconds=1, tile_count=1,
                      prompt="road", results=dict(seams={}, areas=[]))
        self.assertNotIn("largest_building_px", summary(record))
        record["prompt"] = "building"
        self.assertEqual(summary(record)["largest_building_px"], 0)

    def test_diagnostics_preserve_masks_and_hybrid_water(self):
        import torch

        class Detector:
            def predict_dino(self, *args):
                return (torch.tensor([[0, 0, 10, 10], [0, 0, 5, 5], [6, 6, 8, 8]]),
                        torch.tensor([0.9, 0.7, 0.6]), [])

            def predict_sam(self, image, boxes):
                masks = np.zeros((2, 10, 10))
                masks[0, :5, :5] = 1
                masks[1, 6:8, 6:8] = 1
                return masks

        cfg = load_config()
        classes = build_classes(["waterbody"], cfg)
        rgb = np.zeros((10, 10, 3), dtype=np.uint8)
        check = np.zeros((10, 10), dtype=bool)
        check[:5, :5] = True
        extra = np.zeros_like(check, dtype=np.float32)
        extra[-1, -1] = 1
        logs = []
        with patch.object(ai_segment, "load_model", return_value=Detector()), \
             patch("landcover.classic.color_check_masks", return_value={1: check}), \
             patch("landcover.classic.classify_classic", return_value={1: extra}):
            def classify(flag):
                with patch.dict(os.environ, LANDCOVER_BOX_LOG=flag):
                    return ai_segment.classify_ai(rgb, classes, cfg, cfg["tiling"], log=logs.append)[1]
            plain = classify("0")
            self.assertFalse(any(s.startswith("BOXES ") for s in logs))
            traced = classify("1")
        np.testing.assert_array_equal(plain, traced)
        self.assertEqual(traced[-1, -1], 1)
        self.assertAlmostEqual(traced[0, 0], 0.7)
        self.assertEqual(traced[6, 6], 0)
        import json
        rows = [json.loads(s[6:]) for s in logs if s.startswith("BOXES ")]
        self.assertEqual(len(rows), 2)
        self.assertEqual([b["decision"] for b in rows[0]["boxes"]], ["oversize", "kept", "colour"])
        self.assertEqual([b["mask_pixels"] for b in rows[0]["boxes"]], [None, 25, 4])


if __name__ == "__main__":
    unittest.main()
