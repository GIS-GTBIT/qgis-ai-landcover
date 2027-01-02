"""Checks the One Tool window: its logic and its private server (temporary folders, no internet).
Land cover is tested with the real quick test, and with a pretend classify.py for the AI.

Run:  <AI Python> tests\\test_one_tool.py
"""
import contextlib
import http.client
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from PIL import Image
from rasterio.warp import transform

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
import georeference  # noqa: E402
import one_tool  # noqa: E402
from landcover import georef, onetool  # noqa: E402

CAMPUS = PROJECT / "samples" / "campus_photo.jpg"
CAMPUS_POINTS = georeference.read_points(PROJECT / "samples" / "campus_photo_points.csv").tolist()
W, H = 400, 300
SPOTS = np.array([(20, 15), (380, 30), (30, 280), (370, 270), (210, 140), (120, 200)], float)


# ------------------------------------------------------------------ helpers

@contextlib.contextmanager
def workspace(samples=False):
    """An empty workspace in a temporary folder."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        yield onetool.Workspace(folder / "one_tool", PROJECT / "samples" if samples else folder / "nothing"), folder


def upload(work, file, name=None):
    """What the window does when a photo is chosen: Python gets a copy, never the original."""
    copy = work.base / "upload-test.tmp"
    shutil.copyfile(file, copy)
    try:
        return work.open_upload(copy, name or file.name)
    finally:
        copy.unlink(missing_ok=True)


def made_up(folder, name="photo.jpg", seed=1, size=(W, H), **options):
    """A colourful made-up photo file."""
    small = np.random.default_rng(seed).integers(0, 256, (size[1] // 10, size[0] // 10, 3)).astype(np.uint8)
    path = folder / name
    Image.fromarray(small.repeat(10, axis=0).repeat(10, axis=1)).save(path, **options)
    return path


def place(lat, lon, tilt=0, size=0.5):
    epsg = georef.utm_epsg(lat, lon)
    (x, y), = georef.to_metres(np.array([[lat, lon]], float), epsg)
    return epsg, Affine.translation(x, y) * Affine.rotation(tilt) * Affine.scale(size, -size)


def rows(epsg, t, spots=SPOTS):
    lon, lat = transform(f"EPSG:{epsg}", "EPSG:4326", *(t * tuple(spots.T)))
    return np.column_stack([spots, lat, lon]).tolist()


def problem(work, *args, **options):
    """The code of the Problem that this raises, or None."""
    try:
        work(*args, **options)
    except onetool.Problem as p:
        return p.code
    return None


def off_on_web_map(png, bounds, lat, lon):
    """Metres between the white square in the map-check picture and its real place."""
    picture = np.asarray(Image.open(io.BytesIO(png)))
    r, c = np.nonzero((picture[..., :3] > 200).all(axis=2) & (picture[..., 3] == 255))
    def grid(la, lo):
        return np.array([np.radians(lo), np.arcsinh(np.tan(np.radians(la)))]) * onetool.EARTH
    low, high = grid(*bounds[0]), grid(*bounds[1])
    share = np.array([(c.mean() + 0.5) / picture.shape[1], 1 - (r.mean() + 0.5) / picture.shape[0]])
    return float(np.hypot(*(low + share * (high - low) - grid(lat, lon))) * np.cos(np.radians(lat)))


@contextlib.contextmanager
def server(samples=False):
    """A real server -> ask(method, path, body) gives (status, answer)."""
    with workspace(samples) as (work, folder):
        srv = one_tool.Server(work)
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def ask(method, path, body=None, key=None, host=None, origin=None, raw=False):
            link = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=60)
            head = {"Host": host or srv.address, "X-Key": srv.key if key is None else key}
            if origin:
                head["Origin"] = origin
            link.request(method, path, body if raw or body is None else json.dumps(body), head)
            answer = link.getresponse()
            data = answer.read()
            link.close()
            return answer.status, json.loads(data) if "json" in answer.getheader("Content-Type", "") else data
        try:
            yield ask, srv, folder
        finally:
            srv.shutdown()
            srv.server_close()


def ready(work, tilt=0, photo=CAMPUS):
    """A photo with a confirmed location. tilt turns the campus photo on the ground."""
    photo = upload(work, photo)
    if photo.file.name.startswith("campus"):
        pixels, place_ = np.array(CAMPUS_POINTS)[:, :2], np.array(CAMPUS_POINTS)[:, 2:]
        epsg, _, fit = georef.locate(pixels, place_, 1024, 1024)
        x, y = fit * (512, 512)
        photo.set_points(rows(epsg, Affine.translation(x, y) * Affine.rotation(tilt) * Affine.translation(-x, -y) * fit, pixels))
    else:
        photo.set_points(rows(*place(28.6139, 77.2090)))
    photo.confirm()
    return photo


def finish(run, seconds=90):
    """Wait for a land-cover run -> (the photo as it is on the disk now, its status)."""
    run._thread.join(seconds)
    info = json.loads((run.photo.folder / "location.json").read_text(encoding="utf-8"))
    return onetool.Photo(run.photo.folder, info), run.status()


@contextlib.contextmanager
def pretend_ai(folder, script):
    """Use a small script in place of classify.py, for things that are slow or rare with the real AI."""
    file = folder / "pretend.py"
    file.write_text("import os, sys, time\nsys.stdout.reconfigure(line_buffering=True)\n" + script, encoding="utf-8")
    real, onetool.CLASSIFY = onetool.CLASSIFY, file
    try:
        yield
    finally:
        onetool.CLASSIFY = real


def processes_with(text):
    """Process ids whose command line contains this text (other than the question itself)."""
    ask = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*%s*' }"
           " | ForEach-Object { $_.ProcessId }" % text)
    return subprocess.run(["powershell", "-NoProfile", "-Command", ask], capture_output=True, text=True).stdout.split()


# ------------------------------------------------------------------ the tests

def test_campus():
    before = onetool.file_hash(CAMPUS)
    with workspace(samples=True) as (work, _):
        photo = upload(work, CAMPUS)                            # its points come from the samples folder
        found = photo.check()
        photo.map_check()
        photo.confirm()
        tif = photo.save_geotiff()
        info = json.loads((photo.folder / "location.json").read_text(encoding="utf-8"))
        with rasterio.open(tif) as d:
            epsg, off = d.crs.to_epsg(), np.hypot(*np.subtract(d.transform * (0, 0), Affine(*info["transform"]) * (0, 0)))
        files = sorted(f.name for f in photo.folder.iterdir())
        same_copy = onetool.file_hash(photo.file) == before
    print(f"     EPSG:{epsg}, biggest error {found['largest']:.2f} m, files: {', '.join(files)}")
    return (epsg == found["epsg"] == info["epsg"] == 32610 and round(found["largest"], 2) == 0.04 and off < 1
            and info["confirmed"] and info["photo_hash"] == before and same_copy and onetool.file_hash(CAMPUS) == before
            and files == ["campus_photo.jpg", "campus_photo_geo.tif", "campus_photo_points.csv", "location.json", "thumb.jpg"])


def test_wrong_point_is_marked():
    with workspace() as (work, _):
        photo = upload(work, CAMPUS)
        points = [list(p) for p in CAMPUS_POINTS]
        points[4][2] += 0.001
        photo.set_points(points)
        found = photo.check()
        print(f"     point {found['worst'] + 1} is marked, errors: {[round(e) for e in found['errors']]} m")
        refused = problem(photo.map_check) == problem(photo.confirm) == "over10"
        photo.map_check(anyway=True)
        photo.confirm(anyway=True)
        return found["worst"] == 4 and found["over"] and refused and photo.info["confirmed"]


def test_too_few_points():
    with workspace() as (work, _):
        photo = upload(work, CAMPUS)
        photo.set_points(CAMPUS_POINTS[:3])
        refused = {problem(photo.map_check), problem(photo.confirm), problem(photo.map_check, anyway=True)} == {"need4"}
        points = [list(p) for p in CAMPUS_POINTS[:4]]
        points[1][2] += 0.001
        photo.set_points(points)
        four = photo.check()                                    # something is wrong, but nobody can know which point
        return refused and problem(photo.save_geotiff) == "notConfirmed" and four["over"] and four["worst"] is None


def test_impossible_points():
    with workspace() as (work, _):
        photo = upload(work, CAMPUS)
        photo.set_points([[x, y, lon, lat] for x, y, lat, lon in CAMPUS_POINTS])
        swapped = photo.check()["problem"]
        photo.set_points(CAMPUS_POINTS[:4] + [CAMPUS_POINTS[0]])
        twice = photo.check()["problem"]
        print(f"     {swapped}\n     {twice}")
        return ("swapped" in swapped and "duplicates" in twice and problem(photo.map_check, anyway=True) == "points"
                and problem(photo.set_points, [[1, 2, "x", 4]]) == problem(photo.set_points, [[1, 2, float("nan"), 4]])
                == problem(photo.set_points, [[1, 2, 3]]) == "badPoints")


def test_same_photo_again():
    with workspace() as (work, folder):
        first = upload(work, CAMPUS)
        first.set_points(CAMPUS_POINTS)
        first.map_check()
        first.confirm()
        work = onetool.Workspace(work.base, work.samples)       # like closing and opening the tool
        again = upload(work, CAMPUS, "other name.jpg")          # the same content counts, not the name
        back = again.folder == first.folder and again.points().tolist() == first.points().tolist() and len(again.points()) == 6
        kept = again.info["confirmed"]
        again.set_points(CAMPUS_POINTS)                         # nothing changed -> still confirmed
        kept = kept and again.info["confirmed"]
        again.set_points(CAMPUS_POINTS[:5])                     # changed -> check it on the map again
        reset = not again.info["confirmed"] and problem(again.save_geotiff) == "notConfirmed"
        other = upload(work, made_up(folder, "campus_photo.jpg"))
        return back and kept and reset and other.folder.name == "campus_photo_2" and len(other.points()) == 0


def test_geotiff_skips_points():
    epsg, t = place(28.6139, 77.2090, tilt=20)
    with workspace() as (work, folder):
        pixels = np.asarray(Image.open(made_up(folder)).convert("RGB")).transpose(2, 0, 1)
        known, plain = folder / "known.tif", made_up(folder, "plain.tif")
        with rasterio.open(known, "w", driver="GTiff", width=W, height=H, count=3, dtype="uint8", crs=f"EPSG:{epsg}", transform=t) as d:
            d.write(pixels)
        with rasterio.open(folder / "deep.tif", "w", driver="GTiff", width=W, height=H, count=3, dtype="uint16") as d:
            d.write(pixels.astype(np.uint16) * 40)              # 16-bit, as many satellite photos are
        a, b, c = upload(work, known), upload(work, plain), upload(work, folder / "deep.tif")
        _, bounds = a.map_check()
        a.confirm()
        exact = a.save_geotiff().read_bytes() == known.read_bytes()
        lon, lat = transform(f"EPSG:{epsg}", "EPSG:4326", *([v] for v in t * (W / 2, H / 2)))
        inside = bounds[0][0] < lat[0] < bounds[1][0] and bounds[0][1] < lon[0] < bounds[1][1]
        return (a.located and a.info["epsg"] == epsg and exact and inside and a.summary()["points"] == []
                and not b.located and problem(b.map_check) == "need4" and not c.located and c.view()[:3] == b"\xff\xd8\xff")


def test_map_check_picture():
    good = True
    for name, lat, lon, tilt in (("Delhi", 28.6139, 77.2090, 0), ("Sydney, tilted", -33.8568, 151.2153, 35),
                                 ("Norway", 69.65, 18.95, -10), ("Fiji, across longitude 180", -16.8, 179.99923, 5)):
        epsg, t = place(lat, lon, tilt)
        pixels = np.full((H, W, 3), 60, np.uint8)
        pixels[100:110, 300:310] = 255                          # a white square to find back
        with workspace() as (work, folder):
            Image.fromarray(pixels).save(folder / "photo.png")
            photo = upload(work, folder / "photo.png")
            photo.set_points(rows(epsg, t))
            png, bounds = photo.map_check()
        (_, _, la, lo), = rows(epsg, t, np.array([[305.0, 105.0]]))
        lo += 360 * round(((bounds[0][1] + bounds[1][1]) / 2 - lo) / 360)
        off = off_on_web_map(png, bounds, la, lo)
        corner = np.asarray(Image.open(io.BytesIO(png)))[0, 0, 3]
        ok = off < 2 and bounds[1][1] - bounds[0][1] < 1 and (corner == 0 or tilt == 0)
        print(f"     {'ok  ' if ok else 'BAD '}{name}: {off:.2f} m from its real place")
        good &= ok
    return good


def test_big_photo_keeps_full_size_points():
    epsg, t = place(28.6139, 77.2090, size=0.1)
    with workspace() as (work, folder):
        photo = upload(work, made_up(folder, size=(6000, 4500)))
        photo.set_points(rows(epsg, t, SPOTS * 15))
        shown = Image.open(io.BytesIO(photo.view())).size
        found = photo.check()
        photo.map_check()
        photo.confirm()
        with rasterio.open(photo.save_geotiff()) as d:
            full = d.width, d.height
    print(f"     6000 x 4500 photo: shown as {shown}, GeoTIFF {full}, biggest error {found['largest']:.3f} m")
    return shown == (4000, 3000) and abs(full[0] - 6000) < 3 and abs(full[1] - 4500) < 3 and found["largest"] < 0.05


def test_sideways_photo():
    with workspace() as (work, folder):
        exif = Image.Exif()
        exif[274] = 6                                           # "turn me a quarter to see me upright"
        photo = upload(work, made_up(folder, "phone.jpg", size=(H, W), exif=exif))
        return photo.summary()["width"] == W and Image.open(io.BytesIO(photo.view())).size == (W, H)


def test_names():
    good = True
    with workspace() as (work, folder):
        file = folder / "x.jpg"
        for i, (name, wanted) in enumerate([
                ("my photo (1) [final].jpg", "my photo (1) [final]"), ("मेरी फोटो.jpg", "मेरी फोटो"),
                ("..\\..\\config.jpg", "config"), ("../../evil.jpg", "evil"), ("CON.jpg", "_CON"),
                ('a<b>:"c|?*.jpg', "a_b___c___"), ("drone.v2.jpg", "drone.v2"), (".jpg", "photo"), ("x" * 200 + ".jpg", "x" * 60)]):
            made_up(folder, "x.jpg", seed=100 + i)
            photo = upload(work, file, name)
            photo.set_points(rows(*place(28.6139, 77.2090)))
            photo.map_check()
            photo.confirm()
            photo.save_geotiff()
            ok = photo.folder == work.base / wanted and photo.geotiff.exists() and work.photo(wanted).file.exists()
            print(f"     {'ok  ' if ok else 'BAD '}{name[:40]!r} -> {photo.folder.name[:40]!r}")
            good &= ok
    return good


def test_bad_files():
    with workspace() as (work, folder):
        text, broken = folder / "notes.jpg", folder / "broken.jpg"
        text.write_text("this is not a photo")
        broken.write_bytes(CAMPUS.read_bytes()[:5000])
        codes = problem(upload, work, text), problem(upload, work, broken)
        clean = not [p for p in work.base.iterdir()]            # nothing half-finished is left behind
    return codes == ("notPhoto", "cantRead") and clean


def test_server_is_private():
    with server(samples=True) as (ask, srv, _):
        api = "/api/start"
        checks = {
            "right key": ask("GET", api)[0] == 200,
            "only this computer": srv.server_address[0] == "127.0.0.1",
            "no key": ask("GET", api, key="")[0] == 403,
            "wrong key": ask("GET", api, key="x" * 32)[0] == 403,
            "wrong Host": ask("GET", api, host=f"evil.example:{srv.server_port}")[0] == 403,
            "another website": ask("POST", "/api/settings", {"lang": 1}, origin="https://evil.example")[0] == 403,
            "page without key": ask("GET", "/", key="")[0] == 403 and ask("GET", "/app.js", key="")[0] == 403,
            "page with key": ask("GET", "/?k=" + srv.key, key="")[0] == 200,
            "unknown files": all(ask("GET", p)[0] == 404 for p in (
                "/../config.yaml", "/..%2fconfig.yaml", "/config.yaml", "/web/../config.yaml", "/vendor/leaflet/LICENSE")),
            "photo ids": all(ask("GET", "/img/photo?id=" + urllib.parse.quote(i))[0] == 400 for i in (
                "../config.yaml", "..", ".", "", "C:\\Windows", "../../samples")),
        }
    print("     " + ", ".join(f"{name}: {'ok' if ok else 'BAD'}" for name, ok in checks.items()))
    return all(checks.values())


def test_whole_way_through_the_server():
    before = onetool.file_hash(CAMPUS)
    with server(samples=True) as (ask, srv, _):
        status, photo = ask("POST", "/api/upload?name=campus_photo.jpg", CAMPUS.read_bytes(), raw=True)
        me = {"id": photo["id"]}
        points = [list(p) for p in photo["points"]]
        found = ask("POST", "/api/points", {**me, "points": points})[1]
        points[4][2] += 0.001
        wrong = ask("POST", "/api/points", {**me, "points": points})[1]
        needs_yes = ask("POST", "/api/check", me) == (400, {"error": "over10", "text": ""})
        few = ask("POST", "/api/points", {**me, "points": points[:3]})[0] == 200 and \
            ask("POST", "/api/check", me)[1]["error"] == "need4"
        ask("POST", "/api/points", {**me, "points": photo["points"]})
        early = ask("POST", "/api/save", me)[1].get("error") == "notConfirmed"
        bounds = ask("POST", "/api/check", me)[1]["bounds"]
        overlay = ask("GET", "/img/overlay?id=campus_photo")[1]
        confirmed = ask("POST", "/api/confirm", me)[0] == 200
        saved = ask("POST", "/api/save", me)[1]["saved"]
        pictures = all(ask("GET", f"/img/{p}?id=campus_photo")[1][:3] == b"\xff\xd8\xff" for p in ("photo", "thumb"))
        recent = ask("GET", "/api/start")[1]["recent"]
        again = ask("POST", "/api/open", me)[1]
        opened = []
        real, one_tool.os.startfile = one_tool.os.startfile, opened.append
        try:
            ask("POST", "/api/folder", me)
        finally:
            one_tool.os.startfile = real
        left = [p.name for p in srv.workspace.base.glob("upload-*")]
    return (status == 200 and len(photo["points"]) == 6 and found["epsg"] == 32610 and round(found["largest"], 2) == 0.04
            and wrong["worst"] == 4 and needs_yes and few and early and bounds[0][0] < 37.87 < bounds[1][0]
            and overlay[:4] == b"\x89PNG" and confirmed and saved.endswith("campus_photo_geo.tif") and pictures
            and recent == [{"id": "campus_photo", "name": "campus_photo.jpg", "located": False, "points": 6}]
            and again["confirmed"] and again["saved"] and opened[0].name == "campus_photo" and not left
            and onetool.file_hash(CAMPUS) == before)


def test_settings():
    with server() as (ask, srv, _):
        default = ask("GET", "/api/start")[1]["settings"]
        bad = [ask("POST", "/api/settings", {"own_map": m, "map": "own"}) for m in
               ("https://x.example/{z}/{x}.png", "javascript:alert({x}{y}{z})", "")]
        link = "https://x.example/{z}/{x}/{y}.png"
        ask("POST", "/api/settings", {"own_map": link, "map": "own"})
        ask("POST", "/api/settings", {"lang": 1})
        kept = onetool.Workspace(srv.workspace.base).settings()
    return (default == {"lang": 0, "map": "osm", "own_map": ""} and all(b == (400, {"error": "badLink", "text": ""}) for b in bad)
            and kept == {"lang": 1, "map": "own", "own_map": link})


def test_place_search():
    sent = []

    def fake(request, timeout):
        sent.append((time.monotonic(), request))
        if "offline" in request.full_url:
            raise OSError("no internet")
        found = [] if "nowhere" in request.full_url else [{"boundingbox": ["28.4", "28.9", "76.8", "77.3"], "display_name": "Delhi"}]
        return io.BytesIO(json.dumps(found).encode())
    real, one_tool.urllib.request.urlopen = one_tool.urllib.request.urlopen, fake
    try:
        with server() as (ask, _, _):
            delhi = ask("GET", "/api/find?q=" + urllib.parse.quote("नई दिल्ली"))
            nowhere = ask("GET", "/api/find?q=nowhere")[1]["error"]
            offline = ask("GET", "/api/find?q=offline")[1]["error"]
    finally:
        one_tool.urllib.request.urlopen = real
    slow = all(b[0] - a[0] >= 1 for a, b in zip(sent, sent[1:]))
    return (delhi[1]["bounds"] == [[28.4, 76.8], [28.9, 77.3]] and nowhere == "notFound" and offline == "noNet" and slow
            and sent[0][1].get_header("User-agent") == one_tool.APP_NAME)


def test_stops_after_the_window():
    with server() as (_, srv, _):
        link = http.client.HTTPConnection("127.0.0.1", srv.server_port)
        link.request("GET", "/api/alive?k=" + srv.key)
        answer = link.getresponse()
        waiting = threading.Thread(target=one_tool.wait_until_closed, args=(srv, 1), daemon=True)
        waiting.start()
        time.sleep(2)
        open_ok = waiting.is_alive() and srv.windows == 1       # longer than close_after, but the window is open
        answer.close()
        link.close()
        waiting.join(6)
        return open_ok and not waiting.is_alive() and srv.windows == 0


def test_land_cover_campus():
    """The numbers of the specification (page 10), flat and with the photo turned by 20 degrees."""
    good, before = True, onetool.file_hash(CAMPUS)
    for tilt in (0, 20):
        with workspace() as (work, _):
            run = onetool.LandCoverRun(ready(work, tilt), ["forest", "waterbody", "road"], "solar panel", quick=True)
            photo, status = finish(run)
            found = photo.result()
            ha = {c["name"]: round(c["ha"], 2) for c in found["classes"]}
            corners = np.array([xy for s in found["shapes"] for p in s["rings"] for r in p for xy in r])
            with rasterio.open(photo.work_file) as d:
                same = np.array_equal(d.read().transpose(1, 2, 0), photo.pixels()[0])
                turned = round(float(np.degrees(np.arctan2(d.transform.d, d.transform.a))))
            with open(next((photo.folder / "result").glob("*_areas.csv")), encoding="utf-8") as f:
                table = {line.split(",")[1]: float(line.split(",")[4]) for line in f.read().splitlines()[1:]}
            order = "1=road, 2=waterbody, 3=forest " in photo.log_file.read_text(encoding="utf-8")
            print(f"     {tilt:2} degrees: {ha}, {len(found['shapes'])} shapes, area table {table['forest']} ha forest")
            good &= (status["state"] == "done" and status["percent"] == 100 and ha == {"road": .87, "waterbody": .01, "forest": 17.12}
                     and len(found["shapes"]) == 101 and round(table["forest"], 2) == 17.12 and same and abs(turned - tilt) <= 1
                     and order and corners.min() == 0 and corners.max() == 1024 and found["quick"]
                     and not (photo.folder / "result_unfinished").exists() and onetool.file_hash(photo.file) == before)
    return good


def test_result_belongs_to_its_location():
    with workspace() as (work, folder):
        photo = ready(work, photo=made_up(folder, "मेरी फोटो (1).jpg"))
        points = photo.points().tolist()
        early = photo.result_state() is None and problem(photo.result) == "noResult"
        photo, _ = finish(onetool.LandCoverRun(photo, ["forest", "grass"], quick=True))
        fine = photo.result_state() == "ok" and len(photo.result()["shapes"]) > 0
        moved = [[x, y, lat + 0.0001, lon] for x, y, lat, lon in points]
        photo.set_points(moved)
        photo.confirm()
        old = photo.result_state() == "moved" and problem(photo.result) == "noResult"
        photo.set_points(points)
        photo.confirm()
        return early and fine and old and photo.result_state() == "ok"


def test_land_cover_of_geotiffs():
    """A GeoTIFF with its own location, tilted, in lat/lon and with blank edges. The shapes must fit the photo."""
    good = True
    epsg, t = place(28.6139, 77.2090, tilt=25)
    degrees = Affine(5e-6, 0, 77.2090, 0, -5e-6, 28.6139)
    for name, crs, to_map, blank in (("tilted", epsg, t, False), ("lat/lon", 4326, degrees, False), ("blank edges", epsg, t, True)):
        with workspace() as (work, folder):
            pixels = np.asarray(Image.open(made_up(folder)).convert("RGB"))
            with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True), rasterio.open(
                    folder / "known.tif", "w", driver="GTiff", width=W, height=H, count=3, dtype="uint8", crs=f"EPSG:{crs}", transform=to_map) as d:
                d.write(pixels.transpose(2, 0, 1))
                if blank:
                    d.write_mask(np.pad(np.full((H, W - 20), 255, np.uint8), ((0, 0), (20, 0))))
            photo = upload(work, folder / "known.tif")
            photo.confirm()
            photo, status = finish(onetool.LandCoverRun(photo, ["forest"], quick=True))
            found = photo.result()
            xy = np.array([p for s in found["shapes"] for part in s["rings"] for p in part[0]])
            box = [*xy.min(axis=0), *xy.max(axis=0)]
            with rasterio.open(next((photo.folder / "result").glob("*_classified.tif"))) as d:
                r, c = np.nonzero(d.read(1))                    # what classify.py found, pixel by pixel
            # one pixel is 0.5 x 0.5 m, or 5e-6 degrees of latitude (0.554 m) x longitude (0.489 m)
            ha = len(r) * (0.25 if crs == epsg else 0.554 * 0.489) / 10000
            ok = (status["state"] == "done" and np.allclose(box, (c.min(), r.min(), c.max() + 1, r.max() + 1))
                  and abs(found["classes"][0]["ha"] / ha - 1) < 0.01 and ha > 0.1 and found["edges"] == blank)
            print(f"     {'ok  ' if ok else 'BAD '}{name}: {found['classes'][0]['ha']:.3f} ha, from the pixels {ha:.3f} ha")
            good &= ok
    return good


def test_result_is_never_lost():
    """Windows may refuse to rename the new folder (a virus scanner has it open): then it is used where it is."""
    with workspace() as (work, folder):
        photo = ready(work, photo=made_up(folder))
        real, wait = onetool.os.replace, onetool.time.sleep

        def refuse(a, b):
            if Path(a).name == "result_unfinished":
                raise PermissionError("in use")
            real(a, b)
        onetool.os.replace, onetool.time.sleep = refuse, lambda s: None
        try:
            photo, status = finish(onetool.LandCoverRun(photo, ["forest"], quick=True))
        finally:
            onetool.os.replace, onetool.time.sleep = real, wait
        kept = status["state"] == "done" and len(photo.result()["shapes"]) > 0
        photo, _ = finish(onetool.LandCoverRun(photo, ["forest"], quick=True))
        return kept and photo.result_shapes().parent.name == "result" and photo.result_state() == "ok"


def test_result_open_in_qgis():
    with workspace() as (work, folder):
        photo, _ = finish(onetool.LandCoverRun(ready(work, photo=made_up(folder)), ["forest"], quick=True))
        old = photo.result_shapes()
        before = onetool.file_hash(old)
        with open(old, "rb"):                                   # as if QGIS has the layer open
            photo, status = finish(onetool.LandCoverRun(photo, ["forest", "road"], quick=True))
        return (status["state"] == "done" and photo.result_shapes().parent.name == "result_2" and photo.result_state() == "ok"
                and onetool.file_hash(old) == before)


def test_nothing_found():
    with workspace() as (work, folder):
        Image.new("RGB", (W, H), (255, 255, 255)).save(folder / "white.png")
        photo, status = finish(onetool.LandCoverRun(ready(work, photo=folder / "white.png"), ["forest", "waterbody"], quick=True))
        found = photo.result()
        return status["state"] == "done" and found["classes"] == found["shapes"] == []


def test_stop_ends_the_process():
    with workspace() as (work, folder):
        photo = ready(work, photo=made_up(folder, "stop_test.jpg"))
        run = onetool.LandCoverRun(photo, ["forest"])           # the real AI: it needs much longer than this test
        mark, end = folder.name, time.monotonic() + 15
        while not processes_with(mark) and time.monotonic() < end:
            time.sleep(0.2)
        before, begin = processes_with(mark), time.monotonic()
        run.stop()
        took, after = time.monotonic() - begin, processes_with(mark)
        photo, status = finish(run)
        print(f"     {len(before)} process(es) before Stop, {len(after)} after it, {took:.1f} s")
        return (len(before) > 0 and not after and status["state"] == "stopped" and len(photo.points()) == 6
                and photo.info["confirmed"] and not (photo.folder / "result_unfinished").exists())


def test_failed_run():
    """Each reason gives its own message. Points, location and the old result stay."""
    with workspace() as (work, folder):
        photo, _ = finish(onetool.LandCoverRun(ready(work, photo=made_up(folder)), ["forest"], quick=True))
        points, codes, tries = photo.points().tolist(), [], []
        for error in ("huggingface_hub.errors.LocalEntryNotFoundError: no files", "RuntimeError: not enough memory", "ValueError: हो"):
            script = f"print('offline', os.environ.get('HF_HUB_OFFLINE'))\nprint('PROGRESS 5')\nprint({error!r})\nsys.exit(1)"
            with pretend_ai(folder, script):
                photo, status = finish(onetool.LandCoverRun(photo, ["forest"]))
            codes.append(status["error"])
            tries.append(photo.log_file.read_text(encoding="utf-8").count("offline"))
            assert status["state"] == "failed" and status["text"].endswith("land_cover_log.txt")
        print(f"     messages: {codes}, number of tries: {tries}")
        return (codes == ["noModel", "noMemory", "runFailed"] and tries == [2, 1, 1] and photo.points().tolist() == points
                and photo.info["confirmed"] and photo.result_state() == "ok")


def test_ai_progress():
    """The bar and the text follow what classify.py prints, and the AI is first tried without internet."""
    script = """
