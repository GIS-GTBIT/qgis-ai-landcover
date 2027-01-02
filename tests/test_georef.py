"""Checks the tool that gives a photo its place on the map (works in a temporary folder, no AI needed).

Run:  .\\self_check.bat   (it runs this file with the AI Python)
"""
import builtins
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from PIL import Image
from rasterio.warp import transform

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
import georeference  # noqa: E402
from landcover import georef  # noqa: E402
from landcover.nl import parse_rules  # noqa: E402

CAMPUS = PROJECT / "samples" / "campus_photo.jpg"
CAMPUS_POINTS = PROJECT / "samples" / "campus_photo_points.csv"
W, H = 400, 300                                                  # size of the made-up photos
SPOTS = np.array([(20, 15), (380, 30), (30, 280), (370, 270), (210, 140), (120, 200)], float)


# ------------------------------------------------------------------ helpers

def place(lat, lon, tilt=0, size=0.5):
    """(EPSG code, photo -> map) for a made-up photo whose top-left corner is at lat/lon."""
    epsg = georef.utm_epsg(lat, lon)
    (x, y), = georef.to_metres(np.array([[lat, lon]], float), epsg)
    return epsg, Affine.translation(x, y) * Affine.rotation(tilt) * Affine.scale(size, -size)


def rows(epsg, t, spots=SPOTS):
    """Points for the CSV: pixel_x, pixel_y, lat, lon."""
    x, y = t * tuple(spots.T)
    lon, lat = transform(f"EPSG:{epsg}", "EPSG:4326", x, y)
    return np.column_stack([spots, lat, lon])


