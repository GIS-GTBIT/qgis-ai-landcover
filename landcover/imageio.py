"""Read the input image and figure out its georeference (real-world location), if any."""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import rasterio
from affine import Affine
from rasterio.errors import NotGeoreferencedWarning


@dataclass
class GeoInfo:
    crs: object | None          # rasterio CRS or None
    transform: Affine           # pixel -> map coordinates
    georeferenced: bool         # True = real CRS from the file
    pixel_area_m2: float | None # area of one pixel in m2 (None = unknown)
    area_unit: str              # "m2" or "px"
    note: str


def _pixel_area_geographic(src) -> float:
    """Approximate pixel area (m2) for a lat/lon image, measured in a local UTM projection."""
    import geopandas as gpd
    from shapely.geometry import box
    b = src.bounds
    gs = gpd.GeoSeries([box(b.left, b.bottom, b.right, b.top)], crs=src.crs)
    utm = gs.estimate_utm_crs()
    return float(gs.to_crs(utm).area.iloc[0]) / (src.width * src.height)


def read_image(path: str, pixel_size: float | None = None):
    """Return (rgb uint8 array HxWx3, GeoInfo)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with rasterio.open(path) as src:
            data = src.read()
            if data.shape[0] >= 3:
                rgb = np.transpose(data[:3], (1, 2, 0))
            else:  # single band -> grey RGB
                rgb = np.repeat(np.transpose(data[:1], (1, 2, 0)), 3, axis=2)
            if rgb.dtype != np.uint8:  # e.g. 16-bit GeoTIFF -> stretch to 0..255
                lo, hi = np.percentile(rgb[rgb > 0], (1, 99)) if (rgb > 0).any() else (0, 1)
                rgb = np.clip((rgb.astype(np.float32) - lo) / max(hi - lo, 1e-6) * 255, 0, 255)
            rgb = np.ascontiguousarray(rgb.astype(np.uint8))

            if src.crs is not None and src.transform != Affine.identity():
                crs = src.crs
                if crs.is_geographic:
                    px_area = _pixel_area_geographic(src)
                else:
                    unit = crs.linear_units_factor[1] if crs.linear_units_factor else 1.0
                    px_area = abs(src.transform.a * src.transform.e) * unit * unit
                return rgb, GeoInfo(crs, src.transform, True, px_area, "m2",
                                    f"Georeferenced image ({crs.to_string()}); areas in square metres.")

    h = rgb.shape[0]
    if pixel_size:
        # Fake "local" coordinates in metres: top-left = (0, 0), y goes down as negative numbers
        t = Affine(pixel_size, 0, 0, 0, -pixel_size, 0)
        return rgb, GeoInfo(None, t, False, pixel_size * pixel_size, "m2",
                            f"No georeference; using --pixel-size {pixel_size} m -> APPROXIMATE areas in m2.")
    t = Affine(1, 0, 0, 0, -1, 0)   # pixel coordinates (y negative so QGIS shows it upright)
    return rgb, GeoInfo(None, t, False, None, "px",
                        "No georeference; outputs are in PIXEL coordinates and areas in pixels.")
