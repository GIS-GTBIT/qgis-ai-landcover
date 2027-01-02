"""Stages 6B through 6E. Run matched AI comparisons in separate output directories."""
import argparse
import csv
import json
import os
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import rasterio

from landcover.ai_segment import full_image_plan
from landcover.settings import PROJECT_DIR, apply_overrides, build_classes, load_config, model_dir, parse_prompt
from landcover.tiling import make_tiles
from tile_edge_baseline import CASES, OUTPUTS, digest, hardware, inspect_outputs, longest_change

SAMPLES = {"sample": "sample.jpg.jpeg", "satellite": "satellite.png"}
VARIANTS = {
    "default": None, "baseline": None,
    "A": "ai.max_box_fraction=0.4",
    "B": "tiling.tile_size=1024",
    "C": "classes.building.ai_prompt=house roof",
    **{f"D{n}": f"tiling.overlap={n}" for n in (64, 192, 256)},
}


# Keep the default 6B suite unchanged. Select the spacing pair explicitly.
STAGE_6B = tuple(VARIANTS)
VARIANTS.update(legacy="tiling.spacing=legacy", even="tiling.spacing=even")
HYBRID = {"legacy-full": "legacy", "even-full": "even"}
EDGES = {"even-edge": "even", "even-full-edge": "even-full"}


def axis_geometry(origins, size):
    starts = sorted(set(origins))
    steps = [b - a for a, b in zip(starts, starts[1:])]
    # Sweep interval endpoints, counting each coordinate once regardless of overlap depth.
    events = Counter(starts)
    events.subtract(x + size for x in starts)
    previous = depth = peak = single = 0
    for x in sorted(events):
        if depth == 1:
            single += x - previous
        depth += events[x]
        peak = max(peak, depth)
        previous = x
    return dict(origins=starts, steps=steps, overlaps=[size - d for d in steps],
                min_step=min(steps, default=None), max_step=max(steps, default=None),
                single=single, peak=peak)


def geometry(tiles, width, height):
    """The grid is a Cartesian product, so axis coverage counts multiply."""
    x = axis_geometry((t.col for t in tiles), tiles[0].width)
    y = axis_geometry((t.row for t in tiles), tiles[0].height)
    pixels = width * height
    return dict(x=x, y=y, repeated_pixels=pixels - x["single"] * y["single"],
                extra_visits=sum(t.width * t.height for t in tiles) - pixels,
                peak_coverage=x["peak"] * y["peak"])


def plan(case, variant, width, height):
    cfg = load_config()
    mode = EDGES.get(variant, variant)
    spacing = HYBRID.get(mode, mode)
    override = VARIANTS[spacing]
    overrides = [override] if override else []
    if spacing in ("legacy", "even"):
        overrides.append("ai.full_image.enabled=" + str(mode in HYBRID).lower())
        overrides.append("ai.edge_reconciliation.enabled=" + str(variant in EDGES).lower())
    apply_overrides(cfg, overrides)
    names = parse_prompt(CASES[case][3] if case in CASES else cfg["default_prompt"])
    if variant != "default" and "building" not in names:
        names.append("building")
    tiles = make_tiles(height, width, **cfg["tiling"])
    return dict(case=case, variant=variant, override=override, overrides=overrides, config=cfg,
                full_image=full_image_plan(cfg["ai"], width, height, len(tiles)),
                prompt=", ".join(names), classes=[vars(c) for c in build_classes(names, cfg)],
                width=width, height=height, tiles=[vars(t) for t in tiles], tile_count=len(tiles),
                geometry=geometry(tiles, width, height))


def seams(labels, tiles):
    result = {}
    for name, array, pos, size in (("horizontal", labels, "row", "height"),
                                   ("vertical", labels.T, "col", "width")):
        borders = {edge for t in tiles for edge in (t[pos], t[pos]+t[size])
                   if 0 < edge < len(array)}
        result[name] = longest_change(array, borders) if borders else None
    return result


def git(*args):
    return subprocess.check_output(["git", *args], cwd=PROJECT_DIR, text=True).strip()


def cached_revisions(cfg):
    home = Path(os.environ.get("HF_HOME", model_dir(cfg) / "huggingface"))
    hub = Path(os.environ.get("HF_HUB_CACHE", home / "hub"))
    return {ref.parents[1].name: ref.read_text().strip()
            for ref in hub.glob("models--*/refs/main")
            if ref.parents[1].name in {"models--bert-base-uncased", "models--ShilongLiu--GroundingDINO",
                                       "models--facebook--" + cfg["ai"]["sam_model"]}}


