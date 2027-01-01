"""
Natural-language interface for the land-cover tool.

    ask.bat "find roads and trees in satellite.png on my desktop"
    ask.bat "how much forest is in the sample image? open it in qgis"
    ask.bat                      (no sentence -> chat mode: type requests one after another)

Options:
    --dry-run        only show what was understood, don't run anything
    --claude auto|yes|no   use Claude to understand the sentence (needs an API key); default auto
    --image PATH     image to use when the sentence doesn't name one (used by the QGIS tool)
    --no-qgis        never open QGIS (used by the QGIS tool, which loads the layers itself)
"""
from __future__ import annotations

import argparse
import csv
import glob
import os
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except Exception:
    pass

from landcover import nl  # noqa: E402
from landcover.settings import build_classes, load_config  # noqa: E402


def say(msg: str = "") -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ describe the plan

def describe(plan: nl.Plan, cfg: dict) -> list[str]:
    lines = [f"Here is what I understood (using {plan.understood_by}):"]
    lines.append(f"  Image    : {plan.image or '(not found)'}"
                 + (f"   <- from \"{plan.image_hint}\"" if plan.image_hint and plan.image else ""))
    classes = plan.classes or nl.parse_prompt_default(cfg)
    lines.append(f"  Classes  : {', '.join(classes)}" + ("" if plan.classes else "   (none named -> default list)"))
    if plan.method == "classic":
        lines.append("  Method   : Quick test mode (colour rules), less accurate for roads")
    else:
        lines.append("  Method   : AI / LangSAM (accurate, takes a few minutes on this laptop)"
                     + ("" if plan.method else "   - say 'fast' for a quick test"))
    if plan.pixel_size:
        lines.append(f"  Pixel    : {plan.pixel_size:g} m per pixel (areas in m2)")
    if plan.exclude_pools:
        lines.append("  Pools    : left out (water patches smaller than 400 pixels removed)")
    if plan.min_area_value:
        lines.append(f"  Clean-up : remove patches smaller than {plan.min_area_value:g} {plan.min_area_unit}")
    if plan.sensitivity:
        lines.append("  AI       : " + ("more sensitive (finds more)" if plan.sensitivity < 0 else "stricter (fewer mistakes)"))
    if plan.tile_size:
        lines.append(f"  Tiles    : {plan.tile_size} px")
    lines.append(f"  Save to  : {output_dir(plan)}")
    if plan.open_qgis:
        lines.append("  Then     : open the result in QGIS")
    return lines


def output_dir(plan: nl.Plan) -> Path:
    name = plan.output_name or (Path(plan.image).name.split(".")[0] if plan.image else "result")
    return PROJECT_DIR / "outputs" / name


# ------------------------------------------------------------------ plan -> classify.py arguments

def build_args(plan: nl.Plan, cfg: dict) -> list[str]:
    classes = plan.classes or nl.parse_prompt_default(cfg)
    args = [plan.image, "--prompt", ", ".join(classes), "--method", plan.method or "ai",
            "--out", str(output_dir(plan))]
    if plan.pixel_size:
        args += ["--pixel-size", str(plan.pixel_size)]
    if plan.tile_size:
        args += ["--tile-size", str(plan.tile_size)]
    sets = []
    if plan.exclude_pools:
        sets += ["classes.waterbody.min_area_px=400",
                 "classes.waterbody.ai_prompt=[water]"]      # no separate pool search
    if plan.min_area_value:
        key = "min_area_m2" if plan.min_area_unit == "m2" else "min_area_px"
        for c in classes:
            sets.append(f"classes.{c}.{key}={plan.min_area_value:g}")
    if plan.sensitivity:
        for c in build_classes(classes, cfg):
            sets.append(f"classes.{c.name}.box_threshold={min(max(c.box_threshold + plan.sensitivity, 0.05), 0.9):.3f}")
            sets.append(f"classes.{c.name}.text_threshold={min(max(c.text_threshold + plan.sensitivity, 0.05), 0.9):.3f}")
    for s in sets:
        args += ["--set", s]
    return args


# ------------------------------------------------------------------ answer in plain words

def answer(plan: nl.Plan, out: Path) -> list[str]:
    csvs = list(out.glob("*_areas.csv"))
    if not csvs:
        return []
    rows = list(csv.DictReader(open(csvs[0], encoding="utf-8")))
    has_m2 = "area_m2" in rows[0]

    def amount(r):
        txt = f"{float(r['percent']):.1f}% of the image"
        if has_m2:
            txt += f" ({float(r['area_m2']):,.0f} m2 = {float(r['area_ha']):,.2f} ha)"
        else:
            txt += f" ({int(r['pixels']):,} pixels)"
        return txt

    lines = ["Answer:"]
    by_name = {r["class_name"]: r for r in rows}
    for c in plan.ask_classes:
        if c in by_name:
            lines.append(f"  {c.capitalize()} covers {amount(by_name[c])}.")
    found = sorted((r for r in rows if r["class_name"] != "unclassified"),
                   key=lambda r: float(r["percent"]), reverse=True)
    for r in found:
        if r["class_name"] not in plan.ask_classes:
            lines.append(f"  {r['class_name'].capitalize()}: {amount(r)}.")
    if found:
        big = found[0]
        if float(big["percent"]) > 0:
            lines.append(f"  The biggest class is {big['class_name']}.")
        zero = [r["class_name"] for r in found if float(r["percent"]) == 0]
        if zero:
            lines.append(f"  Nothing was found for: {', '.join(zero)} "
                         "(try 'more sensitive', other words, or the other method).")
    if not has_m2:
        lines.append("  (Areas are in pixels. Say e.g. '0.5 m per pixel' to get square metres.)")
    return lines


