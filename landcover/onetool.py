"""The logic of the One Tool window: photos, points, map check, GeoTIFF and land cover.

There is no web code in here: one_tool.py is the server and web/ is the page.

Every photo gets its own folder in outputs/one_tool/, for example campus_photo/ with
    campus_photo.jpg          a copy of the photo (the original is never touched)
    campus_photo_points.csv   pixel_x,pixel_y,lat,lon
    location.json             where the photo is, its hash, and whether the user confirmed it
    campus_photo_geo.tif      only after "Save GeoTIFF"
    campus_photo_work.tif     what the AI gets: the original pixels with the (tilted) location
    result/                   the files from classify.py, never edited
    land_cover_log.txt        everything classify.py said in the last run
    thumb.jpg                 small picture for the list of recent photos
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import warnings
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from PIL import Image
from rasterio.errors import NotGeoreferencedWarning, RasterioError
from rasterio.warp import Resampling, reproject, transform

import georeference
from . import georef
from .georef import PointError
from .imageio import read_image
from .settings import PROJECT_DIR, build_classes, load_config, parse_prompt
from .tiling import make_tiles

OUT_DIR = PROJECT_DIR / "outputs" / "one_tool"
SAMPLES = PROJECT_DIR / "samples"
CLASSIFY = PROJECT_DIR / "classify.py"
VIEW_SIZE = 4000        # bigger photos are shown smaller in the window (points stay in full-size pixels)
OVERLAY_SIZE = 1600     # size of the picture for the map check
WEB_MAP = "EPSG:3857"   # the grid that web maps use
EARTH = 6378137.0       # its earth radius in metres
ENDINGS = {"JPEG": ".jpg", "PNG": ".png", "TIFF": ".tif"}


class Problem(Exception):
    """Something the user can solve. `code` is the name of the message in web/app.js."""

    def __init__(self, code: str, text: str = ""):
        super().__init__(text or code)
        self.code, self.text = code, text


# ------------------------------------------------------------------ small helpers

def file_kind(path: Path) -> str | None:
    """JPEG, PNG or TIFF, from the first bytes of the file. The name may be wrong."""
    with open(path, "rb") as f:
        start = f.read(8)
    if start.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if start == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    return "TIFF" if start[:4] in (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+") else None


def file_hash(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def safe_name(name: str, kind: str) -> str:
    """A file name that Windows accepts. Spaces, brackets and Hindi letters may stay."""
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", re.split(r"[\\/]", name)[-1])
    base = georeference.base_name(Path(name or "photo"))
    ending = name[len(base):] or ENDINGS[kind]
    base = base.strip(" .")[:60].strip(" .") or "photo"
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", base, re.I):      # names Windows keeps for itself
        base = "_" + base
    return base + ending


def write_safely(path: Path, write) -> None:
    """Write to a temporary name first, so a failed save never damages the file that is there."""
    tmp = path.with_name(path.name + ".unfinished")
    try:
        write(tmp)
        os.replace(tmp, path)
    except PermissionError:
        raise Problem("fileOpen", path.name) from None
    except OSError as e:
        raise Problem("cantSave", str(e)) from None
    finally:
        tmp.unlink(missing_ok=True)


def own_location(path: Path) -> tuple | None:
    """(map grid, pixel -> map) if this TIFF already knows where it is, else None."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with rasterio.open(path) as src:
                if src.crs is None or src.transform == Affine.identity():
                    return None
                corners = [src.transform * c for c in ((0, 0), (src.width, src.height))]
                place = transform(src.crs, "EPSG:4326", *zip(*corners))
                return (src.crs, src.transform) if np.isfinite(place).all() else None
    except RasterioError:
        return None


def read_pixels(path: Path, located: bool) -> tuple[np.ndarray, np.ndarray | None]:
    """(photo as height x width x 3, mask or None). The mask is 0 where a GeoTIFF has blank edges."""
    try:
        if not located:
            try:
                return georeference.read_photo(path), None
            except OSError:
                if file_kind(path) != "TIFF":
                    raise
        rgb, _ = read_image(str(path))          # also understands 16-bit and many-band TIFFs
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with rasterio.open(path) as src:
                mask = src.dataset_mask()
        return rgb, None if mask.all() else mask
    except (OSError, ValueError, SyntaxError, RasterioError) as e:
        raise Problem("cantRead", str(e)) from None


