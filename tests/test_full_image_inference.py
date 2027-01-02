"""Offline Stage 6D checks. No model downloads."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from landcover import ai_segment as ai
from landcover.settings import apply_overrides, build_classes, load_config
from tile_edge_experiments import plan, verify_inference


def empty(model, image, *args):
    return np.zeros(image.shape[:2], np.float32), 0, 0, 0


class FullImage(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.cfg["tiling"].update(tile_size=64, overlap=16)
        self.options = self.cfg["ai"]["full_image"]
        self.options.update(enabled=True, max_dimension=50)
        self.rgb = np.zeros((40, 100, 3), np.uint8)
        self.classes = build_classes(["road"], self.cfg)
        self.loader = self.enterContext(patch.object(ai, "load_model"))
        self.enterContext(patch.dict(os.environ, LANDCOVER_BOX_LOG="1"))
        self.logs = []
        self.progress = []

    def classify(self, segment=empty):
        with patch.object(ai, "_segment_tile", side_effect=segment) as self.segment:
            return ai.classify_ai(self.rgb, self.classes, self.cfg, self.cfg["tiling"],
                                  self.logs.append, self.progress.append)

    def events(self, tag="FULL_IMAGE"):
        return [json.loads(s.split(" ", 1)[1]) for s in self.logs if s.startswith(tag+" ")]

    def test_disabled_matches_old_config(self):
        self.assertFalse(load_config()["ai"]["full_image"]["enabled"])
        self.options["enabled"] = False
        def constant(model, image, *args):
            return np.full(image.shape[:2], .4, np.float32), 1, 0, 0
        first = self.classify(constant)[1]
        del self.cfg["ai"]["full_image"]
        np.testing.assert_array_equal(first, self.classify(constant)[1])
        self.assertEqual(self.segment.call_count, 2)
        self.assertEqual([r["reason"] for r in self.events()], ["disabled"]*2)
        self.assertFalse(self.events("FULL_BOXES"))

    def test_one_tile_even_when_limit_smaller(self):
        self.rgb = self.rgb[:, :64]
        self.classify()
        self.assertEqual(self.segment.call_count, 1)
        self.assertEqual(self.events()[0]["reason"], "single_tile")
        self.assertEqual(self.progress, [1.0])

    def test_empty_progress_and_model_reuse(self):
        self.assertFalse(self.classify()[1].any())
        self.loader.assert_called_once()
        self.assertEqual(self.progress, [1/3, 2/3, 1.0])
        for call in self.segment.call_args_list:
            self.assertIs(call.args[0], self.loader.return_value)
            self.assertIs(call.args[2], self.classes[0])
            self.assertEqual(call.args[3:5], ("road . highway", .8))
        self.assertEqual(len(self.events("BOXES")), 2)
        self.assertEqual(len(self.events("FULL_BOXES")), 1)
        self.assertEqual(self.events()[-1]["status"], "completed")
        self.assertEqual(self.events("AI_COVERAGE"), [dict(pixels=0, calls=3)])

    def test_dimensions(self):
        for w, h, expected in [(100, 41, [50, 20]), (41, 100, [20, 50]),
                               (10, 40, [10, 40]), (1000, 1, [50, 1])]:
            self.assertEqual(ai.full_image_plan(self.cfg["ai"], w, h, 2)["inference"], expected)

    def test_projection_landscape_and_portrait(self):
        for portrait in (False, True):
            if portrait:
                self.rgb = self.rgb.transpose(1, 0, 2).copy()
            def segment(model, image, *args):
                s = np.zeros(image.shape[:2], np.float32)
                view = s.T if portrait else s
                if view.shape == (20, 50):
                    view[4:6, 7:10] = .95
                else:
                    view[8:10, 14:16] = .3
                return s, 1, 0, 0
            result = self.classify(segment)[1]
            expected = np.zeros((40, 100), np.float32)
            expected[8:12, 14:20] = .95
            expected[8:10, 14:16] = .3
            expected[8:10, 50:52] = .3
            np.testing.assert_array_equal(result, expected.T if portrait else expected)

    def test_component_support_and_other_class_protection(self):
        target = np.zeros((10, 20), np.float32)
        target[0, 0] = .2
        target[2, 0] = .3
        occupied = target > 0
        occupied[0, 2] = True  # Small object of a different class
        candidate = np.zeros_like(target)
        candidate[0, :10] = .9
        candidate[2, :11] = .8  # Less than 10% supported
        candidate[4] = .7      # Detached
        expected = target.copy()
        expected[0, 1:10] = .9
        expected[0, 2] = 0
        ai._fuse(target, candidate, occupied)
        np.testing.assert_array_equal(target, expected)
        candidate[:] = 0
        candidate[0, 8:14] = .6
        ai._fuse(target, candidate, occupied)
        np.testing.assert_array_equal(target, expected)

    def test_water_check_and_one_addition(self):
        import torch

        class Detector:
            def predict_dino(self, image, *args):
                return torch.tensor([[0, 0, 4, 4], [6, 6, 8, 8]]), torch.tensor([.6, .8]), []

            def predict_sam(self, image, boxes):
                masks = np.zeros((2, image.height, image.width), bool)
                masks[0, :4, :4] = True
                masks[1, 6:8, 6:8] = True
                return masks

        self.loader.return_value = Detector()
        self.classes = build_classes(["waterbody"], self.cfg)
        check = np.zeros((40, 100), bool)
        check[:8, :8] = True
        extra = np.zeros(check.shape, np.float32)
        extra[-1, -1] = 1
        with patch("landcover.classic.color_check_masks", return_value={1: check}), \
             patch("landcover.classic.classify_classic", return_value={1: extra}) as rule:
            result = self.classify(ai._segment_tile)[1]
        rule.assert_called_once()
        self.assertEqual(result[-1, -1], 1)
        self.assertAlmostEqual(result[5, 5], .6)
        self.assertEqual(result[12, 12], 0)
        self.assertEqual([r["boxes"][1]["decision"] for r in self.events("FULL_BOXES")],
                         ["colour", "colour"])

    def test_invalid_before_load(self):
        for bad in (None, [], {"enabled": 1}, {"enabled": "false"},
                    *({"max_dimension": v} for v in (None, True, 0, -1, 3.5, "50"))):
            self.cfg["ai"]["full_image"] = bad
            with self.assertRaisesRegex(ValueError, "ai.full_image"):
                self.classify()
        self.loader.assert_not_called()

    def test_failure_is_fatal_and_reported(self):
        def fail(model, image, *args):
            if image.shape[1] == 50:
                raise RuntimeError("out of memory")
            return empty(model, image)
        with self.assertRaisesRegex(RuntimeError, "out of memory"):
            self.classify(fail)
        self.assertEqual(self.events()[-1]["status"], "failed")
        self.assertIn("out of memory", self.events()[-1]["reason"])
        self.assertLess(self.progress[-1], 1)

    def test_four_plans_and_strict_verification(self):
        self.rgb = np.zeros((200, 1161, 3), np.uint8)
        for mode in ("legacy", "even"):
            for suffix in ("", "-full"):
                self.logs.clear()
                record = plan("sample", mode+suffix, 1161, 200)
                self.cfg = load_config()
                apply_overrides(self.cfg, record["overrides"])
                self.assertEqual(self.cfg, record["config"])
                self.classes = build_classes(record["prompt"].split(", "), self.cfg)
                self.classify()
                text = "\n".join(self.logs)
                verify_inference(record, text)
                self.assertEqual(record["coverage"]["calls"], 20 if suffix else 15)
                with self.assertRaises(ValueError):
                    verify_inference(record, text.replace("BOXES ", "MISSING ", 1))
                if suffix:
                    for corrupted in (text.replace("FULL_BOXES ", "BAD ", 1),
                                      text.replace("completed", "failed"),
                                      text.replace('"size": [1024', '"size": [99')):
                        with self.assertRaises(ValueError):
                            verify_inference(record, corrupted)

    def test_raster_alignment(self):
        import rasterio
        from landcover import imageio, postprocess
        transform = rasterio.transform.from_origin(501000, 3000000, 2, 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.tif"
            with rasterio.open(path, "w", driver="GTiff", width=100, height=40, count=3,
                               dtype="uint8", crs="EPSG:32643", transform=transform) as dst:
                dst.write(self.rgb.transpose(2, 0, 1))
            self.rgb, geo = imageio.read_image(str(path))
            labels = postprocess.merge(self.classify(), self.classes)
            out = Path(folder) / "result.tif"
            postprocess.write_raster(labels, geo, self.classes, str(out))
            with rasterio.open(out) as src:
                self.assertEqual(src.shape, (40, 100))
                self.assertEqual(src.transform, transform)
                self.assertEqual(src.crs.to_epsg(), 32643)


if __name__ == "__main__":
    unittest.main()
