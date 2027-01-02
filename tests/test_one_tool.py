"""Checks the One Tool window: its logic and its private server (temporary folders, no AI, no internet).

Run:  <AI Python> tests\\test_one_tool.py
"""
import contextlib
import http.client
import io
import json
import shutil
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
