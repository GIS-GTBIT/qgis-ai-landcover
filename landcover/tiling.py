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


def _starts(length: int, size: int, step: int) -> list[int]:
    if length <= size:
        return [0]
    starts = list(range(0, length - size, step))
    starts.append(length - size)          # last tile touches the edge
    return sorted(set(starts))


def make_tiles(height: int, width: int, tile_size: int = 1024, overlap: int = 128) -> list[Tile]:
    tile_size = max(64, int(tile_size))
    overlap = max(0, min(int(overlap), tile_size // 2))
    step = tile_size - overlap
    tiles = []
    for r in _starts(height, tile_size, step):
        for c in _starts(width, tile_size, step):
            tiles.append(Tile(r, c, min(tile_size, height - r), min(tile_size, width - c)))
    return tiles


def paste_max(full: np.ndarray, tile: Tile, values: np.ndarray) -> None:
    """Merge a tile result into the full-size array, keeping the higher value where tiles overlap."""
    region = full[tile.slices]
    np.maximum(region, values, out=region)
