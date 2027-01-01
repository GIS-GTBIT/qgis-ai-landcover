"""Stage 6A. Inspect saved examples or capture a fresh, separate AI run."""
import argparse
import csv
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import cv2
import numpy as np
import rasterio

from landcover.settings import PROJECT_DIR, load_config
from landcover.tiling import make_tiles

CASES = {
    "city": ("gisImage", 1161, 799, "road, building, forest, grass"),
    "village": ("plot_3782_plot_images_1", 1656, 855, "forest, grass, road"),
}
OUTPUTS = PROJECT_DIR / "outputs"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def longest_change(array, boundaries=None):
    """Longest continuous change across adjacent rows. Transpose for columns."""
    best = {"length": 0}
    for i in range(1, len(array)) if boundaries is None else sorted(boundaries):
        changed = array[i] != array[i - 1]
        edges = np.flatnonzero(np.diff(np.r_[False, changed, False]))
        for start, stop in edges.reshape(-1, 2):
            if stop - start > best["length"]:
                best = dict(length=int(stop - start), boundary=i,
                            start=int(start), stop=int(stop))
    return best


def inspect_outputs(folder, stem, width, height, prompt):
    tif = folder / f"{stem}_classified.tif"
    with rasterio.open(tif) as src:
        labels = src.read(1)
    if labels.shape != (height, width):
        raise ValueError(f"Unexpected dimensions in {tif}")
    with (folder / f"{stem}_areas.csv").open(encoding="utf-8-sig", newline="") as f:
        areas = list(csv.DictReader(f))
    names = ["unclassified", *prompt.split(", ")]
    counts = np.bincount(labels.ravel(), minlength=len(names)).tolist()
    if (len(counts) != len(names) or
            sorted((int(r["class_id"]), r["class_name"], int(r["pixels"])) for r in areas)
            != [(i, name, counts[i]) for i, name in enumerate(names)]):
        raise ValueError("Area CSV and raster or expected classes disagree")
    result = dict(raster_sha256=digest(tif), areas=areas,
                  horizontal=longest_change(labels), vertical=longest_change(labels.T))
    if "building" in names and counts[names.index("building")]:
        mask = (labels == names.index("building")).astype("uint8")
        stats = cv2.connectedComponentsWithStats(mask, connectivity=4)[2][1:]
        result["largest_building_xywh_pixels"] = stats[stats[:, 4].argmax()].tolist()
    return result


def hardware():
    import torch
    cpu = platform.processor()
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0]
    return dict(os=platform.platform(), cpu=cpu, logical_cpus=os.cpu_count(),
                cuda_devices=[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
                python=platform.python_version(), packages={p: version(p) for p in
                ("torch", "segment-geospatial", "groundingdino-py", "sam2", "transformers")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("--original", type=Path, help="Run AI on this original instead of inspecting saved results")
    parser.add_argument("--spacing", choices=("legacy", "even"), help="Override tiling.spacing for this run")
    args = parser.parse_args()
    stem, width, height, prompt = CASES[args.case]
    cfg = load_config()
    if args.spacing:
        cfg["tiling"]["spacing"] = args.spacing
    tiles = make_tiles(height, width, **cfg["tiling"])
    plan = dict(case=args.case, width=width, height=height, prompt=prompt,
                tiling=cfg["tiling"], tile_count=len(tiles), tiles=[vars(t) for t in tiles])
    if not args.original:
        print(json.dumps(dict(current_plan=plan, historical=inspect_outputs(
            OUTPUTS / stem, stem, width, height, prompt)), indent=2))
        return 0

    image = args.original.resolve()
    if not image.is_file() or image.name != stem + ".jfif":
        parser.error(f"Supply the original {stem}.jfif for {args.case}")
    with rasterio.open(image) as src:
        if (src.width, src.height) != (width, height) or src.count < 3:
            parser.error(f"Expected {width} x {height} RGB input")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=PROJECT_DIR, text=True).strip()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = OUTPUTS / "phase2" / "tile-edges" / stamp / args.case
    command = [sys.executable, "classify.py", str(image), "--method", "ai",
               "--prompt", prompt, "--out", str(folder)]
    if args.spacing:
        command.extend(["--set", f"tiling.spacing={args.spacing}"])
    record = dict(**plan, git_sha=git("rev-parse", "HEAD"),
                  pipeline_changes=git("status", "--short", "--", "classify.py", "config.yaml", "landcover"),
                  image=image.name, image_sha256=digest(image), config=cfg,
                  hardware=hardware(), command=command, status="started")
    folder.mkdir(parents=True, exist_ok=False)
    print(folder, flush=True)
    manifest = folder / "run.json"
    manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    with (folder / "execution.log").open("wb") as log:
        start = time.perf_counter()
        run = subprocess.run(command, cwd=PROJECT_DIR, stdout=log, stderr=subprocess.STDOUT)
        record.update(seconds=time.perf_counter() - start, exit_code=run.returncode,
                      status="failed" if run.returncode else "unverified")
    manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    if run.returncode:
        return run.returncode
    if not (folder / f"{stem}_preview.png").is_file():
        raise FileNotFoundError("Missing preview")
    record.update(status="verified", results=inspect_outputs(folder, stem, width, height, prompt))
    manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
