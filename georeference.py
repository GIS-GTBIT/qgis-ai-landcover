"""
Give a photo its place on the map - command-line tool

You give a photo (JPG) and some points whose real location you know. You get a GeoTIFF:
the same photo with its location inside, so areas come out in m2 and hectares.

Examples:
    .\\georeference.bat samples\\campus_photo.jpg --points samples\\campus_photo_points.csv
    .\\georeference.bat my_photo.jpg          (asks for the points one by one and saves them)

The points file is a CSV with the columns pixel_x,pixel_y,lat,lon (pixels from the top-left corner).
Result: <photo>_geo.tif beside the photo. The photo itself is never changed.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except Exception:
    pass

import numpy as np  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402

from landcover import georef  # noqa: E402
from landcover.georef import PointError  # noqa: E402

COLUMNS = ["pixel_x", "pixel_y", "lat", "lon"]
WARN_METRES = 10
IMAGE_ENDINGS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")


def say(msg: str = "") -> None:
    print(msg, flush=True)


def yes(question: str) -> bool:
    """Ask a yes/no question. No answer (or no keyboard) counts as no."""
    try:
        return input(f"{question} [y/n]: ").strip().lower() in ("y", "yes")
    except EOFError:
        say("")
        return False


# ------------------------------------------------------------------ the photo

def read_photo(path: Path) -> np.ndarray:
    """The photo as it looks on screen: height x width x 3, 8-bit."""
    Image.MAX_IMAGE_PIXELS = None       # big drone photos are fine, it is the user's own file
    with Image.open(path) as im:
        if im.mode.startswith(("I", "F")):
            raise OSError("this is not a normal 8-bit colour photo")
        if im.getexif().get(274, 1) != 1:       # 274 = the "which way is up" note cameras write
            say(" Note   : the camera stored this photo turned. I use it the way you see it on screen.")
            im = ImageOps.exif_transpose(im)
        return np.asarray(im.convert("RGB"))


def base_name(photo: Path) -> str:
    """campus_photo.jpg -> campus_photo, sample.jpg.jpeg -> sample"""
    name = photo.name
    while name.lower().endswith(IMAGE_ENDINGS):
        name = name[:name.rindex(".")]
    return name


# ------------------------------------------------------------------ the points

def read_points(path: Path) -> np.ndarray:
    """Read the CSV -> one row per point: pixel_x, pixel_y, lat, lon."""
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    semicolons = bool(lines) and ";" in lines[0]        # Excel does this in some countries
    rows = list(csv.reader(lines, delimiter=";" if semicolons else ","))
    header = [h.strip().lower() for h in rows[0]] if rows else []
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise PointError(f"The points file has no column {', '.join(missing)}. "
                         f"Its first line must be: {','.join(COLUMNS)}")
    points = []
    for number, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        try:
            cells = [row[header.index(c)].strip() for c in COLUMNS]
            points.append([float(c.replace(",", ".") if semicolons else c) for c in cells])
        except (ValueError, IndexError):
            raise PointError(f"Line {number} of the points file needs four numbers "
                             f"({','.join(COLUMNS)}), but it is: {','.join(row)}") from None
    return np.array(points, float).reshape(-1, 4)


def write_points(path: Path, points: list[list[float]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(COLUMNS)
        out.writerows([f"{v:.10g}" for v in p] for p in points)


def two_numbers(text: str) -> list[float] | None:
    """'853, 103px' -> [853, 103]. None if it is not exactly two plain numbers."""
    if re.search(r"[nsew]", text, re.I):        # "122.25 W" would lose its minus sign
        return None
    found = re.findall(r"[-+]?\d+(?:\.\d+)?", text)
    return [float(n) for n in found] if len(found) == 2 else None


def ask_points(path: Path, width: int, height: int) -> np.ndarray:
    """Ask for the points one by one. Each point is saved right away, so nothing typed gets lost."""
    say("")
    say(" Type your points one by one. 4 is the minimum, 6 or more is better. Spread them over the photo.")
    say("   Place in the photo: open it in Paint and hold the mouse on a spot, for example a road crossing.")
    say("                       Paint shows the two numbers at the bottom left, like  853, 103px")
    say("   Place on the map  : right-click the same spot in Google Maps and click the numbers to copy them.")
    say(" Press Enter on an empty line when you have finished.")
    points: list[list[float]] = []
    while True:
        say(f"\n Point {len(points) + 1}")
        pixel = _ask_pair("   Pixel x, y : ", "853, 103",
                          lambda x, y: 0 <= x <= width and 0 <= y <= height,
                          f"outside the photo, which is {width} x {height} pixels", may_stop=True)
        if pixel is None:
            if len(points) >= georef.MIN_POINTS:
                return np.array(points, float)
            say(f"   You have {len(points)} point(s), but at least {georef.MIN_POINTS} are needed. "
                "(Ctrl+C stops the program.)")
            continue
        place = _ask_pair("   Lat, lon   : ", "37.873123, -122.257345",
                          lambda lat, lon: abs(lat) <= 90 and abs(lon) <= 180,
                          "impossible. Latitude (-90 to 90) comes first, then longitude (-180 to 180)")
        points.append(pixel + place)
        write_points(path, points)


def _ask_pair(question: str, example: str, allowed, problem: str, may_stop: bool = False) -> list[float] | None:
    """Keep asking until there are two good numbers (None = empty line, if that is allowed)."""
    while True:
        text = input(question).strip()
        if not text and may_stop:
            return None
        pair = two_numbers(text)
        if pair is None:
            say(f"   Please type two plain numbers, like  {example}  (south and west get a minus sign).")
        elif not allowed(*pair):
            say(f"   That is {problem}.")
        else:
            return pair


# ------------------------------------------------------------------ the error table

def print_errors(pixels: np.ndarray, errors: np.ndarray, worst: int) -> None:
    say("")
    say(f"  {'Point':>5}{'Pixel x':>10}{'Pixel y':>10}{'Error (m)':>12}")
    say("  " + "-" * 37)
    for i, ((x, y), error) in enumerate(zip(pixels, errors)):
        shown = "?" if np.isnan(error) else f"{error:,.2f}"
        say(f"  {i + 1:>5}{x:>10g}{y:>10g}{shown:>12}" + ("   <- worst" if i == worst else ""))
    say("")
    say(" Error = the other points say where this point should be. This is how far off it is.")
    if len(errors) == georef.MIN_POINTS:
        say(" Note: with only 4 points I can see THAT something is wrong, but not WHICH point. Use 5 or more, "
            "6 is better.")
    elif np.nanmax(errors) > errors[worst]:
        say(" Note: the worst point is not the one with the biggest number. A wrong point also makes")
        say("       the others look bad, and I corrected for that.")
    for i in np.flatnonzero(np.isnan(errors)):
        say(f" Note: I can't check point {i + 1} (?), because the other points are almost on one line. "
            "Add another point near it.")


def next_command(tif: Path) -> str:
    """The ask.bat command for the new file."""
    tif = tif.resolve()
    samples = PROJECT_DIR / "samples"
    shown = tif.relative_to(PROJECT_DIR) if tif.parent == samples else tif
    return f'.\\ask.bat "how much road, forest and building is in {shown}"'


# ------------------------------------------------------------------ main

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="georeference.bat",
                                description="Give a photo its place on the map, using points you know.")
    p.add_argument("photo", help="your photo (JPG or PNG)")
    p.add_argument("--points", default=None,
                   help="CSV file with the columns pixel_x,pixel_y,lat,lon. If left out, you type the points")
    p.add_argument("--yes", action="store_true",
                   help=f"save even if a point is more than {WARN_METRES} m off "
                        "(replacing an existing file is always asked)")
    args = p.parse_args(argv)
    try:
        return run(Path(args.photo), Path(args.points) if args.points else None, args.yes)
    except (KeyboardInterrupt, EOFError):
        say("\n Stopped. No GeoTIFF was saved.")
        return 1


def run(photo: Path, points_file: Path | None, skip_warning: bool) -> int:
    for path, what in ((photo, "photo"), (points_file, "points file")):
        if path and not path.is_file():
            say(f"ERROR: {what} not found: {path}")
            return 1
    say("=" * 64)
    say(" GIVE A PHOTO ITS PLACE ON THE MAP")
    say("=" * 64)
    say(f" Photo  : {photo}")
    try:
        rgb = read_photo(photo)
    except (OSError, ValueError) as e:
        say(f"ERROR: I can't read this photo: {e}")
        return 1
    height, width = rgb.shape[:2]
    say(f" Size   : {width} x {height} pixels")

    typed = points_file is None
    if typed:
        points_file = photo.with_name(base_name(photo) + "_points.csv")
        if points_file.exists() and not yes(f"\n {points_file} already exists. Type new points and replace it?"):
            say(f" OK, I keep it. To use it, add:  --points \"{points_file}\"")
            return 1

    try:
        points = ask_points(points_file, width, height) if typed else read_points(points_file)
        say(f" Points : {len(points)} from {points_file}" if not typed else f"\n Points saved in {points_file}")
        pixels, latlon = points[:, :2], points[:, 2:]
        epsg, metres, fit = georef.locate(pixels, latlon, width, height)
        say(f" Map    : EPSG:{epsg} (UTM zone {epsg % 100} {'north' if epsg < 32700 else 'south'}, in metres)")
        errors, worst = georef.point_errors(pixels, metres)
        print_errors(pixels, errors, worst)
        georef.output_grid(fit, width, height)          # stops here if the photo would be stretched badly
    except PointError as e:
        say(f"\nERROR: {e}")
        say(f" Nothing was saved. Correct the points in {points_file} (open it with Notepad), then run:")
        say(f"   .\\georeference.bat \"{photo}\" --points \"{points_file}\"")
        return 1

    if np.nanmax(errors) > WARN_METRES:
        say(f"\n WARNING: a point is more than {WARN_METRES} m off, so the photo may end up in the wrong place.")
        say("          Check " + ("all your points." if len(points) == georef.MIN_POINTS
                                  else f"point {worst + 1} first: its pixel position and its lat/lon."))
        if not skip_warning and not yes(" Save anyway?"):
            say(" Not saved.")
            return 1

    out = photo.with_name(base_name(photo) + "_geo.tif")
    if out.exists() and not yes(f"\n {out} already exists. Replace it?"):
        say(" Not saved. The old file is unchanged.")
        return 1
    try:
        size = georef.save_geotiff(rgb, fit, epsg, out)
    except PermissionError:
        say(f"ERROR: Windows won't let me write {out}. If it is open in QGIS, remove that layer first.")
        return 1

    say(f"\n Saved  : {out}")
    say(f" Map    : EPSG:{epsg}")
    say(f" Pixel  : {size:.3f} m")
    say("\n Next step, measure what is on the ground (the AI takes some minutes; add the word fast for a quick test):")
    say(f"   {next_command(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
