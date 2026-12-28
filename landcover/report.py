"""Area statistics (CSV + printed table) and a colour preview PNG with a legend."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")  # draw to files, no window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from .imageio import GeoInfo
from .settings import ClassInfo


def area_table(label: np.ndarray, classes: list[ClassInfo], geo: GeoInfo) -> pd.DataFrame:
    total = label.size
    counts = np.bincount(label.ravel(), minlength=max([c.id for c in classes] + [0]) + 1)
    rows = [(c.id, c.name, int(counts[c.id])) for c in classes]
    rows.append((0, "unclassified", int(counts[0])))
    df = pd.DataFrame(rows, columns=["class_id", "class_name", "pixels"])
    if geo.pixel_area_m2:
        df["area_m2"] = (df["pixels"] * geo.pixel_area_m2).round(1)
        df["area_ha"] = (df["area_m2"] / 10000).round(3)
    df["percent"] = (df["pixels"] / total * 100).round(2)
    return df


def print_table(df: pd.DataFrame, log=print) -> None:
    has_m2 = "area_m2" in df
    head = f"  {'ID':>3}  {'Class':<14}{'Pixels':>12}" + (f"{'Area m2':>14}{'Hectares':>11}" if has_m2 else "") + f"{'Percent':>10}"
    log("")
    log(head)
    log("  " + "-" * (len(head) - 2))
    for _, r in df.iterrows():
        line = f"  {r.class_id:>3}  {r.class_name:<14}{r.pixels:>12,}"
        if has_m2:
            line += f"{r.area_m2:>14,.1f}{r.area_ha:>11,.3f}"
        log(line + f"{r.percent:>9.2f}%")
    log("")


def save_preview(rgb: np.ndarray, label: np.ndarray, classes: list[ClassInfo], df: pd.DataFrame,
                 path: str, title: str = "") -> None:
    colour_img = np.zeros((*label.shape, 3), np.uint8)
    for c in classes:
        colour_img[label == c.id] = c.rgb
    overlay = rgb.copy()
    m = label > 0
    overlay[m] = (0.45 * rgb[m] + 0.55 * colour_img[m]).astype(np.uint8)

    h, w = label.shape
    fig_w = 18
    fig_h = max(5, fig_w / 3 * h / w + 1.6)
    fig, axes = plt.subplots(1, 3, figsize=(fig_w, fig_h))
    for ax, img, t in zip(axes, [rgb, colour_img, overlay], ["Original image", "Classified map", "Overlay"]):
        ax.imshow(img)
        ax.set_title(t, fontsize=13)
        ax.axis("off")
    pct = dict(zip(df.class_name, df.percent))
    handles = [Patch(facecolor=c.color, edgecolor="black", label=f"{c.id} {c.name} ({pct.get(c.name, 0):.1f}%)")
               for c in classes]
    handles.append(Patch(facecolor="black", edgecolor="black",
                         label=f"0 unclassified ({pct.get('unclassified', 0):.1f}%)"))
    fig.legend(handles=handles, loc="lower center", ncol=min(len(handles), 6), fontsize=12, frameon=False)
    if title:
        fig.suptitle(title, fontsize=14)
    fig.tight_layout(rect=(0, 0.08, 1, 0.95))
    fig.savefig(path, dpi=110)
    plt.close(fig)