def shrink(rgb: np.ndarray, limit: int) -> np.ndarray:
    height, width = rgb.shape[:2]
    k = limit / max(height, width)
    if k >= 1:
        return rgb
    return np.asarray(Image.fromarray(rgb).resize((max(1, round(width * k)), max(1, round(height * k))), Image.BOX))


def jpeg(rgb: np.ndarray, quality: int = 90) -> bytes:
    out = io.BytesIO()
    Image.fromarray(rgb).save(out, "JPEG", quality=quality)
    return out.getvalue()


def on_web_map(rgb: np.ndarray, mask: np.ndarray | None, to_map: Affine, crs) -> tuple[bytes, list]:
    """The photo as a PNG in the grid of web maps, with transparent edges, and its
    [[south, west], [north, east]]. (Using only the corner lat/lon would turn or stretch it.)"""
    height, width = rgb.shape[:2]
    small = shrink(rgb, 2 * OVERLAY_SIZE)
    h, w = small.shape[:2]
    alpha = np.full((h, w), 255, np.uint8) if mask is None else \
        np.asarray(Image.fromarray(mask).resize((w, h), Image.NEAREST))

    k, first, last = np.linspace(0, 1, 21), np.zeros(21), np.ones(21)        # walk along all four edges
    x, y = to_map * (np.concatenate([k, k, first, last]) * width, np.concatenate([first, last, k, k]) * height)
    x, y = (np.array(v) for v in transform(crs, WEB_MAP, x, y))
    world = 2 * math.pi * EARTH
    if x.max() - x.min() > world / 2:           # the photo lies across longitude 180
        x = np.where(x < 0, x + world, x)
    size = max(x.max() - x.min(), y.max() - y.min()) / min(OVERLAY_SIZE, 1.2 * max(w, h))
    cols, rows = (max(1, math.ceil((v.max() - v.min()) / size)) for v in (x, y))
    grid = Affine(size, 0, x.min(), 0, -size, y.max())
    small_to_map = to_map * Affine.scale(width / w, height / h)

    out = np.zeros((rows, cols, 4), np.uint8)
    for i, band in enumerate((*np.moveaxis(small, 2, 0), alpha)):
        turned = np.zeros((rows, cols), np.uint8)
        reproject(np.ascontiguousarray(band), turned, src_transform=small_to_map, src_crs=crs, dst_transform=grid,
                  dst_crs=WEB_MAP, resampling=Resampling.nearest if i == 3 else Resampling.bilinear)
        out[..., i] = turned
    png = io.BytesIO()
    Image.fromarray(out).save(png, "PNG", compress_level=1)

    def lat_lon(x, y):
        return [math.degrees(math.atan(math.sinh(y / EARTH))), math.degrees(x / EARTH)]
    return png.getvalue(), [lat_lon(*(grid * (0, rows))), lat_lon(*(grid * (cols, 0)))]


# ------------------------------------------------------------------ one photo

