"""
AI Land-Cover Classification - command-line tool

Examples:
    python classify.py samples/sample.jpg --prompt "road, waterbody, forest"
    python classify.py my_image.tif --prompt "road, building, grass"
    python classify.py photo.jpg --prompt "forest, waterbody" --pixel-size 0.5
    python classify.py samples/sample.jpg --prompt "road, waterbody, forest" --method classic   (quick test)

Outputs (in the --out folder, default "outputs/<image name>/"):
    <name>_classified.tif   classified raster (pixel value = class number)
    <name>_classified.qml   QGIS colour style for the raster
    <name>_landcover.gpkg   polygons with class_name and area columns
    <name>_landcover.qml    QGIS colour style for the polygons
    <name>_preview.png      colour picture with legend
    <name>_areas.csv        area / percentage per class
    <name>_classes.csv      class number -> name -> colour (legend)
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

# Make "import landcover" work no matter which folder you run this from
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Windows consoles sometimes can't print special characters - never crash because of that
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except Exception:
    pass


def log(msg: str = "") -> None:
    print(msg, flush=True)


def progress(pct: float) -> None:
    """Machine-readable progress line (the QGIS script turns this into a progress bar)."""
    print(f"PROGRESS {pct:.0f}", flush=True)


def gpu_available() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


QUICK_TEST_NOTE = "Quick test mode (colour rules), less accurate for roads"


def choose_method(requested: str) -> str:
    if requested in ("ai", "classic"):
        if requested == "ai" and not gpu_available():
            log("WARNING: No NVIDIA GPU (CUDA) found - the AI method will run on the CPU.")
            log("         It works, but is slow (about 15-25 seconds per phrase per tile, plus ~1 minute to load).")
        return requested
    # auto
    if gpu_available():
        log("GPU (CUDA) found -> using the AI method (LangSAM).")
        return "ai"
    log("WARNING: No NVIDIA GPU (CUDA) found. The AI method (LangSAM) will be SLOW on the CPU.")
    if sys.stdin and sys.stdin.isatty():
        ans = input("Use [a]i anyway (slow, better) or [c]lassic (fast, simpler)? [a/c]: ").strip().lower()
        return "classic" if ans.startswith("c") else "ai"
    log("         Not running interactively -> using the CLASSIC method. Add --method ai to force AI.")
    return "classic"


LAST_OUT_DIR: Path | None = None   # where the last run really saved (ask.py reads this)


def _in_use(path: Path) -> bool:
    """True if another program (e.g. QGIS) has this file open so it can't be replaced.
    Renaming a file fails on Windows exactly when it could not be deleted either."""
    if not path.exists():
        return False
    tmp = path.with_name(path.name + ".lockcheck")
    try:
        os.replace(path, tmp)
        os.replace(tmp, path)
        return False
    except OSError:
        if tmp.exists() and not path.exists():   # renamed but couldn't rename back
            os.replace(tmp, path)
        return True


def first_free_folder(out_dir: Path, stem: str) -> Path:
    """out_dir, or out_dir_2, out_dir_3 ... - the first whose result files are not open elsewhere."""
    suffixes = ("_classified.tif", "_landcover.gpkg", "_preview.png", "_areas.csv",
                "_classes.csv", "_classified.qml", "_landcover.qml")
    candidate, n = out_dir, 1
    while any(_in_use(candidate / f"{stem}{s}") for s in suffixes):
        n += 1
        candidate = out_dir.with_name(f"{out_dir.name}_{n}")
    return candidate


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Land-cover classification of an RGB image with AI (LangSAM) or colour rules.")
    p.add_argument("image", help="input image (JPG / PNG / TIF / GeoTIFF)")
    p.add_argument("--prompt", default=None, help='classes, comma separated, e.g. "road, waterbody, forest"')
    p.add_argument("--method", choices=["ai", "classic", "auto"], default="ai",
                   help="ai = LangSAM, the main method (default); classic = quick test with colour rules; "
                        "auto = AI if a GPU exists (asks otherwise)")
    p.add_argument("--out", default=None, help="output folder (default: outputs/<image name>)")
    p.add_argument("--config", default=None, help="settings file (default: config.yaml next to this script)")
    p.add_argument("--pixel-size", type=float, default=None,
                   help="metres per pixel, for approximate m2 areas on images without georeference")
    p.add_argument("--tile-size", type=int, default=None, help="override tile size from config")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help='change one config.yaml setting for this run only, e.g. '
                        '--set "classes.waterbody.min_area_px=400" (can be repeated)')
    args = p.parse_args(argv)

    from landcover.settings import PROJECT_DIR, apply_overrides, build_classes, load_config, model_dir, parse_prompt

    cfg = load_config(args.config)
    if args.set:
        for line in apply_overrides(cfg, args.set):
            log(f" Setting for this run: {line}")
    # Store model downloads in the install folder (see model_dir in landcover/settings.py)
    cache = model_dir(cfg)
    cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(cache / "huggingface"))
    os.environ.setdefault("TORCH_HOME", str(cache / "torch"))

    t0 = time.time()
    image = Path(args.image)
    if not image.exists():
        log(f"ERROR: image not found: {image}")
        return 1

    names = parse_prompt(args.prompt or cfg.get("default_prompt", "road, waterbody, forest"))
    classes = build_classes(names, cfg)
    stem = image.name.split(".")[0]
    out_dir = Path(args.out) if args.out else PROJECT_DIR / "outputs" / stem
    free_dir = first_free_folder(out_dir, stem)
    if free_dir != out_dir:
        log(f" NOTE: the old results in '{out_dir}' are open in another program (probably QGIS),")
        log(f"       so Windows won't let me replace them. Saving to '{free_dir}' instead.")
        log("       (To reuse the old folder, remove those layers from QGIS first.)")
        out_dir = free_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    global LAST_OUT_DIR
    LAST_OUT_DIR = out_dir

    log("=" * 64)
    log(" AI LAND-COVER CLASSIFICATION")
    log("=" * 64)
    log(f" Image  : {image}")
    log(" Classes: " + ", ".join(f"{c.id}={c.name}" for c in classes) + "   (0 = unclassified)")
    method = choose_method(args.method)
    log(f" Method : {method}")
    if method == "classic":
        log(f" {QUICK_TEST_NOTE}")
    log(f" Output : {out_dir}")
    progress(2)

    # 1) read the image
    from landcover.imageio import read_image
    rgb, geo = read_image(str(image), args.pixel_size)
    log(f" Size   : {rgb.shape[1]} x {rgb.shape[0]} pixels")
    log(f" Georef : {geo.note}")
    progress(5)

    # 2) classify each class -> confidence score per pixel
    if method == "ai":
        from landcover.ai_segment import classify_ai
        tile_cfg = dict(cfg["tiling"])
        if args.tile_size:
            tile_cfg["tile_size"] = args.tile_size
        scores = classify_ai(rgb, classes, cfg, tile_cfg, log=log,
                             progress=lambda f: progress(5 + 80 * f))
    else:
        from landcover.classic import classify_classic
        scores = classify_classic(rgb, classes, cfg, log=log)
    progress(85)

    # 3) clean up, merge (higher confidence wins), save outputs
    from landcover import postprocess, report, styles
    log("\nCleaning up (smoothing + removing small pieces) and merging classes...")
    scores = postprocess.clean_scores(scores, classes, geo, int(cfg["cleanup"].get("morph_kernel", 3)), log=log)
    label = postprocess.merge(scores, classes)
    # From here on, the raster, polygons, area table and preview all use this same cleaned map
    label = postprocess.drop_small_pieces(label, classes, geo)

    tif = out_dir / f"{stem}_classified.tif"
    gpkg = out_dir / f"{stem}_landcover.gpkg"
    png = out_dir / f"{stem}_preview.png"
    csv = out_dir / f"{stem}_areas.csv"
    postprocess.write_raster(label, geo, classes, str(tif))
    progress(88)
    if gpkg.exists():
        gpkg.unlink()
    gdf = postprocess.vectorise(label, geo, classes, str(gpkg))
    progress(94)
    styles.write_styles(classes, str(tif.with_suffix(".qml")), str(gpkg.with_suffix(".qml")))

    df = report.area_table(label, classes, geo)
    df.to_csv(csv, index=False)
    import pandas as pd
    pd.DataFrame([(c.id, c.name, c.color) for c in classes], columns=["class_id", "class_name", "color"]) \
        .to_csv(out_dir / f"{stem}_classes.csv", index=False)
    report.save_preview(rgb, label, classes, df, str(png),
                        title=f"{image.name} - method: {method}")
    progress(99)

    log("AREA SUMMARY" + ("" if geo.pixel_area_m2 else "  (areas in pixels - image has no georeference)"))
    report.print_table(df, log=log)
    log(f" Polygons written: {len(gdf):,}")
    log(" Output files:")
    for f in (tif, gpkg, png, csv):
        log(f"   {f}")
    if not geo.georeferenced:
        log("")
        log(" TIP: this image has no location information, so areas are " +
            ("APPROXIMATE (from --pixel-size)." if args.pixel_size else "in PIXELS."))
        log("      For real areas: in QGIS use Layer > Georeferencer to give the image")
        log("      coordinates, save it as a GeoTIFF, and run this tool on that GeoTIFF.")
        log("      Or, if you know the ground size of one pixel, add e.g. --pixel-size 0.5")
    log(f"\n Done in {time.time() - t0:.1f} seconds.")
    log("RESULT_TIF " + str(tif))
    log("RESULT_GPKG " + str(gpkg))
    progress(100)
    return 0


if __name__ == "__main__":
    sys.exit(main())
