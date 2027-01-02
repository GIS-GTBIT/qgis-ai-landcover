"""AI method: text-prompted segmentation with LangSAM (GroundingDINO + Segment Anything 2).

For every tile of the image and every class in the prompt:
  1. GroundingDINO reads the text (e.g. "trees") and draws boxes around matching things,
     each box with a confidence score.
  2. SAM 2 draws the exact outline (mask) inside each box.
  3. Each pixel of a mask gets the box's confidence score.
Tiles merge by maximum. Optional full-image gap filling and confidence
reconciliation run before the extra colour rule.
"""
from __future__ import annotations

import json
import os
import time
import warnings
from pathlib import Path

import numpy as np

from . import edge_reconciliation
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


def full_image_plan(ai, width, height, tile_count):
    options = ai.get("full_image", {})
    if not isinstance(options, dict):
        raise ValueError("ai.full_image must be a mapping")
    enabled = options.get("enabled", False)
    limit = options.get("max_dimension", 1024)
    if type(enabled) is not bool:
        raise ValueError("ai.full_image.enabled must be true or false")
    if type(limit) is not int or limit <= 0:
        raise ValueError("ai.full_image.max_dimension must be a positive integer")
    reason = "disabled" if not enabled else "single_tile" if tile_count == 1 else None
    scale = min(1, limit / max(width, height))
    return dict(enabled=enabled, reason=reason, original=[width, height],
                inference=None if reason else [max(1, round(d * scale)) for d in (width, height)])


def _fuse(target, candidate, occupied):
    """Fill only tiled gaps in components with >=10% matching tiled support."""
    import cv2
    count, labels = cv2.connectedComponents((candidate > 0).astype(np.uint8), connectivity=4)
    if count == 1:
        return
    sizes = np.bincount(labels.ravel(), minlength=count)
    # Never let an earlier full-image phrase provide support for a later one.
    hits = np.bincount(labels[occupied & (target > 0)], minlength=count)
    supported = hits * 10 >= sizes
    supported[0] = False
    np.maximum(target, candidate, out=target, where=supported[labels] & ~occupied)


def _full_pass(model, rgb, classes, checks, max_frac, plan, scores, log, advance, edges=None):
    import cv2
    size = tuple(plan["inference"])
    original = tuple(plan["original"])
    image = rgb if size == original else cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
    occupied = np.zeros(rgb.shape[:2], bool)
    for layer in scores.values():
        occupied |= layer > 0
    for cls in classes:
        check = checks.get(cls.id)
        if check is not None and size != original:
            # Fraction of original colour evidence in each reduced pixel.
            check = cv2.resize(check.astype(np.float32), size, interpolation=cv2.INTER_AREA)
        target = scores[cls.id]
        before = int(np.count_nonzero(target))
        for phrase in cls.ai_prompts:
            boxes = [] if os.environ.get("LANDCOVER_BOX_LOG") == "1" else None
            s, n, giant, rej = _segment_tile(model, image, cls, phrase, max_frac, check, boxes)
            if boxes is not None:
                log("FULL_BOXES " + json.dumps(dict(size=size, class_id=cls.id, phrase=phrase,
                                                    boxes=boxes)))
            if size != original:
                s = cv2.resize(s, original, interpolation=cv2.INTER_NEAREST_EXACT)
            if edges is not None:
                edges.support(cls.id, s)
            _fuse(target, s, occupied)
            log("FULL_MASK " + json.dumps(dict(class_id=cls.id, phrase=phrase, masks=n,
                                               oversize=giant, colour_rejected=rej,
                                               projected_pixels=int(np.count_nonzero(s)),
                                               peak_confidence=float(s.max()))))
            advance()
        log("FUSION " + json.dumps(dict(class_id=cls.id, tiled_pixels=before,
                                        added_pixels=int(np.count_nonzero(target))-before)))
    return int(occupied.sum())


