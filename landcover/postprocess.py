"""Clean class masks, merge them into one map, and save as GeoTIFF + GeoPackage polygons."""
from __future__ import annotations

import cv2
import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from shapely import make_valid
from shapely.geometry import shape
from shapely.ops import unary_union

from .imageio import GeoInfo
from .settings import ClassInfo


def min_pixels(cls: ClassInfo, geo: GeoInfo) -> int:
    """Minimum blob size in pixels for this class (uses m2 when the pixel size is known)."""
    if cls.min_area_m2 is not None and geo.pixel_area_m2:
        return max(1, int(round(cls.min_area_m2 / geo.pixel_area_m2)))
    return max(0, cls.min_area_px)


def remove_small(mask: np.ndarray, min_px: int, connectivity: int = 8) -> np.ndarray:
    if min_px <= 1 or not mask.any():
        return mask
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=connectivity)
    keep = stats[:, cv2.CC_STAT_AREA] >= min_px
    keep[0] = False
    return keep[labels]


def clean_scores(scores: dict[int, np.ndarray], classes: list[ClassInfo], geo: GeoInfo,
                 kernel: int = 3, log=print) -> dict[int, np.ndarray]:
    """Smooth each class (opening removes specks, closing fills small gaps), drop tiny blobs."""
    out = {}
    for cls in classes:
        kk = cls.morph_kernel if cls.morph_kernel is not None else kernel
        k = np.ones((kk, kk), np.uint8) if kk and kk > 1 else None
        s = scores[cls.id]
        m = (s > 0).astype(np.uint8)
        if k is not None:
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
            m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k)
        m = remove_small(m.astype(bool), min_pixels(cls, geo))
        # pixels added by closing get the neighbourhood's best score
        filled = cv2.dilate(s, np.ones((5, 5), np.uint8)) if k is not None else s
        out[cls.id] = np.where(m, np.where(s > 0, s, filled * 0.99), 0).astype(np.float32)
    return out


def merge(scores: dict[int, np.ndarray], classes: list[ClassInfo]) -> np.ndarray:
    """Overlap rule: each pixel goes to the class with the HIGHEST confidence. 0 = unclassified."""
    ids = [c.id for c in classes]
    stack = np.stack([scores[i] for i in ids], axis=0)
    best = np.argmax(stack, axis=0)
    label = np.asarray(ids, dtype=np.uint8)[best]
    label[stack.max(axis=0) <= 0] = 0
    return label


def drop_small_pieces(label: np.ndarray, classes: list[ClassInfo], geo: GeoInfo) -> np.ndarray:
    """Merging can cut a class into new tiny pieces, so check every class once more: pieces smaller
    than the class minimum become 0 (unclassified). Pixels that touch only at a corner count as
    separate pieces (4-connectivity), the same as in vectorise()."""
    out = label.copy()
    for cls in classes:
        mask = label == cls.id
        out[mask & ~remove_small(mask, min_pixels(cls, geo), connectivity=4)] = 0
    return out


def write_raster(label: np.ndarray, geo: GeoInfo, classes: list[ClassInfo], path: str) -> None:
    profile = dict(driver="GTiff", height=label.shape[0], width=label.shape[1], count=1,
                   dtype="uint8", transform=geo.transform, nodata=None, compress="deflate")
    if geo.crs is not None:
        profile["crs"] = geo.crs
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(label, 1)
        dst.write_colormap(1, {0: (0, 0, 0, 0), **{c.id: (*c.rgb, 255) for c in classes}})
        dst.update_tags(1, **{f"class_{c.id}": c.name for c in classes}, class_0="unclassified")
        dst.set_band_description(1, "land cover class")


def repair(geom):
    """Safety step: fix a shape that is not valid (e.g. it crosses itself). Keeps only areas."""
    if geom.is_valid:
        return geom
    fixed = make_valid(geom)
    parts = [g for g in getattr(fixed, "geoms", [fixed]) if g.geom_type in ("Polygon", "MultiPolygon")]
    return unary_union(parts)


def vectorise(label: np.ndarray, geo: GeoInfo, classes: list[ClassInfo], path: str) -> gpd.GeoDataFrame:
    names = {c.id: c.name for c in classes}
    colours = {c.id: c.color for c in classes}
    recs = []
    # connectivity=4: pieces that touch only at a corner become separate polygons
    # (joined into one, they would make an invalid shape)
    for geom, val in shapes(label, mask=label > 0, transform=geo.transform, connectivity=4):
        recs.append({"class_id": int(val), "class_name": names.get(int(val), "?"),
                     "color": colours.get(int(val), "#000000"), "geometry": repair(shape(geom))})
    gdf = gpd.GeoDataFrame(recs, geometry="geometry", crs=geo.crs) if recs else \
        gpd.GeoDataFrame({"class_id": [], "class_name": [], "color": []}, geometry=[], crs=geo.crs)

    if geo.crs is not None and geo.crs.is_geographic and len(gdf):
        area = gdf.to_crs(gdf.estimate_utm_crs()).area
    elif geo.crs is not None and len(gdf):
        unit = geo.crs.linear_units_factor[1] if geo.crs.linear_units_factor else 1.0
        area = gdf.area * unit * unit
    else:
        area = gdf.area   # pixel coords -> pixels; --pixel-size coords -> m2
    col = "area_m2" if geo.area_unit == "m2" else "area_px"
    gdf[col] = area.round(2) if len(gdf) else []
    gdf.to_file(path, layer="landcover", driver="GPKG")
    return gdf