class Photo:
    """One folder in outputs/one_tool/."""
    _pixels: tuple = (None, None)       # the last photo that was read, so it is not read for every click

    def __init__(self, folder: Path, info: dict):
        self.folder, self.info = folder, info
        self.file = folder / info["photo"]
        base = georeference.base_name(self.file)
        self.points_file = folder / f"{base}_points.csv"
        self.geotiff = folder / f"{base}_geo.tif"
        self.work_file = self.file if self.located else folder / f"{base}_work.tif"
        self.log_file = folder / "land_cover_log.txt"

    @property
    def located(self) -> bool:
        """True for a GeoTIFF that already has a location: it needs no points."""
        return self.info["source"] == "geotiff"

    def write_info(self, **changes) -> None:
        self.info.update(changes)
        text = json.dumps(self.info, indent=2, ensure_ascii=False)
        write_safely(self.folder / "location.json", lambda p: p.write_text(text, encoding="utf-8"))

    def pixels(self) -> tuple[np.ndarray, np.ndarray | None]:
        if Photo._pixels[0] != self.file:
            Photo._pixels = (None, None)        # free the memory of the old one first
            Photo._pixels = (self.file, read_pixels(self.file, self.located))
        return Photo._pixels[1]

    def view(self) -> bytes:
        return jpeg(shrink(self.pixels()[0], VIEW_SIZE))

    # ---- points

    def points(self) -> np.ndarray:
        """One row per point: pixel_x, pixel_y, lat, lon."""
        try:
            return georeference.read_points(self.points_file) if self.points_file.exists() else np.empty((0, 4))
        except PointError as e:
            raise Problem("badPoints", f"{self.points_file}: {e}") from None

    def set_points(self, points) -> None:
        """Save the points at once. New points need a new map check."""
        try:
            new = np.array(points, float).reshape(-1, 4)
        except (TypeError, ValueError):
            raise Problem("badPoints") from None
        if not np.isfinite(new).all():
            raise Problem("badPoints")
        before = self.points() if self.points_file.exists() else None
        write_safely(self.points_file, lambda p: georeference.write_points(p, new.tolist()))
        if before is None or not np.array_equal(before, self.points()):
            self.write_info(epsg=None, transform=None, largest_error_m=None, confirmed=False, geotiff_saved=False)

    def check(self) -> dict:
        """Everything the window shows about the points."""
        p = self.points()
        out = {"n": len(p), "epsg": None, "errors": None, "largest": None, "over": False, "worst": None, "problem": None}
        if len(p) < georef.MIN_POINTS:
            return out
        try:
            epsg, metres, fit = georef.locate(p[:, :2], p[:, 2:], self.info["width"], self.info["height"])
            errors, worst = georef.point_errors(p[:, :2], metres)
            largest = float(np.nanmax(errors))
            over = largest > georeference.WARN_METRES
            out.update(epsg=epsg, largest=largest, over=over,
                       errors=[None if np.isnan(e) else float(e) for e in errors],
                       # with only 4 points nobody can know WHICH one is wrong
                       worst=worst if over and len(p) > georef.MIN_POINTS else None)
            georef.output_grid(fit, self.info["width"], self.info["height"])
            self._fit = fit
        except PointError as e:
            out["problem"] = str(e)
        return out

    # ---- location

    def _location(self, anyway: bool) -> tuple:
        """(map grid, pixel -> map, check). Refuses points that are not good enough."""
        if self.located:
            crs, to_map = own_location(self.file)
            return crs, to_map, {"epsg": crs.to_epsg(), "largest": None}
        found = self.check()
        if found["n"] < georef.MIN_POINTS:
            raise Problem("need4")
        if found["problem"]:
            raise Problem("points", found["problem"])
        if found["over"] and not anyway:
            raise Problem("over10")
        return f"EPSG:{found['epsg']}", self._fit, found

    def map_check(self, anyway: bool = False) -> tuple[bytes, list]:
        """(picture, bounds) to lay the photo over the web map."""
        crs, to_map, _ = self._location(anyway)
        rgb, mask = self.pixels()
        return on_web_map(rgb, mask, to_map, crs)

    def confirm(self, anyway: bool = False) -> None:
        """The user looked at the map check and said it is right."""
        crs, to_map, found = self._location(anyway)
        self.write_info(epsg=found["epsg"], transform=list(to_map)[:6], largest_error_m=found["largest"], confirmed=True)

    def save_geotiff(self) -> Path:
        if not self.info["confirmed"]:
            raise Problem("notConfirmed")
        if self.located:                        # an exact copy keeps every detail
            write_safely(self.geotiff, lambda p: shutil.copyfile(self.file, p))
        else:
            try:
                georef.save_geotiff(self.pixels()[0], Affine(*self.info["transform"]), self.info["epsg"], self.geotiff)
            except PermissionError:
                raise Problem("fileOpen", self.geotiff.name) from None
            except (OSError, RasterioError) as e:
                raise Problem("cantSave", str(e)) from None
        self.write_info(geotiff_saved=True)
        return self.geotiff

    # ---- land cover

    def write_work_file(self) -> None:
        """The original pixels with the location beside them. (The GeoTIFF is turned north-up, so a tilted photo
        gets blank edges there, and those spoil the result.) A GeoTIFF with its own location is used as it is."""
        if self.located:
            return
        rgb = self.pixels()[0]

        def write(path):
            with rasterio.open(path, "w", driver="GTiff", width=rgb.shape[1], height=rgb.shape[0], count=3, dtype="uint8",
                               crs=f"EPSG:{self.info['epsg']}", transform=Affine(*self.info["transform"]),
                               photometric="RGB", compress="deflate", tiled=True, bigtiff="IF_SAFER") as dst:
                dst.write(np.moveaxis(rgb, 2, 0))
        try:
            write_safely(self.work_file, write)
        except RasterioError as e:
            raise Problem("cantSave", str(e)) from None

    def take_result(self, new: Path, quick: bool, transform: list) -> None:
        """Put a finished run in place of the old one. If QGIS still has the old files open, they stay
        and the new ones go to result_2: minutes of AI work must never be lost."""
        old, target, n = self.folder / "result_old", self.folder / "result", 1
        shutil.rmtree(old, ignore_errors=True)
        while target.exists():
            try:
                os.replace(target, old)
            except OSError:
                n += 1
                target = self.folder / f"result_{n}"
        for _ in range(10):
            try:
                os.replace(new, target)
                break
            except PermissionError:             # a virus scanner may still be looking at the new files
                time.sleep(0.5)
        else:
            target = new                        # then they stay where they are
        shutil.rmtree(old, ignore_errors=True)
        self.write_info(result={"folder": target.name, "quick": quick, "transform": transform})

    def result_shapes(self) -> Path | None:
        """The polygons of the last run, or None."""
        folder = self.folder / (self.info.get("result") or {}).get("folder", "result")
        return next(folder.glob("*_landcover.gpkg"), None) if self.info.get("result") else None

    def result_state(self) -> str | None:
        """None = nothing yet, "ok", or "moved": the points changed afterwards, so its areas are wrong."""
        if self.result_shapes() is None:
            return None
        return "ok" if self.info["confirmed"] and self.info["result"]["transform"] == self.info["transform"] else "moved"

    def result(self) -> dict:
        """The colours for the window: every shape in photo pixels, and the totals per class."""
        import geopandas as gpd     # slow to load, so only when it is needed
        if self.result_state() != "ok":
            raise Problem("noResult")
        try:
            table = gpd.read_file(self.result_shapes(), layer="landcover")
        except (OSError, ValueError, RuntimeError) as e:
            raise Problem("noResult", str(e)) from None
        to_photo = ~Affine(*self.info["transform"])

        def ring(line):
            x, y = to_photo * np.asarray(line.coords)[:, :2].T
            return np.column_stack([x, y]).round(1).tolist()
        names = list(dict.fromkeys(table["class_name"]))
        classes = [{"name": c, "color": str(rows["color"].iloc[0]), "ha": float(rows["area_m2"].sum()) / 10000, "n": len(rows)}
                   for c in names for rows in [table[table["class_name"] == c]]]
        shapes = [{"c": names.index(c), "rings": [[ring(r) for r in (p.exterior, *p.interiors)]
                                                  for p in getattr(shape, "geoms", [shape])]}
                  for c, shape in zip(table["class_name"], table.geometry)]
        return {"classes": classes, "shapes": shapes, "quick": self.info["result"]["quick"],
                "edges": self.located and self.pixels()[1] is not None}

    # ---- for the window

    def summary(self) -> dict:
        """What the window needs to show this photo."""
        saved = self.info.get("geotiff_saved") and self.geotiff.exists()
        cut = load_config()["tiling"]
        return {"id": self.folder.name, "name": self.info["photo"], "width": self.info["width"],
                "height": self.info["height"], "located": self.located, "confirmed": self.info["confirmed"],
                "points": [] if self.located else self.points().tolist(), "saved": shown(self.geotiff) if saved else None,
                "tiles": len(make_tiles(self.info["height"], self.info["width"], cut.get("tile_size", 1024), cut.get("overlap", 128))),
                "result": self.result_state()}


