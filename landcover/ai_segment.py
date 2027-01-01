"""AI method: text-prompted segmentation with LangSAM (GroundingDINO + Segment Anything 2).

For every tile of the image and every class in the prompt:
  1. GroundingDINO reads the text (e.g. "trees") and draws boxes around matching things,
     each box with a confidence score.
  2. SAM 2 draws the exact outline (mask) inside each box.
  3. Each pixel of a mask gets the box's confidence score.
Tiles are merged back (higher score wins where tiles overlap).
"""
from __future__ import annotations

import json
import os
import time
import warnings
from pathlib import Path

import numpy as np

from .settings import ClassInfo
from .tiling import make_tiles, paste_max

_MODEL = None


def _folder_size_mb(path: str) -> float:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total / 1024 / 1024


def load_model(sam_model: str, log=print):
    """Load LangSAM once (downloads the weights the first time)."""
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    warnings.filterwarnings("ignore")
    cache = os.environ.get("HF_HOME", "")
    first_time = not (cache and Path(cache).exists() and _folder_size_mb(cache) > 100)
    if first_time:
        log("  First run: downloading AI model weights (about 1.1 GB, only once)...")
        log(f"  They are saved in: {Path(cache).parent if cache else '~/.cache'}")
    log(f"  Loading LangSAM (GroundingDINO Swin-B + {sam_model})...")
    t = time.time()
    import contextlib, io
    from samgeo.text_sam import LangSAM
    with contextlib.redirect_stdout(io.StringIO()):
        _MODEL = LangSAM(model_type=sam_model)
    log(f"  Model ready in {time.time() - t:.0f} s (device: {_MODEL.device}).")
    if first_time and cache:
        root = Path(cache).parent
        log(f"  Model files now use {_folder_size_mb(str(root)):,.0f} MB in {root}")
    return _MODEL


def _segment_tile(model, tile_rgb: np.ndarray, cls: ClassInfo, phrase: str,
                  max_box_fraction: float, check: np.ndarray | None = None,
                  diagnostics=None) -> tuple[np.ndarray, int, int, int]:
    """Return (score map for one class in one tile, objects kept, giant boxes ignored,
    objects rejected by the colour check)."""
    import contextlib, io
    from PIL import Image
    h, w = tile_rgb.shape[:2]
    score = np.zeros((h, w), np.float32)
    image = Image.fromarray(tile_rgb)
    model.source = None     # make SAM use this tile, not a file path
    with contextlib.redirect_stdout(io.StringIO()):
        boxes, logits, _ = model.predict_dino(image, phrase, cls.box_threshold, cls.text_threshold)
    if len(boxes) == 0:
        return score, 0, 0, 0

    # For broad words ("water", "trees") GroundingDINO often adds a box around the WHOLE tile,
    # which only means "this exists somewhere here". Segmenting that box gives random results,
    # so boxes bigger than max_box_fraction of the tile are ignored.
    b = boxes.numpy()
    frac = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) / float(w * h)
    keep = frac <= max_box_fraction
    giant = int((~keep).sum())
    if diagnostics is not None:
        accepted = []
        for box, fraction, conf, ok in zip(b, frac, logits.numpy().reshape(-1), keep):
            x1, y1, x2, y2 = map(float, box)
            row = dict(x=x1, y=y1, width=x2-x1, height=y2-y1, fraction=float(fraction),
                       confidence=float(conf), mask_pixels=None, decision="pending" if ok else "oversize")
            diagnostics.append(row)
            if ok:
                accepted.append(row)
    if not keep.any():
        return score, 0, giant, 0
    boxes, logits = boxes[keep], logits[keep]

    with contextlib.redirect_stdout(io.StringIO()):
        masks = model.predict_sam(image, boxes)
    masks = masks.cpu().numpy() if hasattr(masks, "cpu") else np.asarray(masks)
    masks = masks.reshape(-1, h, w)
    kept = rejected = 0
    for index, (m, conf) in enumerate(zip(masks, logits.numpy().reshape(-1))):
        m = m > 0
        if diagnostics is not None:
            accepted[index].update(mask_pixels=int(m.sum()), decision="empty")
        if not m.any():
            continue
        if check is not None and check[m].mean() < cls.color_check_min:
            if diagnostics is not None:
                accepted[index]["decision"] = "colour"
            rejected += 1          # e.g. "water" outline with no water-coloured pixels
            continue
        if diagnostics is not None:
            accepted[index]["decision"] = "kept"
        kept += 1
        # every pixel of the outline gets the box's confidence (used by the overlap rule)
        np.maximum(score, np.where(m, float(conf), 0).astype(np.float32), out=score)
    return score, kept, giant, rejected


