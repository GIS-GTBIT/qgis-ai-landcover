"""Fallback method: classify RGB pixels with simple colour + texture rules (no AI, no GPU needed).

Steps:
  1. Haze correction: stretch each colour channel (2nd..98th percentile -> 0..1).
     Satellite images often have a blue haze that makes everything look blue-grey.
  2. Per-pixel measurements: Excess Green (ExG = 2g - r - b), brightness, saturation,
     hue, blue dominance, and "texture" (how rough the neighbourhood is).
  3. A rule per class gives every pixel a score 0..1 (0 = not this class).
     Where two classes claim a pixel, the higher score wins later (postprocess.merge).
"""
from __future__ import annotations

import cv2
import numpy as np

from .settings import ClassInfo

KEYWORDS = {
    "forest": ["forest", "tree", "vegetation", "canopy", "wood", "jungle"],
    "grass": ["grass", "lawn", "field", "meadow", "crop", "pasture"],
    "water": ["water", "river", "lake", "pond", "pool", "sea", "canal", "reservoir"],
    "road": ["road", "street", "highway", "asphalt", "path", "pavement", "lane"],
    "building": ["building", "roof", "house", "structure"],
    "soil": ["soil", "sand", "bare", "dirt", "earth", "barren"],
}


def classic_kind(name: str) -> str | None:
    n = name.lower()
    for kind, words in KEYWORDS.items():
        if any(w in n for w in words):
            return kind
    return None


def haze_correct(rgb: np.ndarray, low: float = 2, high: float = 98) -> np.ndarray:
    lo, hi = np.percentile(rgb.reshape(-1, 3), [low, high], axis=0)
    out = (rgb.astype(np.float32) - lo) / np.maximum(hi - lo, 1)
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def features(rgb: np.ndarray, texture_window: int = 9):
    img = rgb.astype(np.float32) / 255.0
    R, G, B = img[..., 0], img[..., 1], img[..., 2]
    total = R + G + B + 1e-6
    r, g, b = R / total, G / total, B / total                  # colour proportions
    brightness = img.max(axis=2)                               # HSV "value"
    sat = (brightness - img.min(axis=2)) / (brightness + 1e-6)   # HSV saturation
    hue = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)[..., 0].astype(np.float32) * 2.0  # 0..360
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    w = (texture_window, texture_window)
    mean = cv2.blur(grey, w)
    texture = np.sqrt(np.maximum(cv2.blur(grey * grey, w) - mean * mean, 0))   # local std-dev
    return dict(r=r, g=g, b=b, brightness=brightness, sat=sat, hue=hue, texture=texture,
                exg=2 * g - r - b, blue_dom=b - np.maximum(r, g))