def verify_inference(record, text):
    def rows(tag):
        return [json.loads(line[len(tag)+1:]) for line in text.splitlines() if line.startswith(tag+" ")]

    phrases = [(c["id"], p) for c in record["classes"] for p in c["ai_prompts"]]
    tiles = [(i, t, k, p) for i, t in enumerate(record["tiles"], 1) for k, p in phrases]
    if [(r["tile"], r["window"], r["class_id"], r["phrase"]) for r in rows("BOXES")] != tiles:
        raise ValueError("Observed AI windows or phrases differ from plan")
    plan = record["full_image"]
    size = plan["inference"]
    full = [(size, k, p) for k, p in phrases] if size else []
    if [(r["size"], r["class_id"], r["phrase"]) for r in rows("FULL_BOXES")] != full:
        raise ValueError("Full-image windows or phrases differ from plan")
    events = rows("FULL_IMAGE")
    tiled, = rows("TILED")
    coverage, = rows("AI_COVERAGE")
    if (len(events) != (2 if size else 1)
            or events[0] != dict(plan, status="planned" if size else "skipped")
            or (size and (events[1]["status"] != "completed" or events[1]["calls"] != len(full)))
            or tiled["calls"] != len(tiles) or coverage["calls"] != len(tiles)+len(full)):
        raise ValueError("Inference pass status or call count differs from plan")
    edges, = rows("EDGES")
    enabled = record["config"]["ai"].get("edge_reconciliation", {}).get("enabled", False)
    reason = None
    if not enabled:
        reason = "disabled"
    elif len(record["tiles"]) == 1:
        reason = "single_tile"
    elif not record["geometry"]["repeated_pixels"] or min(record["width"], record["height"]) <= 2:
        reason = "no_shared_margin"
    if edges["status"] != ("skipped" if reason else "completed") or edges.get("reason") != reason:
        raise ValueError("Edge reconciliation differs from plan")
    record.update(tiled=tiled, full_events=events, fusion=rows("FUSION"), coverage=coverage, edges=edges)


def run(folder, image, record):
    folder.mkdir(parents=True)
    stem = image.name.split(".")[0]
    cmd = [sys.executable, "classify.py", str(image), "--method", "ai",
           "--prompt", record["prompt"], "--out", str(folder)]
    for override in record["overrides"]:
        cmd.extend(["--set", override])
    record.update(command=cmd, status="started", output_dir=str(folder))
    manifest = folder / "run.json"
    manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(folder, flush=True)
    try:
        with (folder / "execution.log").open("wb") as log:
            start = time.perf_counter()
            proc = subprocess.run(cmd, cwd=PROJECT_DIR, stdout=log, stderr=subprocess.STDOUT,
                                  env=dict(os.environ, LANDCOVER_BOX_LOG="1"))
            record.update(seconds=round(time.perf_counter()-start, 3), exit_code=proc.returncode)
        proc.check_returncode()
        text = (folder / "execution.log").read_text(encoding="utf-8", errors="replace")
        record["model_log"] = [line.strip() for line in text.splitlines()
                               if "Loading LangSAM" in line or "Model ready" in line]
        record["cached_revisions"] = cached_revisions(record["config"])
        if f"Image split into {record['tile_count']} tile(s)" not in text:
            raise ValueError("Tile count differs from plan")
        verify_inference(record, text)
        if not (folder / f"{stem}_preview.png").is_file():
            raise ValueError("Missing preview")
        results = inspect_outputs(folder, stem, record["width"], record["height"], record["prompt"])
        with rasterio.open(folder / f"{stem}_classified.tif") as src:
            results["seams"] = seams(src.read(1), record["tiles"])
        record.update(status="verified", results=results)
    except BaseException as exc:
        record.update(status="failed", error=str(exc))
        raise
    finally:
        record["outputs"] = sorted(str(p) for p in folder.iterdir())
        manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")


