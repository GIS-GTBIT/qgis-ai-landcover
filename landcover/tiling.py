"""Cut a big image into overlapping tiles, and put tile results back together."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Tile:
    row: int     # top pixel row in the full image
    col: int     # left pixel column in the full image
    height: int
    width: int

    @property
    def slices(self):
        return (slice(self.row, self.row + self.height), slice(self.col, self.col + self.width))


def _starts(length: int, size: int, step: int, spacing: str = "legacy") -> list[int]:
    if spacing not in ("legacy", "even"):
        raise ValueError(f"Unsupported tiling.spacing {spacing!r}. Expected legacy or even.")
    if length <= size:
        return [0]
    if spacing == "even":
        span = length - size
        intervals = (span + step - 1) // step
        # Floor the ideal positions independently to avoid accumulating rounding error.
        return [i * span // intervals for i in range(intervals + 1)]
    starts = list(range(0, length - size, step))
    starts.append(length - size)          # last tile touches the edge
    return sorted(set(starts))


def make_tiles(height: int, width: int, tile_size: int = 1024, overlap: int = 128,
               spacing: str = "legacy") -> list[Tile]:
    """Return overlapping windows in row order, with optional balanced spacing."""
    if height <= 0 or width <= 0:
        raise ValueError("Image dimensions must be positive")
    tile_size = max(64, int(tile_size))
    overlap = max(0, min(int(overlap), tile_size // 2))
    step = tile_size - overlap
    rows = _starts(height, tile_size, step, spacing)
    cols = _starts(width, tile_size, step, spacing)
    return [Tile(r, c, min(tile_size, height), min(tile_size, width))
            for r in rows for c in cols]


def paste_max(full: np.ndarray, tile: Tile, values: np.ndarray) -> None:
    """Merge a tile result into the full-size array, keeping the higher value where tiles overlap."""
    region = full[tile.slices]
    np.maximum(region, values, out=region)