def _elongated(mask: np.ndarray, min_elongation: float, max_width: float = 60, min_area: int = 30) -> np.ndarray:
    """Keep only long, thin connected pieces (roads); drop compact blobs (roofs, car parks)."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, dtype=bool)
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if area < min_area:
            continue
        ys, xs = np.nonzero(labels[y:y + h, x:x + w] == i)
        (_, _), (rw, rh), _ = cv2.minAreaRect(np.column_stack([xs, ys]).astype(np.float32))
        long_side, short_side = max(rw, rh), max(min(rw, rh), 1.0)
        fill = area / max(rw * rh, 1.0)            # winding roads fill little of their box
        mean_width = area / max(long_side, 1.0)
        if mean_width > max_width:                # too wide on average -> a field, not a road
            continue
        if long_side / short_side >= min_elongation or (fill < 0.30 and mean_width < 20):
            keep[i] = True
    return keep[labels]


def classify_classic(rgb: np.ndarray, classes: list[ClassInfo], cfg: dict, log=print) -> dict[int, np.ndarray]:
    c = cfg.get("classic", {})
    g = lambda k, d: float(c.get(k, d))
    img = haze_correct(rgb) if c.get("haze_correction", True) else rgb
    f = features(img, int(c.get("texture_window", 9)))
    bri, sat, hue, tex, bdom = f["brightness"], f["sat"], f["hue"], f["texture"], f["blue_dom"]

    red_roof = (((hue < 35) | (hue > 340)) & (sat > g("roof_min_saturation", 0.35)) & (bri > 0.3))
    exg_t = g("exg_threshold", 0.04)
    green = f["exg"] > exg_t
    # Trees in shadow/haze are not very green, but they are ROUGH and fairly dark
    rough_dark = (tex > g("forest_min_texture", 0.10)) & (bri < g("forest_max_brightness", 0.50)) & ~red_roof
    smooth = tex <= g("grass_max_texture", 0.05)
    veg = (green | rough_dark) & ~red_roof

    kinds = [classic_kind(k.name) for k in classes]
    split_veg = "forest" in kinds and "grass" in kinds
    H, W = rgb.shape[:2]
    scores: dict[int, np.ndarray] = {}
    for cls, kind in zip(classes, kinds):
        if kind is None:
            log(f"  [classic] '{cls.name}': no colour rule for this class -> skipped "
                f"(use --method ai for custom classes)")
            scores[cls.id] = np.zeros((H, W), np.float32)
            continue

        if kind == "forest":
            m = (veg & ~(green & smooth)) if split_veg else veg
            s = np.clip(0.4 + f["exg"] * 3 + tex * 2, 0.3, 0.9)
        elif kind == "grass":
            m = (green & smooth & (bri > 0.35)) if split_veg else (green & smooth)
            s = np.clip(0.5 + f["exg"] * 3, 0.3, 0.9)
        elif kind == "water":
            # (a) clear blue/cyan water: pools, clean lakes, sea
            clear = ((bdom > g("water_blue_margin", 0.03)) & (sat > g("water_min_saturation", 0.35))
                     & (hue >= g("water_min_hue", 170)) & (hue <= g("water_max_hue", 212)) & (bri > g("water_min_brightness", 0.35)))
            # (b) dark, very smooth blue water (deep lakes / rivers). Shadows are rougher.
            dark = ((bdom > g("dark_water_blue_margin", 0.12)) & (bri < g("water_max_brightness", 0.35))
                    & (tex < g("dark_water_max_texture", 0.03)))
            if not c.get("detect_dark_water", False):   # off by default: shadows look the same
                dark = np.zeros_like(dark)
            # (c) deep navy water (sea, harbours): dark but STRONGLY blue and saturated.
            #     Shadows are only weakly blue, so they don't pass this.
            deep = ((bdom > g("deep_water_blue_margin", 0.25)) & (sat > g("deep_water_min_saturation", 0.60))
                    & (hue >= g("water_min_hue", 170)) & (hue <= 240)
                    & (tex < g("deep_water_max_texture", 0.05))
                    & (bri > g("deep_water_min_brightness", 0.17)))   # black shadows are darker
            m = clear | dark | deep
            s = np.clip(0.6 + bdom * 2, 0.5, 1.0)
        elif kind == "road":
            grey = sat < g("road_max_saturation", 0.18)
            blue_grey = (bdom > 0) & (bdom < 0.14) & (sat < 0.42) & (tex < g("road_max_texture", 0.07))
            m = ((grey | blue_grey) & (bri > g("road_min_brightness", 0.18))
                 & (bri < g("road_max_brightness", 0.75)) & ~green & ~red_roof & (tex < 0.12))
            m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)).astype(bool)
            m = _elongated(m, g("road_min_elongation", 3.0), g("road_max_width_px", 60))
            s = np.full((H, W), 0.55, np.float32)
        elif kind == "building":
            m = red_roof
            s = np.clip(sat, 0.5, 1)
        elif kind == "soil":
            m = ((hue >= 25) & (hue <= 50) & (sat > 0.15) & (sat < 0.5) & (bri > 0.45) & ~green & smooth)
            s = np.full((H, W), 0.45, np.float32)
        scores[cls.id] = np.where(m, s, 0).astype(np.float32)
        log(f"  [classic] {cls.name:<12} rule '{kind}': {int(m.sum()):,} pixels")
    return scores


def color_check_masks(rgb: np.ndarray, classes: list[ClassInfo], cfg: dict) -> dict[int, np.ndarray]:
    """For classes with 'color_check' in config.yaml, return a True/False map of pixels whose
    COLOUR fits that kind (e.g. 'water'). The AI method uses it to reject outlines that the
    AI labelled e.g. "water" but which contain no water-coloured pixels (blue-grey roofs)."""
    from dataclasses import replace
    want = [c for c in classes if c.color_check]
    if not want:
        return {}
    fake = [replace(c, name=c.color_check) for c in want]
    # The AI already decided WHERE the object is, so the check may be generous:
    # also accept dark, smooth water (shadows can't fool it inside an AI "water" outline).
    check_cfg = dict(cfg)
    check_cfg["classic"] = {**cfg.get("classic", {}), "detect_dark_water": True}
    scores = classify_classic(rgb, fake, check_cfg, log=lambda *a, **k: None)
    return {cid: s > 0 for cid, s in scores.items()}