def classify_ai(rgb: np.ndarray, classes: list[ClassInfo], cfg: dict, tile_cfg: dict,
                log=print, progress=lambda f: None) -> dict[int, np.ndarray]:
    ai = cfg.get("ai", {})
    H, W = rgb.shape[:2]
    tiles = make_tiles(H, W, **tile_cfg)
    plan = full_image_plan(ai, W, H, len(tiles))
    reconcile = edge_reconciliation.enabled(ai)
    edges = edge_reconciliation.EdgeEvidence(tiles, (H, W), classes) if reconcile else None
    if edges is not None and not edges.index.size:
        edges = None
    active = plan["reason"] is None
    log("FULL_IMAGE " + json.dumps(dict(plan, status="planned" if active else "skipped")))
    model = load_model(ai.get("sam_model", "sam2-hiera-tiny"), log=log)
    log(f"  Image split into {len(tiles)} tile(s) of up to {tile_cfg.get('tile_size', 1024)} px."
        f" Spacing: {tile_cfg.get('spacing', 'legacy')}.")
    scores = {c.id: np.zeros((H, W), np.float32) for c in classes}
    found = {c.id: 0 for c in classes}
    steps = (len(tiles) + int(active)) * sum(len(c.ai_prompts) for c in classes)
    done = 0

    def advance():
        nonlocal done
        done += 1
        progress(done / steps)

    max_frac = float(ai.get("max_box_fraction", 0.8))
    from .classic import color_check_masks
    checks = color_check_masks(rgb, classes, cfg)
    for cls in classes:
        if cls.color_check:
            log(f"  Colour check for '{cls.name}': outlines need >= {cls.color_check_min:.0%} "
                f"'{cls.color_check}'-coloured pixels")
    start = time.perf_counter()
    for ti, tile in enumerate(tiles, 1):
        tile_rgb = np.ascontiguousarray(rgb[tile.slices])
        if edges is not None:
            edges.start_tile(tile)
        for cls in classes:
            if edges is not None:
                current = np.zeros(tile_rgb.shape[:2], np.float32)
            for phrase in cls.ai_prompts:     # each phrase is searched separately, results merged
                t = time.time()
                chk = checks[cls.id][tile.slices] if cls.id in checks else None
                boxes = [] if os.environ.get("LANDCOVER_BOX_LOG") == "1" else None
                s, n, giant, rej = _segment_tile(model, tile_rgb, cls, phrase, max_frac, chk, boxes)
                if boxes is not None:
                    log("BOXES " + json.dumps(dict(tile=ti, window=vars(tile), class_id=cls.id,
                                                   phrase=phrase, boxes=boxes)))
                if edges is None:
                    paste_max(scores[cls.id], tile, s)
                else:
                    np.maximum(current, s, out=current)
                found[cls.id] += n
                log(f"  tile {ti}/{len(tiles)}  {cls.name:<12} '{phrase}'  "
                    f"objects={n:<3}" + (f" (ignored {giant} whole-tile box)" if giant else "")
                    + (f" (rejected {rej} by colour check)" if rej else "")
                    + f"  {time.time() - t:.0f}s")
                advance()
            if edges is not None:
                edges.observe(cls.id, scores[cls.id][tile.slices], current)
                paste_max(scores[cls.id], tile, current)
        if edges is not None:
            edges.finish_tile()
    for cls in classes:
        px = int((scores[cls.id] > 0).sum())
        log(f"  [ai] {cls.name:<12} {found[cls.id]} object(s), {px:,} pixels before clean-up")
    tile_calls = done
    log("TILED " + json.dumps(dict(calls=tile_calls, seconds=time.perf_counter()-start,
                                   masks=found, peak_confidence={k: float(v.max()) for k, v in scores.items()})))
    if active:
        start = time.perf_counter()
        try:
            tiled_pixels = _full_pass(model, rgb, classes, checks, max_frac, plan, scores, log, advance, edges)
        except Exception as exc:
            log("FULL_IMAGE " + json.dumps(dict(status="failed", reason=repr(exc),
                                               completed_calls=done-tile_calls, seconds=time.perf_counter()-start)))
            raise
        log("FULL_IMAGE " + json.dumps(dict(status="completed", calls=done-tile_calls,
                                           tiled_pixels=tiled_pixels, seconds=time.perf_counter()-start)))

    if edges is not None:
        start = time.perf_counter()
        stats = edges.apply(scores)
        log("EDGES " + json.dumps(dict(status="completed", seconds=time.perf_counter()-start, **stats)))
        del edges
    else:
        reason = "disabled" if not reconcile else "single_tile" if len(tiles) == 1 else "no_shared_margin"
        log("EDGES " + json.dumps(dict(status="skipped", reason=reason)))

    if os.environ.get("LANDCOVER_BOX_LOG") == "1":
        covered = np.zeros((H, W), bool)
        for layer in scores.values():
            covered |= layer > 0
        log("AI_COVERAGE " + json.dumps(dict(pixels=int(covered.sum()), calls=done)))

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