def shown(path: Path) -> str:
    """The path as the user sees it: short if it is inside the project."""
    return str(path.relative_to(PROJECT_DIR) if path.is_relative_to(PROJECT_DIR) else path)


# ------------------------------------------------------------------ one land-cover run

NO_MODEL = ("LocalEntryNotFoundError", "OfflineModeIsEnabled", "Max retries exceeded", "couldn't connect to",
            "outgoing traffic has been disabled")
NO_MEMORY = ("MemoryError", "not enough memory", "Unable to allocate", "out of memory", "paging file is too small")


class LandCoverRun:
    """classify.py in its own process, so the window stays free and Stop really ends it.
    Its PROGRESS lines and messages become the progress bar. Only one may run at a time."""

    def __init__(self, photo: Photo, known: list, other: str = "", quick: bool = False, lock=None):
        if not photo.info["confirmed"]:
            raise Problem("notConfirmed")
        cfg = load_config()
        names = [c for c in cfg["classes"] if c in known]           # always in the order of config.yaml
        if not quick and other.strip(" ,;"):                        # the quick test only has rules for known classes
            names += parse_prompt(other[:300])
        if not names:
            raise Problem("pickOne")
        self.classes = build_classes(list(dict.fromkeys(names)), cfg)
        self.photo, self.quick = photo, quick
        self.lock = lock or threading.RLock()
        self.state, self.percent, self.stage, self.problem = "running", 0, "load", None
        self.searches = 0               # finished searches (one per tile and phrase)
        self._stop, self._process = threading.Event(), None
        self.new = photo.folder / "result_unfinished"
        shutil.rmtree(self.new, ignore_errors=True)
        photo.write_work_file()
        self.transform = photo.info["transform"]
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()

    def status(self) -> dict:
        """For the window. "what" is the class that is searched now."""
        order = [c.name for c in self.classes for _ in (c.ai_prompts if not self.quick else [0])]
        return {"id": self.photo.folder.name, "state": self.state, "percent": self.percent, "stage": self.stage,
                "what": order[self.searches % len(order)], "quick": self.quick,
                "error": self.problem and self.problem.code, "text": self.problem and self.problem.text}

    def stop(self) -> None:
        """End the process (and any process it started) and wait until it is really gone."""
        self._stop.set()
        self._kill()
        self._thread.join(30)

    def _kill(self) -> None:
        process = self._process
        if process and process.poll() is None:
            # python.exe of a venv only starts the real Python, so the whole family must go (/T)
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
            process.kill()

    def _work(self) -> None:
        try:
            with open(self.photo.log_file, "w", encoding="utf-8") as log:
                # First without internet: an installed AI needs none, and would wait minutes for it. Only if its
                # files are missing once more with internet, to download them.
                said, code = self._classify(log, {} if self.quick else {"HF_HUB_OFFLINE": "1"})
                if code and not self.quick and not self._stop.is_set() and any(m in said for m in NO_MODEL):
                    self.stage, self.percent = "download", 0
                    said, code = self._classify(log, {})
            if self._stop.is_set():
                self.state = "stopped"
            elif code:
                self._fail(said)
            else:
                with self.lock:
                    photo = Photo(self.photo.folder, json.loads((self.photo.folder / "location.json").read_text(encoding="utf-8")))
                    photo.take_result(self.new, self.quick, self.transform)
                self.percent, self.state = 100, "done"
        except Exception as e:
            self.problem, self.state = e if isinstance(e, Problem) else Problem("runFailed", str(e)), "failed"
        if self.state != "done":
            shutil.rmtree(self.new, ignore_errors=True)

    def _classify(self, log, extra: dict) -> tuple[str, int]:
        """Run classify.py once -> (the end of what it said, its exit code)."""
        command = [sys.executable, "-W", "ignore", str(CLASSIFY), str(self.photo.work_file),
                   "--prompt=" + ", ".join(c.name for c in self.classes),
                   "--method", "classic" if self.quick else "ai", "--out", str(self.new)]
        self.searches = 0
        self._process = subprocess.Popen(command, cwd=PROJECT_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                         env={**os.environ, "PYTHONIOENCODING": "utf-8", **extra})
        if self._stop.is_set():         # Stop was pressed in the moment before it started
            self._kill()
        said = []
        for line in self._process.stdout:
            log.write(line)
            log.flush()
            said = said[-400:] + [line]
            self._read(line)
        return "".join(said), self._process.wait()

    def _read(self, line: str) -> None:
        if m := re.match(r"PROGRESS (\d+)", line):
            self.percent = max(self.percent, min(int(m[1]), 99))
            if self.percent >= 85:          # classify.py has finished searching
                self.stage = "clean"
        elif "Image split into" in line or (self.quick and "Georef :" in line):
            self.stage = "search"
        elif re.match(r"  (tile \d+/|\[classic\])", line):
            self.searches += 1

    def _fail(self, said: str) -> None:
        code = "noModel" if any(m in said for m in NO_MODEL) else "noMemory" if any(m in said for m in NO_MEMORY) else \
            "cantSave" if "No space left" in said else "runFailed"
        self.problem, self.state = Problem(code, shown(self.photo.log_file)), "failed"