def summary(r):
    results = r["results"]
    row = dict(case=r["case"], variant=r["variant"], seconds=r["seconds"], tiles=r["tile_count"])
    if "coverage" in r:
        stats = r["edges"]
        row.update(edge_status=stats["status"], edge_reason=stats.get("reason"))
        for key in ("strip_pixels", "conflict_pixels", "agreement", "increased", "reduced", "regions"):
            row[key] = stats.get(key)
        row.update(width=r["width"], height=r["height"], calls=r["coverage"]["calls"],
                   ai_mask_px=r["coverage"]["pixels"], full_status=r["full_events"][-1]["status"],
                   full_reason=r["full_image"]["reason"], full_size=r["full_image"]["inference"])
    if "geometry" in r:
        g = r["geometry"]
        row["spacing"] = r["config"]["tiling"].get("spacing", "legacy")
        for axis in ("x", "y"):
            for key in ("origins", "overlaps", "min_step", "max_step"):
                row[f"{axis}_{key}"] = g[axis][key]
        for key in ("repeated_pixels", "extra_visits", "peak_coverage"):
            row[key] = g[key]
    for direction, edge in results["seams"].items():
        row[direction] = edge["length"] if edge else None
    if "building" in r["prompt"].split(", "):
        row["largest_building_px"] = results.get("largest_building_xywh_pixels", [0])[-1]
    row.update({a["class_name"]: int(a["pixels"]) for a in results["areas"]})
    return row


def print_geometry(case, width, height):
    comparisons = {}
    for mode in ("legacy", "even"):
        record = plan(case, mode, width, height)
        comparisons[mode] = dict(tiling=record["config"]["tiling"], tile_count=record["tile_count"],
                                 **record["geometry"])
    print(json.dumps(dict(case=case, width=width, height=height, geometry_only=comparisons), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=[*SAMPLES, *CASES])
    parser.add_argument("--original", type=Path)
    parser.add_argument("--variants", nargs="+", choices=[*VARIANTS, *HYBRID, *EDGES], default=STAGE_6B)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--geometry", action="store_true",
                        help="Compare legacy and even windows only. Originals need no image files.")
    args = parser.parse_args()
    if args.case in CASES:
        stem, w, h, _ = CASES[args.case]
        image = args.original or PROJECT_DIR / "samples" / (stem+".jfif")
        if image.name != stem+".jfif":
            parser.error(f"Expected {stem}.jfif")
    else:
        if args.original:
            parser.error("--original is only for city or village")
        image = PROJECT_DIR / "samples" / SAMPLES[args.case]
    if args.geometry and args.case in CASES:
        print_geometry(args.case, w, h)
        return
    image = image.resolve()
    if not image.is_file():
        parser.error(f"Missing original {image}")
    with rasterio.open(image) as src:
        if src.count < 3 or (args.case in CASES and (src.width, src.height) != (w, h)):
            parser.error("Unexpected input dimensions or bands")
        if args.geometry:
            print_geometry(args.case, src.width, src.height)
            return
        plans = [plan(args.case, v, src.width, src.height) for v in dict.fromkeys(args.variants)]
    if args.plan:
        print(json.dumps(plans, indent=2))
        return
    root = OUTPUTS / "phase2" / "experiments" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") / args.case
    context = dict(image=str(image), image_sha256=digest(image), git_sha=git("rev-parse", "HEAD"),
                   changes=git("status", "--short"), hardware=hardware(),
                   detector="GroundingDINO Swin-B", diagnostics=True,
                   source_hashes={str(p.relative_to(PROJECT_DIR)): digest(p) for p in
                                  [PROJECT_DIR / "classify.py", PROJECT_DIR / "config.yaml",
                                   *PROJECT_DIR.glob("landcover/*.py"), *PROJECT_DIR.glob("tile_edge*.py")]})
    fields = None
    revisions = None
    for record in plans:
        if revisions is not None and cached_revisions(record["config"]) != revisions:
            raise RuntimeError("Model cache changed during experiment")
        if digest(image) != context["image_sha256"] or any(
                digest(PROJECT_DIR / p) != sha for p, sha in context["source_hashes"].items()):
            raise RuntimeError("Input or code changed during experiment")
        record.update(context)
        run(root / record["variant"], image, record)
        if revisions is not None and record["cached_revisions"] != revisions:
            raise RuntimeError("Model cache changed during experiment")
        revisions = record["cached_revisions"]
        row = summary(record)
        if fields is None:
            # All variants share the same columns, except default can omit building.
            fields = list(dict.fromkeys([*row, "largest_building_px", "building"]))
        with (root / "comparison.csv").open("a", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            if not stream.tell():
                writer.writeheader()
            writer.writerow(row)
        print(row, flush=True)


if __name__ == "__main__":
    main()
