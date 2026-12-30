"""Checks the clean-up after merging and the polygons (small made-up maps, no AI needed).

Run:  .\\self_check.bat   (it runs this file with the AI Python)
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
from affine import Affine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from landcover import postprocess  # noqa: E402
from landcover.imageio import GeoInfo  # noqa: E402
from landcover.settings import build_classes, load_config  # noqa: E402

PIXELS = GeoInfo(None, Affine(1, 0, 0, 0, -1, 0), False, None, "px", "")            # size unknown
HALF_METRE = GeoInfo(None, Affine(0.5, 0, 0, 0, -0.5, 0), False, 0.25, "m2", "")    # 0.5 m per pixel


def classes(**min_px):
    """classes(road=10, forest=5) -> two classes that need at least 10 and 5 pixels."""
    cfg = load_config()
    cfg["classes"] = {name: {"min_area_px": n} for name, n in min_px.items()}
    return build_classes(list(min_px), cfg)


def polygons(label, cls, geo=PIXELS):
    with tempfile.TemporaryDirectory() as folder:
        return postprocess.vectorise(label, geo, cls, str(Path(folder) / "test.gpkg"))


def test_small_pieces_removed():
    label = np.zeros((30, 30), np.uint8)
    label[2:12, 2:12] = 1       # 100 pixels -> stays
    label[20, 20] = 1           # 1 pixel    -> removed
    label[25, 2:11] = 1         # 9 pixels   -> removed
    label[27, 2:12] = 1         # 10 pixels, exactly the minimum -> stays
    out = postprocess.drop_small_pieces(label, classes(road=10), PIXELS)
    return out.sum() == 110 and out[20, 20] == 0 and out[25, 5] == 0 and out[27, 5] == 1


def test_each_class_has_its_own_minimum():
    label = np.zeros((20, 20), np.uint8)
    label[0:2, 0:4] = 1         # 8 pixels of road   (minimum 10) -> removed
    label[10:12, 0:4] = 2       # 8 pixels of forest (minimum 5)  -> stays
    out = postprocess.drop_small_pieces(label, classes(road=10, forest=5), PIXELS)
    return (out == 1).sum() == 0 and (out == 2).sum() == 8


def test_pieces_made_by_merging():
    # A road crosses a thin forest strip. Before merging the forest is one big piece;
    # the road cuts off a 3-pixel end, which must disappear.
    cls = classes(road=10, forest=10)
    forest, road = np.zeros((20, 40), np.float32), np.zeros((20, 40), np.float32)
    forest[10, 0:30] = 0.5
    road[:, 25:27] = 0.9
    scores = postprocess.clean_scores({1: road, 2: forest}, cls, PIXELS, kernel=0)
    merged = postprocess.merge(scores, cls)
    out = postprocess.drop_small_pieces(merged, cls, PIXELS)
    return (merged == 2).sum() == 28 and (out == 2).sum() == 25 and (out == 1).sum() == 40


def test_minimum_in_square_metres():
    cls = classes(road=1)
    cls[0].min_area_m2 = 5.0                    # = 20 pixels of 0.5 x 0.5 m
    label = np.zeros((20, 20), np.uint8)
    label[0, 0:19] = 1                          # 19 pixels -> removed
    label[5, 0:20] = 1                          # 20 pixels -> stays
    return postprocess.drop_small_pieces(label, cls, HALF_METRE).sum() == 20


def test_corner_touching_pieces_are_valid():
    label = np.zeros((12, 12), np.uint8)
    label[0:4, 0:4] = label[4:8, 4:8] = 1       # two squares that touch only at a corner
    label[8:12, 8:12] = 2
    label[9:11, 9:11] = 0                       # ring with a hole
    label[8, 8] = 0
    gdf = polygons(label, classes(road=1, forest=1))
    return len(gdf) == 3 and bool(gdf.is_valid.all())


def test_area_equals_pixels():
    rng = np.random.default_rng(1)              # a messy random map with 3 classes
    label = rng.integers(0, 4, (60, 80)).astype(np.uint8)
    cls = classes(road=3, forest=5, grass=1)
    out = postprocess.drop_small_pieces(label, cls, PIXELS)
    px, m2 = polygons(out, cls), polygons(out, cls, HALF_METRE)
    same = all(px[px.class_id == c.id].area_px.sum() == (out == c.id).sum() for c in cls)
    return same and bool(px.is_valid.all()) and m2.area_m2.sum() == (out > 0).sum() * 0.25


def test_repair_broken_shape():
    from shapely.geometry import Polygon
    bow_tie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])     # crosses itself
    fixed = postprocess.repair(bow_tie)
    return not bow_tie.is_valid and fixed.is_valid and fixed.area == 2.0


def test_empty_map():
    label = np.zeros((10, 10), np.uint8)
    cls = classes(road=10)
    out = postprocess.drop_small_pieces(label, cls, PIXELS)
    return out.sum() == 0 and len(polygons(out, cls)) == 0


TESTS = [
    ("pieces smaller than the minimum are removed", test_small_pieces_removed),
    ("each class uses its own minimum", test_each_class_has_its_own_minimum),
    ("tiny pieces made by merging are removed", test_pieces_made_by_merging),
    ("a minimum in square metres works", test_minimum_in_square_metres),
    ("pieces touching at a corner give valid shapes", test_corner_touching_pieces_are_valid),
    ("polygon area equals the coloured pixels", test_area_equals_pixels),
    ("a broken shape is repaired", test_repair_broken_shape),
    ("an empty map does not crash", test_empty_map),
]


def main() -> int:
    failed = 0
    for name, test in TESTS:
        try:
            ok, note = bool(test()), ""
        except Exception as e:
            ok, note = False, f"\n     {type(e).__name__}: {e}"
        failed += not ok
        print(("PASS " if ok else "FAIL ") + name + note)
    print(f"\n{len(TESTS) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
