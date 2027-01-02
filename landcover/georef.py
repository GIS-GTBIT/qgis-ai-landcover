"""The maths that gives a photo its place on the map (the command is georeference.py).

Steps:
  1. locate()        checks the known points, picks the UTM zone (a map grid in metres)
                     and fits the photo onto it.
  2. point_errors()  measures how well each point agrees with the other points.
  3. save_geotiff()  turns the photo north-up and saves it with its location.

Points are two numpy tables with one row per point: pixels = (x, y) from the photo's
top-left corner, latlon = (latitude, longitude) in degrees.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from rasterio.warp import Resampling, reproject, transform

MIN_POINTS = 4
MIN_WIDTH = 0.05        # points count as "on one line" if their cloud is under 5% as wide as it is long
MAX_DEGREES = 5         # a point further than this from the others must be a typing mistake
MAX_GROWTH = 10         # a photo that needs 10x more pixels on the map is stretched beyond use


class PointError(ValueError):
    """Something is wrong with the points. The text is written for the user."""


# ------------------------------------------------------------------ 1. check and fit

def _names(rows) -> str:
    """[0] -> 'Point 1', [0, 2] -> 'Points 1, 3'"""
    return ("Point " if len(rows) == 1 else "Points ") + ", ".join(str(int(i) + 1) for i in rows)


def _centre(latlon: np.ndarray) -> tuple[float, float]:
    """Average lat/lon. Also right where longitude jumps from 180 to -180."""
    first = latlon[0, 1]
    steps = (latlon[:, 1] - first + 180) % 360 - 180
    return float(latlon[:, 0].mean()), float((first + steps.mean() + 180) % 360 - 180)


def utm_epsg(lat: float, lon: float) -> int:
    """EPSG code of the UTM zone: 326xx in the north, 327xx in the south."""
    zone = min(int((lon + 180) // 6) + 1, 60)
    return (32600 if lat >= 0 else 32700) + zone


def to_metres(latlon: np.ndarray, epsg: int) -> np.ndarray:
    east, north = transform("EPSG:4326", f"EPSG:{epsg}", latlon[:, 1], latlon[:, 0])
    return np.column_stack([east, north])


def fit_affine(pixels: np.ndarray, metres: np.ndarray) -> Affine:
    """Least squares: the move + turn + scale + slant that fits all points best."""
    p0, m0 = pixels.mean(axis=0), metres.mean(axis=0)      # working around the middle keeps it exact
    (a, d), (b, e) = np.linalg.lstsq(pixels - p0, metres - m0, rcond=None)[0]
    return Affine(a, b, m0[0] - a * p0[0] - b * p0[1],
                  d, e, m0[1] - d * p0[0] - e * p0[1])


def _on_one_line(xy: np.ndarray) -> bool:
    long, short = np.linalg.svd(xy - xy.mean(axis=0), compute_uv=False)
    return short < MIN_WIDTH * long


def _stretch(t: Affine) -> float:
    """1 = every direction has the same scale (a normal photo); 2 = one direction is twice as long."""
    long, short = np.linalg.svd([[t.a, t.b], [t.d, t.e]], compute_uv=False)
    return long / max(short, 1e-12)


def _swapping_helps(latlon: np.ndarray, bad: np.ndarray) -> bool:
    """Would the impossible rows be fine with lat and lon swapped? If other rows are fine already,
    the swapped rows must also land near those. Otherwise it is just a typing mistake."""
    back = latlon[bad][:, ::-1]
    if (back[:, 0] > 84).any() or (back[:, 0] < -80).any() or (abs(back[:, 1]) > 180).any():
        return False
    fine = np.delete(latlon, bad, axis=0)
    return len(fine) == 0 or bool((abs(back - np.median(fine, axis=0)) <= MAX_DEGREES).all())


def _check_numbers(pixels: np.ndarray, latlon: np.ndarray, width: int, height: int) -> None:
    """The checks that need no map: number of points, limits, duplicates, one line."""
    if len(pixels) < MIN_POINTS:
        raise PointError(f"Only {len(pixels)} point(s). At least {MIN_POINTS} are needed; 6 is better.")
    if not (np.isfinite(pixels).all() and np.isfinite(latlon).all()):
        raise PointError("Some values are not normal numbers.")

    bad = np.flatnonzero((pixels < 0).any(axis=1) | (pixels > [width, height]).any(axis=1))
    if len(bad):
        raise PointError(f"{_names(bad)}: outside the photo. The photo is {width} x {height} pixels, so "
                         f"pixel_x must be 0 to {width} and pixel_y 0 to {height}.")

    lat, lon = latlon.T
    # UTM only covers 80 south to 84 north. Values beyond that are nearly always a longitude.
    bad = np.flatnonzero((lat > 84) | (lat < -80) | (abs(lon) > 180))
    if len(bad):
        if _swapping_helps(latlon, bad):
            raise PointError(f"{_names(bad)}: lat and lon look swapped. Latitude comes first and is "
                             "between -80 and 84.")
        raise PointError(f"{_names(bad)}: impossible lat/lon. Latitude must be between -80 and 84, "
                         "longitude between -180 and 180.")

    for i in range(len(pixels)):
        for j in range(i):
            if np.hypot(*(pixels[i] - pixels[j])) < 1:
                raise PointError(f"{_names([j, i])}: duplicates, the same place in the photo.")
            if abs(latlon[i] - latlon[j]).max() < 1e-7:
                raise PointError(f"{_names([j, i])}: duplicates, the same lat/lon.")

    if _on_one_line(pixels):
        raise PointError("The points are almost on one line in the photo. Spread them out, for example "
                         "near all four corners.")

    east = (lon - lon[0] + 180) % 360 - 180        # counted from point 1: also right across longitude 180
    far = np.column_stack([lat - np.median(lat), east - np.median(east)])
    bad = np.flatnonzero(abs(far).max(axis=1) > MAX_DEGREES)
    if len(bad):
        raise PointError(f"{_names(bad)}: hundreds of kilometres away from the other points. Check for a typing "
                         "mistake, a missing minus sign, or swapped lat and lon.")


def locate(pixels: np.ndarray, latlon: np.ndarray, width: int, height: int) -> tuple[int, np.ndarray, Affine]:
    """Check everything, then return (EPSG code, points in metres, photo -> map transform)."""
    _check_numbers(pixels, latlon, width, height)
    epsg = utm_epsg(*_centre(latlon))
    metres = to_metres(latlon, epsg)
    if _on_one_line(metres):
        raise PointError("The lat/lon values are almost on one line, but the points in the photo are not. "
                         "Check the lat/lon values.")
    fit = fit_affine(pixels, metres)
    # In a photo y counts down, on a map north counts up. So a normal fit has a NEGATIVE determinant.
    if fit.determinant > 0:
        if _fits_better_swapped(pixels, latlon, _stretch(fit)):
            raise PointError("lat and lon look swapped. Latitude comes first, then longitude.")
        raise PointError("The result would be mirrored. Usual causes: pixel_x and pixel_y are swapped, lat and "
                         "lon are swapped, or a minus sign is missing (south and west are negative).")
    return epsg, metres, fit


def _fits_better_swapped(pixels: np.ndarray, latlon: np.ndarray, stretch_now: float) -> bool:
    """Swapping lat and lon mirrors the photo AND stretches it. A photo that is only mirrored
    keeps its shape. So: does the photo get a clearly better shape when they are swapped back?"""
    back = latlon[:, ::-1]
    if back[:, 0].max() > 84 or back[:, 0].min() < -80:
        return False
    fit = fit_affine(pixels, to_metres(back, utm_epsg(*_centre(back))))
    return fit.determinant < 0 and _stretch(fit) * 1.02 < stretch_now


# ------------------------------------------------------------------ 2. errors

def point_errors(pixels: np.ndarray, metres: np.ndarray) -> tuple[np.ndarray, int]:
    """Return (error of each point in metres, row of the worst point).

    Leave-one-out: fit the photo WITHOUT a point, then see how far off that point is. There is a
    shortcut that gives the same answer without refitting: distance / freedom. "Freedom" is 0..1:
    how little the fit depends on that one point. Near 0 no other point can check it -> nan.

    The worst point is not simply the biggest error: one wrong point also spoils the fit used to
    test the others, and a point at the edge can then look worse than the wrong one.
    Distance / sqrt(freedom) corrects for that (statisticians call it a studentized residual).
    With only 4 points this score is the same for all of them, so the biggest error is used.
    """
    fit = fit_affine(pixels, metres)
    predicted = np.column_stack(fit * tuple(pixels.T))
    distance = np.hypot(*(metres - predicted).T)
    q = np.linalg.qr(pixels - pixels.mean(axis=0))[0]
    freedom = 1 - 1 / len(pixels) - (q ** 2).sum(axis=1)
    freedom = np.where(freedom < 0.01, np.nan, freedom)
    errors = distance / freedom
    score = errors if len(pixels) == MIN_POINTS else distance / np.sqrt(freedom)
    return errors, int(np.nanargmax(score))


# ------------------------------------------------------------------ 3. save

def output_grid(fit: Affine, width: int, height: int) -> tuple[Affine, int, int]:
    """North-up grid that holds the whole photo, with the photo's own level of detail."""
    size = math.sqrt(abs(fit.determinant))
    xs, ys = zip(*(fit * corner for corner in ((0, 0), (width, 0), (0, height), (width, height))))
    cols = max(1, round((max(xs) - min(xs)) / size))
    rows = max(1, round((max(ys) - min(ys)) / size))
    if cols * rows > MAX_GROWTH * width * height:
        raise PointError("These points would stretch the photo far too much. At least one of them is wrong; "
                         "start with the one marked as worst.")
    return Affine(size, 0, min(xs), 0, -size, max(ys)), cols, rows


def save_geotiff(rgb: np.ndarray, fit: Affine, epsg: int, path: Path) -> float:
    """Save the photo (height x width x 3, 8-bit) as a north-up GeoTIFF. Returns the pixel size in metres."""
    height, width = rgb.shape[:2]
    grid, cols, rows = output_grid(fit, width, height)
    crs = f"EPSG:{epsg}"

    def turn(band):
        out = np.zeros((rows, cols), np.uint8)
        reproject(band, out, src_transform=fit, src_crs=crs, dst_transform=grid, dst_crs=crs,
                  resampling=Resampling.nearest)
        return out

    # Write to a temporary name first, so a failed save never damages an older result
    tmp = path.with_name(path.stem + ".unfinished.tif")
    try:
        with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True), rasterio.open(
                tmp, "w", driver="GTiff", width=cols, height=rows, count=3, dtype="uint8", crs=crs,
                transform=grid, photometric="RGB", compress="deflate", tiled=True, bigtiff="IF_SAFER") as dst:
            for i in range(3):
                dst.write(turn(np.ascontiguousarray(rgb[..., i])), i + 1)
            dst.write_mask(turn(np.full((height, width), 255, np.uint8)))      # 255 = photo, 0 = blank edge
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return grid.a