def classify_ai(rgb: np.ndarray, classes: list[ClassInfo], cfg: dict, tile_cfg: dict,
                log=print, progress=lambda f: None) -> dict[int, np.ndarray]:
    ai = cfg.get("ai", {})
    H, W = rgb.shape[:2]
    tiles = make_tiles(H, W, **tile_cfg)
    model = load_model(ai.get("sam_model", "sam2-hiera-tiny"), log=log)
    log(f"  Image split into {len(tiles)} tile(s) of up to {tile_cfg.get('tile_size', 1024)} px."
        f" Spacing: {tile_cfg.get('spacing', 'legacy')}.")
    scores = {c.id: np.zeros((H, W), np.float32) for c in classes}
    found = {c.id: 0 for c in classes}
    steps, done = len(tiles) * sum(len(c.ai_prompts) for c in classes), 0
    max_frac = float(ai.get("max_box_fraction", 0.8))
    from .classic import color_check_masks
    checks = color_check_masks(rgb, classes, cfg)
    for cls in classes:
        if cls.color_check:
            log(f"  Colour check for '{cls.name}': outlines need >= {cls.color_check_min:.0%} "
                f"'{cls.color_check}'-coloured pixels")
    for ti, tile in enumerate(tiles, 1):
        tile_rgb = np.ascontiguousarray(rgb[tile.slices])
        for cls in classes:
          for phrase in cls.ai_prompts:     # each phrase is searched separately, results merged
            t = time.time()
            chk = checks[cls.id][tile.slices] if cls.id in checks else None
            boxes = [] if os.environ.get("LANDCOVER_BOX_LOG") == "1" else None
            s, n, giant, rej = _segment_tile(model, tile_rgb, cls, phrase, max_frac, chk, boxes)
            if boxes is not None:
                log("BOXES " + json.dumps(dict(tile=ti, window=vars(tile), class_id=cls.id,
                                               phrase=phrase, boxes=boxes)))
            paste_max(scores[cls.id], tile, s)
            found[cls.id] += n
            done += 1
            log(f"  tile {ti}/{len(tiles)}  {cls.name:<12} '{phrase}'  "
                f"objects={n:<3}" + (f" (ignored {giant} whole-tile box)" if giant else "")
                + (f" (rejected {rej} by colour check)" if rej else "")
                + f"  {time.time() - t:.0f}s")
            progress(done / steps)
    for cls in classes:
        px = int((scores[cls.id] > 0).sum())
        log(f"  [ai] {cls.name:<12} {found[cls.id]} object(s), {px:,} pixels before clean-up")

    # Hybrid: classes with add_color_rule also get the pixels found by the colour rule
    # (e.g. small swimming pools that are too tiny for the AI to see).
    hybrid = [c for c in classes if c.add_color_rule]
    if hybrid:
        from dataclasses import replace
        from .classic import classify_classic
        fake = [replace(c, name=c.color_check or c.name) for c in hybrid]
        extra = classify_classic(rgb, fake, cfg, log=lambda *a, **k: None)
        for c in hybrid:
            added = int(((extra[c.id] > 0) & (scores[c.id] == 0)).sum())
            np.maximum(scores[c.id], extra[c.id], out=scores[c.id])
            log(f"  [colour rule] {c.name:<12} +{added:,} pixels added (add_color_rule: true)")
    return scores