# ------------------------------------------------------------------ all photos

class Workspace:
    """All photos in outputs/one_tool/, and the settings of the window."""

    def __init__(self, base: Path = OUT_DIR, samples: Path = SAMPLES):
        self.base, self.samples = base, samples
        base.mkdir(parents=True, exist_ok=True)

    def photos(self) -> list[Photo]:
        """Newest first. Folders that are not ours or are damaged are skipped."""
        found = []
        for info_file in self.base.glob("*/location.json"):
            try:
                photo = Photo(info_file.parent, json.loads(info_file.read_text(encoding="utf-8")))
                found.append((photo.info["opened"], photo.info["photo_hash"], photo))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return [photo for *_, photo in sorted(found, key=lambda f: f[0], reverse=True)]

    def photo(self, name: str) -> Photo:
        """The photo in this folder. Only real photo folders count, so a name like ../x finds nothing."""
        for photo in self.photos():
            if photo.folder.name == name and photo.file.exists():
                return photo
        raise Problem("noPhoto")

    def recent(self, limit: int = 6) -> list[dict]:
        out = []
        for photo in self.photos():
            if photo.file.exists() and len(out) < limit:
                try:
                    points = 0 if photo.located else len(photo.points())
                except Problem:
                    points = 0
                out.append({"id": photo.folder.name, "name": photo.info["photo"], "located": photo.located,
                            "points": points})
        return out

    def open_again(self, name: str) -> Photo:
        photo = self.photo(name)
        photo.write_info(opened=time.time())
        return photo

    def open_upload(self, upload: Path, name: str) -> Photo:
        """Take a copy of a photo (upload) into its own folder, or find the folder it already has."""
        kind = file_kind(upload)
        if kind is None:
            raise Problem("notPhoto")
        digest = file_hash(upload)
        for photo in self.photos():
            if photo.info["photo_hash"] == digest:
                if not photo.file.exists():
                    os.replace(upload, photo.file)
                photo.write_info(opened=time.time())
                return photo

        name = safe_name(name, kind)
        located = kind == "TIFF" and own_location(upload) is not None
        pixels = read_pixels(upload, located)           # stops here if the photo is damaged
        height, width = pixels[0].shape[:2]
        base = georeference.base_name(Path(name))
        folder, n = self.base / base, 1
        while folder.exists():
            n += 1
            folder = self.base / f"{base}_{n}"
        folder.mkdir(parents=True)
        photo = Photo(folder, {"photo": name, "photo_hash": digest, "width": width, "height": height,
                               "source": "geotiff" if located else "points", "epsg": None, "transform": None,
                               "largest_error_m": None, "confirmed": False, "geotiff_saved": False,
                               "opened": time.time()})
        os.replace(upload, photo.file)
        Photo._pixels = (photo.file, pixels)
        (folder / "thumb.jpg").write_bytes(jpeg(shrink(pixels[0], 160), 82))
        photo.write_info()
        if not located:
            points = self._sample_points(digest, photo.file.stat().st_size)
            if points is not None:
                photo.set_points(points)
        return photo

    def _sample_points(self, digest: str, size: int) -> np.ndarray | None:
        """If the same photo is in the samples folder with a ..._points.csv beside it (from
        georeference.bat), use those points: points are never asked twice."""
        for file in self.samples.iterdir() if self.samples.is_dir() else ():
            points = file.with_name(georeference.base_name(file) + "_points.csv")
            if file.is_file() and points.is_file() and file.stat().st_size == size and file_hash(file) == digest:
                try:
                    return georeference.read_points(points)
                except PointError:
                    return None
        return None

    # ---- settings of the window

    def settings(self) -> dict:
        try:
            saved = json.loads((self.base / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        return {"lang": 0, "map": "osm", "own_map": "", **(saved if isinstance(saved, dict) else {})}

    def save_settings(self, changes: dict) -> dict:
        new = self.settings()
        if "lang" in changes:
            new["lang"] = 1 if changes["lang"] == 1 else 0
        if "own_map" in changes:
            link = str(changes["own_map"]).strip()
            if not re.match(r"https?://", link) or not all(part in link for part in ("{z}", "{x}", "{y}")):
                raise Problem("badLink")
            new["own_map"] = link
        if changes.get("map") in ("osm", "esri", "own"):
            new["map"] = changes["map"]
        text = json.dumps(new, indent=2)
        write_safely(self.base / "settings.json", lambda p: p.write_text(text, encoding="utf-8"))
        return new