def blocks():
    """A colourful made-up photo of 10 x 10 pixel squares."""
    small = np.random.default_rng(1).integers(0, 256, (H // 10, W // 10, 3)).astype(np.uint8)
    return small.repeat(10, axis=0).repeat(10, axis=1)


def command(*args, answers=()):
    """Run georeference.py with typed answers -> (exit code, printed text)."""
    waiting, text = iter(answers), io.StringIO()

    def typed(question=""):
        print(question, end="")
        try:
            return next(waiting)
        except StopIteration:
            raise EOFError from None                             # nobody at the keyboard

    real, builtins.input = builtins.input, typed
    try:
        with contextlib.redirect_stdout(text):
            code = georeference.main([str(a) for a in args])
    finally:
        builtins.input = real
    return code, text.getvalue()


@contextlib.contextmanager
def photo_and_points(points, pixels=None):
    """A temporary folder with photo.jpg and points.csv."""
    with tempfile.TemporaryDirectory() as folder:
        photo, csv = Path(folder) / "photo.jpg", Path(folder) / "points.csv"
        Image.fromarray(blocks() if pixels is None else pixels).save(photo, quality=95)
        georeference.write_points(csv, points)
        yield photo, csv


def campus():
    p = georeference.read_points(CAMPUS_POINTS)
    return p[:, :2], p[:, 2:]


# ------------------------------------------------------------------ the tests

def test_rebuild_known_geotiff():
    epsg, t = place(28.6139, 77.2090)
    truth = blocks()
    with photo_and_points([]) as (photo, csv):
        known = photo.with_name("known.tif")
        with rasterio.open(known, "w", driver="GTiff", width=W, height=H, count=3, dtype="uint8",
                           crs=f"EPSG:{epsg}", transform=t) as dst:
            dst.write(truth.transpose(2, 0, 1))
        with rasterio.open(known) as src:
            Image.fromarray(src.read().transpose(1, 2, 0)).save(photo, quality=95)
            georeference.write_points(csv, rows(src.crs.to_epsg(), src.transform))
        code, _ = command(photo, "--points", csv)
        with rasterio.open(known) as a, rasterio.open(photo.with_name("photo_geo.tif")) as b:
            corners = max(np.hypot(*np.subtract(a.transform * c, b.transform * c)) for c in ((0, 0), (W, 0), (0, H), (W, H)))
            same_size = a.shape == b.shape and a.crs == b.crs
            # the picture itself must also be in the right place, not only the numbers in the file
            picture = same_size and abs(a.read().astype(int) - b.read()).mean() < 8
    print(f"     biggest corner difference: {corners:.3f} m")
    return code == 0 and same_size and picture and corners < 1


def test_tilted_photo():
    epsg, t = place(-33.8568, 151.2153, tilt=20)
    pixels = np.full((H, W, 3), 60, np.uint8)
    pixels[100:110, 300:310] = 255                               # a white square to find back
    with photo_and_points(rows(epsg, t), pixels) as (photo, csv):
        code, _ = command(photo, "--points", csv)
        with rasterio.open(photo.with_name("photo_geo.tif")) as d:
            r, c = np.nonzero(d.read(1) > 200)
            off = np.hypot(*np.subtract(d.transform * (c.mean() + 0.5, r.mean() + 0.5), t * (305, 105)))
            g, m = d.transform, d.dataset_mask()
            north_up = g.b == g.d == 0 and g.a > 0 > g.e
            fmt = d.count == 3 and set(d.dtypes) == {"uint8"} and d.compression.name == "deflate"
            inside = rasterio.enums.MaskFlags.per_dataset in d.mask_flag_enums[0] and len(d.files) == 1
            blank = (m[0, 0], m[-1, -1]) == (0, 0) and abs((m > 0).sum() / (W * H) - 1) < 0.01
    print(f"     white square is {off:.3f} m from its real place")
    return code == 0 and off < 1 and north_up and fmt and inside and blank


def test_leave_one_out_is_right():
    pixels, latlon = campus()
    metres = georef.to_metres(latlon, 32610) + np.random.default_rng(3).normal(0, 2, (6, 2))
    errors, _ = georef.point_errors(pixels, metres)
    for i in range(6):                                           # the slow way: really leave each point out
        rest = np.arange(6) != i
        fit = georef.fit_affine(pixels[rest], metres[rest])
        if abs(np.hypot(*(metres[i] - fit * tuple(pixels[i]))) - errors[i]) > 1e-5:
            return False
    return True


def test_moved_point_is_worst():
    pixels, latlon = campus()
    metres = georef.to_metres(latlon, 32610)
    tries = wrong = 0
    for i in range(6):
        for angle in np.radians(range(0, 360, 15)):
            moved = metres.copy()
            moved[i] += 100 * np.array([np.cos(angle), np.sin(angle)])
            errors, worst = georef.point_errors(pixels, moved)
            tries += 1
            wrong += worst != i or errors[i] < 99
    print(f"     moved a point {tries} times, wrong point marked {wrong} times")
    return wrong == 0


def test_big_error_asks_before_saving():
    epsg, t = place(28.6139, 77.2090)
    points = rows(epsg, t)
    points[2, 2] += 100 / 111000                                 # point 3 moves 100 m north
    with photo_and_points(points) as (photo, csv):
        tif = photo.with_name("photo_geo.tif")
        code, text = command(photo, "--points", csv, answers=["n"])
        marked = [line for line in text.splitlines() if "<- worst" in line]
        refused = code == 1 and not tif.exists() and "WARNING" in text
        refused = refused and len(marked) == 1 and marked[0].split()[0] == "3"
        nobody = command(photo, "--points", csv)[0] == 1 and not tif.exists()
        said_yes = command(photo, "--points", csv, answers=["y"])[0] == 0 and tif.exists()
        tif.unlink()
        skipped = command(photo, "--points", csv, "--yes")[0] == 0 and tif.exists()
    return refused and nobody and said_yes and skipped


def test_every_mistake_is_caught():
    usa, india = rows(*place(37.87, -122.26)), rows(*place(28.6139, 77.2090))

    def change(points, row, column, value):
        p = points.copy()
        p[row, column] = value
        return p

    same_spot, same_place, line = usa.copy(), usa.copy(), usa.copy()
    same_spot[4, :2] = same_spot[1, :2]
    same_place[4, 2:] = same_place[1, 2:]
    line = rows(*place(37.87, -122.26), SPOTS * [1, 0] + [0, 150] + [[0, k] for k in (1, -2, 0, 2, -1, 1)])
    flipped = usa.copy()
    flipped[:, 0] = W - flipped[:, 0]
    cases = [
        ("fewer than 4 points", usa[:3], "at least 4"),
        ("outside the photo", change(usa, 1, 0, W + 50), "outside the photo"),
        ("negative pixel", change(usa, 1, 1, -5), "outside the photo"),
        ("same spot twice", same_spot, "duplicates"),
        ("same lat/lon twice", same_place, "duplicates"),
        ("almost on one line", line, "almost on one line"),
        ("impossible latitude", change(india, 0, 2, 95.0), "impossible lat/lon"),
        ("impossible longitude", change(usa, 0, 3, -222.26), "impossible lat/lon"),
        ("swapped, USA", usa[:, [0, 1, 3, 2]], "swapped"),
        ("swapped, India (both numbers possible)", india[:, [0, 1, 3, 2]], "lat and lon look swapped"),
        ("only one row swapped, USA", np.vstack([usa[:5], usa[5:, [0, 1, 3, 2]]]), "Point 6: lat and lon look swapped"),
        ("only one row swapped, India", np.vstack([india[:5], india[5:, [0, 1, 3, 2]]]), "swapped lat and lon"),
        ("mirrored photo", flipped, "mirrored"),
        ("pixel_x and pixel_y swapped", usa[:, [1, 0, 2, 3]] * [0.7, 0.7, 1, 1], "mirrored"),
        ("minus sign missing", usa * [1, 1, 1, -1], "mirrored"),
    ]
    good = True
    for name, points, words in cases:
        with photo_and_points(points) as (photo, csv):
            code, text = command(photo, "--points", csv, "--yes")
            caught = code == 1 and words.lower() in text.lower() and not photo.with_name("photo_geo.tif").exists()
        message = next((line for line in text.splitlines() if line.startswith("ERROR")), "no error!")
        print(f"     {'ok  ' if caught else 'BAD '}{name}: {message}")
        good &= caught
    return good


def test_bad_points_file():
    with photo_and_points([]) as (photo, csv):
        csv.write_text("x,y,lat,lon\n1,2,3,4\n")
        header = command(photo, "--points", csv)
        csv.write_text("pixel_x,pixel_y,lat,lon\n1,2,abc,4\n")
        letters = command(photo, "--points", csv)
        missing = command(photo, "--points", "nothere.csv")
        good = rows(*place(28.6139, 77.2090))                    # Excel in some countries: 1;2;28,6;77,2
        csv.write_text("\ufeffpixel_x;pixel_y;lat;lon\n" + "\n".join(
            ";".join(f"{v:.8f}".replace(".", ",") for v in p) for p in good) + "\n\n", encoding="utf-8")
        excel = command(photo, "--points", csv)
    return (header[0] == 1 and "no column pixel_x, pixel_y" in header[1] and letters[0] == 1 and
            "Line 2" in letters[1] and missing[0] == 1 and "not found" in missing[1] and excel[0] == 0)


def test_utm_zone():
    found = {name: georef.utm_epsg(lat, lon) for name, lat, lon in (
        ("Delhi", 28.6139, 77.2090), ("Sydney", -33.8568, 151.2153), ("Berkeley", 37.87, -122.26))}
    print(f"     {found}")
    fiji = georef.locate(SPOTS, rows(*place(-16.8, 179.99923))[:, 2:], W, H)[0]     # longitude 180 runs through the middle
    return found == {"Delhi": 32643, "Sydney": 32756, "Berkeley": 32610} and fiji in (32760, 32701)


def test_four_points():
    with photo_and_points(rows(*place(28.6139, 77.2090))[:4]) as (photo, csv):
        code, text = command(photo, "--points", csv)
    return code == 0 and "not WHICH point" in text


def test_original_is_safe():
    with photo_and_points(rows(*place(28.6139, 77.2090))) as (photo, csv):
        tif, before = photo.with_name("photo_geo.tif"), (photo.read_bytes(), csv.read_bytes())
        tif.write_text("old file")
        no = command(photo, "--points", csv, "--yes", answers=["n"])[0] == 1 and tif.read_text() == "old file"
        yes = command(photo, "--points", csv, answers=["y"])[0] == 0 and tif.stat().st_size > 1000
        files = sorted(f.name for f in photo.parent.iterdir())
        return no and yes and before == (photo.read_bytes(), csv.read_bytes()) and \
            files == ["photo.jpg", "photo_geo.tif", "points.csv"]


def test_typed_points():
    points = rows(*place(28.6139, 77.2090))
    typed = ["", "853 by", "999, 5", "20, 15px", "28.6 N, 77.2 E"]       # four mistakes are asked again
    typed += [f"{points[0, 2]:.7f}, {points[0, 3]:.7f}"]
    for x, y, lat, lon in points[1:]:
        typed += [f"{x:g}, {y:g}", f"{lat:.7f}, {lon:.7f}"]
    with photo_and_points([]) as (photo, _):
        code, text = command(photo, answers=typed + [""])
        saved = georeference.read_points(photo.with_name("photo_points.csv"))
        again = command(photo, answers=["n"])                    # a points file is never replaced unasked
    return code == 0 and abs(saved - points).max() < 1e-6 and again[0] == 1 and "I keep it" in again[1]


def test_photo_stored_sideways():
    epsg, t = place(28.6139, 77.2090)
    with photo_and_points(rows(epsg, t)) as (photo, csv):
        exif = Image.Exif()
        exif[274] = 6                                            # "turn me a quarter to see me upright"
        Image.fromarray(np.rot90(blocks())).save(photo, quality=95, exif=exif)
        code, _ = command(photo, "--points", csv)
        with rasterio.open(photo.with_name("photo_geo.tif")) as d:
            return code == 0 and d.shape == (H, W) and abs(d.read().transpose(1, 2, 0).astype(int) - blocks()).mean() < 8


def test_campus_and_classify():
    with tempfile.TemporaryDirectory() as folder:
        photo = Path(shutil.copy(CAMPUS, folder))
        code, text = command(photo, "--points", CAMPUS_POINTS)
        tif = photo.with_name("campus_photo_geo.tif")
        pixels, latlon = campus()
        errors, _ = georef.point_errors(pixels, georef.to_metres(latlon, 32610))
        with rasterio.open(tif) as d:
            epsg = d.crs.to_epsg()
        print(f"     EPSG:{epsg}, biggest error {errors.max():.3f} m")
        # the ask.bat command it prints must find the new file
        plan = parse_rules(text.strip().splitlines()[-1].split('"')[1])
        understood = plan.image and Path(plan.image).name == tif.name and plan.classes == ["road", "forest", "building"]
        run = subprocess.run([sys.executable, "-W", "ignore", str(PROJECT / "classify.py"), str(tif), "--method",
                              "classic", "--out", str(Path(folder) / "out")], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        table = run.stdout.partition("AREA SUMMARY")[2].partition("Polygons written")[0]
        print("\n".join("   " + line for line in table.splitlines() if line.strip()))
    return code == 0 and epsg == 32610 and errors.max() < 1 and understood and run.returncode == 0 and "Hectares" in table


TESTS = [
    ("a known GeoTIFF is rebuilt within 1 m", test_rebuild_known_geotiff),
    ("a tilted photo is turned north-up, with blank edges", test_tilted_photo),
    ("leave-one-out errors are right", test_leave_one_out_is_right),
    ("a point moved by 100 m is marked as the worst", test_moved_point_is_worst),
    ("an error over 10 m asks before saving", test_big_error_asks_before_saving),
    ("every mistake in the points is caught", test_every_mistake_is_caught),
    ("a bad points file gives a clear message", test_bad_points_file),
    ("the right UTM zone is chosen", test_utm_zone),
    ("4 points work, with a note", test_four_points),
    ("the original photo and older results are safe", test_original_is_safe),
    ("typing the points works", test_typed_points),
    ("a photo stored sideways is turned upright", test_photo_stored_sideways),
    ("campus example: right place, and classify.py gives hectares", test_campus_and_classify),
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