print('  Loading LangSAM'); print('PROGRESS 5'); time.sleep(.6)
print('  Image split into 2 tile(s) of up to 640 px.')
for i, what in enumerate(['road', 'waterbody', 'waterbody', 'solar panel'] * 2, 1):
    time.sleep(.3); print(f"  tile 1/2  {what}  'x'  objects=1"); print('PROGRESS', 5 + 10 * i)
print(); print('Cleaning up (smoothing)'); time.sleep(.6)
print('arguments', sys.argv[2:], os.environ.get('HF_HUB_OFFLINE')); sys.exit(1)
"""
    with workspace() as (work, folder), pretend_ai(folder, script):
        run = onetool.LandCoverRun(ready(work, photo=made_up(folder)), ["waterbody", "road", "nonsense"], " Solar  Panel, road,")
        seen = []
        while run.state == "running":
            now = run.status()
            step = (now["stage"], now["what"] if now["stage"] == "search" else "", now["percent"])
            seen += [step] if not seen or step != seen[-1] else []
            time.sleep(0.05)
        said = run.photo.log_file.read_text(encoding="utf-8")
    texts = list(dict.fromkeys((stage, what) for stage, what, _ in seen))
    percents = [p for *_, p in seen]
    print(f"     {texts}")
    return (texts == [("load", ""), ("search", "road"), ("search", "waterbody"), ("search", "solar panel"), ("clean", "")]
            and percents == sorted(percents) and "'--prompt=road, waterbody, solar panel', '--method', 'ai'" in said
            and said.rstrip().endswith("] 1"))


def test_land_cover_through_the_server():
    with server() as (ask, srv, folder):
        photo = ready(srv.workspace, photo=made_up(folder))
        me = {"id": photo.folder.name}
        none = ask("POST", "/api/run", {**me, "classes": ["nonsense"], "other": "solar panel", "quick": True})[1]["error"]
        idle = ask("GET", "/api/run")[1]
        with pretend_ai(folder, "print('PROGRESS 5'); time.sleep(60)"):
            started = ask("POST", "/api/run", {**me, "classes": ["forest"]})[1]
            busy = ask("POST", "/api/run", {**me, "classes": ["forest"]})[1]["error"]
            saved = ask("POST", "/api/save", me)[0] == 200              # the other task stays possible
            after_reload = ask("GET", "/api/start")[1]["run"]["state"]
            stopped = ask("POST", "/api/stop", {})[1]["state"]
        ask("POST", "/api/run", {**me, "classes": ["forest", "road"], "quick": True})
        srv.run._thread.join(60)
        done = ask("GET", "/api/run")[1]
        result = ask("GET", "/api/result?id=" + me["id"])
        confirmed = ask("POST", "/api/confirm", me)[1]
        again = ask("POST", "/api/open", me)[1]
    return (none == "pickOne" and idle is None and started["state"] == after_reload == "running" and busy == "busy" and saved
            and stopped == "stopped" and done["state"] == "done" and result[0] == 200 and result[1]["shapes"]
            and confirmed == {"result": "ok"} and again["result"] == "ok" and again["saved"] and again["tiles"] == 1)


TESTS = [
    ("campus photo: EPSG:32610, 0.04 m, original unchanged", test_campus),
    ("a wrong point 5 is marked, over 10 m needs a yes", test_wrong_point_is_marked),
    ("3 points are refused, 4 points name no culprit", test_too_few_points),
    ("impossible points give a clear message", test_impossible_points),
    ("same photo: points return; other photo, same name: own folder", test_same_photo_again),
    ("a GeoTIFF with a location skips the points", test_geotiff_skips_points),
    ("the map check picture sits in the right place", test_map_check_picture),
    ("a big photo is shown smaller, points stay full-size", test_big_photo_keeps_full_size_points),
    ("a photo stored sideways is shown upright", test_sideways_photo),
    ("spaces, brackets, Hindi and strange names work", test_names),
    ("a wrong or damaged file gives a clear message", test_bad_files),
    ("the server refuses strangers and unknown files", test_server_is_private),
    ("the whole way through the server", test_whole_way_through_the_server),
    ("language and map choice are remembered", test_settings),
    ("place search: own name, 1 per second, clear messages", test_place_search),
    ("the server stops after the window is closed", test_stops_after_the_window),
    ("land cover: 17.12, 0.87, 0.01 ha, 101 shapes, also turned by 20 degrees", test_land_cover_campus),
    ("a result counts only for the location it was made with", test_result_belongs_to_its_location),
    ("land cover of GeoTIFFs: tilted, lat/lon, blank edges", test_land_cover_of_geotiffs),
    ("a finished result is never lost", test_result_is_never_lost),
    ("a result that is open in QGIS is not lost", test_result_open_in_qgis),
    ("nothing found gives an empty result", test_nothing_found),
    ("Stop really ends the AI", test_stop_ends_the_process),
    ("a failed run keeps the points and says why", test_failed_run),
    ("the progress bar follows the AI", test_ai_progress),
    ("land cover through the server", test_land_cover_through_the_server),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # for the Hindi file name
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
