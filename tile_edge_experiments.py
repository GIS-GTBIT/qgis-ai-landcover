"""Stages 6B and 6C. Run one-factor AI comparisons in separate output directories."""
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
    override = VARIANTS[variant]
    if override:
        apply_overrides(cfg, [override])
    names = parse_prompt(CASES[case][3] if case in CASES else cfg["default_prompt"])
    if variant != "default" and "building" not in names:
        names.append("building")
    tiles = make_tiles(height, width, **cfg["tiling"])
    return dict(case=case, variant=variant, override=override, config=cfg,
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


def run(folder, image, record):
    folder.mkdir(parents=True)
    stem = image.name.split(".")[0]
    cmd = [sys.executable, "classify.py", str(image), "--method", "ai",
           "--prompt", record["prompt"], "--out", str(folder)]
    if record["override"]:
        cmd.extend(["--set", record["override"]])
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
        actual = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("BOXES ")]
        observed = [(row["tile"], row["window"], row["class_id"], row["phrase"]) for row in actual]
        expected = [(i, tile, c["id"], phrase) for i, tile in enumerate(record["tiles"], 1)
                    for c in record["classes"] for phrase in c["ai_prompts"]]
        if observed != expected:
            raise ValueError("Observed AI windows or phrases differ from plan")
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
    parser.add_argument("--variants", nargs="+", choices=VARIANTS, default=STAGE_6B)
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