# ------------------------------------------------------------------ QGIS

def qgis_bin() -> Path | None:
    cfg = load_config()
    if cfg.get("qgis_bin") and Path(cfg["qgis_bin"]).is_dir():
        return Path(cfg["qgis_bin"])
    found = sorted(glob.glob(r"C:\Program Files\QGIS*\bin"))
    return Path(found[-1]) if found else None


def _clean_env() -> dict:
    drop = ("PYTHON", "VIRTUAL_ENV", "GDAL", "PROJ", "QGIS", "QT_")
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(drop)}


def open_in_qgis(image: str, out: Path) -> None:
    bindir = qgis_bin()
    if not bindir:
        say("Could not find QGIS in C:\\Program Files. Open the files from the output folder yourself.")
        return
    tif = next(out.glob("*_classified.tif"), None)
    gpkg = next(out.glob("*_landcover.gpkg"), None)
    qgz = out / (out.name + "_project.qgz")
    py = next((bindir / n for n in ("python-qgis-ltr.bat", "python-qgis.bat") if (bindir / n).exists()), None)
    app = next((bindir / n for n in ("qgis-ltr.bat", "qgis.bat") if (bindir / n).exists()), None)
    if not (py and app and tif and gpkg):
        say("Could not prepare the QGIS project (QGIS or result files missing).")
        return
    say("Preparing a QGIS project with the photo, the classified map and the polygons...")
    r = subprocess.run([str(py), str(PROJECT_DIR / "qgis" / "make_project.py"), str(qgz), image, str(tif), str(gpkg)],
                       env=_clean_env(), capture_output=True, text=True, errors="replace")
    if r.returncode != 0 or not qgz.exists():
        say("QGIS project could not be made:\n" + (r.stdout + r.stderr)[-800:])
        return
    say(f"Opening QGIS: {qgz}")
    subprocess.Popen([str(app), str(qgz)], env=_clean_env(), creationflags=0x00000008 | 0x00000200)


# ------------------------------------------------------------------ one request

def handle(text: str, state: dict, opts) -> int:
    cfg = load_config()
    plan = nl.understand(text, state.get("image") or opts.image, opts.claude, log=say,
                         previous_classes=state.get("classes"))
    if opts.image and plan.image == opts.image and plan.image_hint == "the same image as before":
        plan.image_hint = "the layer you chose in QGIS"

    if plan.action == "quit":
        state["quit"] = True
        return 0
    if plan.action == "help":
        say(plan.reply or nl.HELP_TEXT)
        return 0
    if plan.action == "list":
        say("Images I can see:")
        for p in nl.list_images():
            say(f"  {p}")
        return 0
    if plan.reply and not plan.image:
        say(plan.reply)
    if not plan.image:
        say("I could not tell which image you mean." + (f" (I looked for \"{plan.image_hint}\")" if plan.image_hint else ""))
        imgs = nl.list_images()[:10]
        if imgs:
            say("Images I can see - mention one by name, e.g. 'classify " + imgs[0].name + "':")
            for p in imgs:
                say(f"  {p}")
        return 1

    for line in describe(plan, cfg):
        say(line)
    say()
    if opts.dry_run:
        return 0

    import classify
    code = classify.main(build_args(plan, cfg))
    if code != 0:
        say("The classification did not finish - see the messages above.")
        return code
    state["image"] = plan.image
    state["classes"] = plan.classes or nl.parse_prompt_default(cfg)
    out = classify.LAST_OUT_DIR or output_dir(plan)   # may be "..._2" if old results were open
    say()
    for line in answer(plan, out):
        say(line)
    if plan.open_qgis and not opts.no_qgis:
        open_in_qgis(plan.image, out)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Plain-English interface for the land-cover tool")
    p.add_argument("request", nargs="*", help="what to do, in plain English")
    p.add_argument("--dry-run", action="store_true", help="only show what was understood")
    p.add_argument("--claude", choices=["auto", "yes", "no"], default="auto")
    p.add_argument("--image", default=None, help="image to use if the sentence names none")
    p.add_argument("--no-qgis", action="store_true", help="never open QGIS")
    opts = p.parse_args(argv)

    ok, why = nl.claude_available()
    mode = "Claude" if (ok and opts.claude != "no") else "built-in rules"
    state: dict = {}
    if opts.request:
        return handle(" ".join(opts.request), state, opts)

    say("AI Land Cover - tell me what to do in plain English (type 'help' for examples, 'quit' to stop).")
    say(f"(Understanding requests with: {mode})")
    while not state.get("quit"):
        try:
            text = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text:
            try:
                handle(text, state, opts)
            except Exception as e:     # keep the chat alive after a problem
                say(f"Something went wrong: {e}")
    say("Bye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
