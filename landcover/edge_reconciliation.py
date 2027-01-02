"""Optional confidence reconciliation on overlapping internal tile margins."""
import numpy as np

BAND = 8


def enabled(ai):
    options = ai.get("edge_reconciliation", {})
    if not isinstance(options, dict) or set(options) - {"enabled"}:
        raise ValueError("ai.edge_reconciliation expects a mapping with only enabled")
    flag = options.get("enabled", False)
    if type(flag) is not bool:
        raise ValueError("ai.edge_reconciliation.enabled must be true or false")
    return flag


def _axis(origins, size, length):
    """Find inward strips shared with another window on this axis."""
    margin = np.zeros(length, bool)
    starts = sorted(set(origins))
    limits = {}
    for i, start in enumerate(starts):
        stop = start + size
        left_end = min(start+BAND, starts[i-1]+size) if i else start
        right_start = max(stop-BAND, starts[i+1]) if i+1 < len(starts) else stop
        margin[start:left_end] = True
        margin[right_start:stop] = True
        limits[start] = left_end, right_start
    return margin, limits


def _distance(coords, start, size, limits):
    # A nearly coincident neighbour may cover the opposite margin too.
    # Only count a view that actually extends beyond the side in question.
    left_end, right_start = limits[start]
    return np.where(coords < left_end, coords-start,
                    np.where(coords >= right_start, start+size-1-coords, BAND))


class EdgeEvidence:
    """Store only strip observations. Discard the current tile after all phrases."""

    def __init__(self, tiles, shape, classes):
        h, w = self.shape = shape
        self.rows, self.y_limits = _axis((t.row for t in tiles), tiles[0].height, h)
        self.cols, self.x_limits = _axis((t.col for t in tiles), tiles[0].width, w)
        # Sorted linear offsets let tiles address the same pixel without a dense index.
        self.index = self._indices(0, 0, h, w)
        n = len(self.index)
        self.second = {c.id: np.zeros(n, np.float32) for c in classes}
        self.weight = {c.id: np.zeros(n, np.uint8) for c in classes}
        self.winner = np.zeros(n, np.int32)
        self.conflict = np.zeros(n, bool)

    def _indices(self, row, col, height, width):
        h, w = self.shape
        y = np.arange(max(1, row), min(h-1, row+height))
        x = np.arange(max(1, col), min(w-1, col+width))
        # Avoid allocating an H x W boolean grid even for sparse margins.
        a = y[self.rows[y], None]*w + x
        b = y[~self.rows[y], None]*w + x[self.cols[x]]
        return np.sort(np.concatenate((a.ravel(), b.ravel())))

    def start_tile(self, tile):
        ids = self._indices(tile.row, tile.col, tile.height, tile.width)
        self.pos = np.searchsorted(self.index, ids)
        y, x = divmod(ids, self.shape[1])
        self.local = y-tile.row, x-tile.col
        dy = _distance(y, tile.row, tile.height, self.y_limits)
        dx = _distance(x, tile.col, tile.width, self.x_limits)
        self.proximity = (BAND - np.minimum(dy, dx)).astype(np.uint8)
        self.best = np.zeros(len(ids), np.float32)
        self.label = np.zeros(len(ids), np.int32)

    def observe(self, cid, previous, current):
        """One vote per tile and class, before pasting this tile's maximum."""
        p = self.pos
        s = current[self.local]
        runner = self.second[cid]
        runner[p] = np.maximum(runner[p], np.minimum(previous[self.local], s))
        weights = self.weight[cid]
        weights[p] = np.maximum(weights[p], self.proximity * (s > 0))
        self.label[s > self.best] = cid
        np.maximum(self.best, s, out=self.best)

    def finish_tile(self):
        p = self.pos
        old = self.winner[p]
        self.conflict[p] |= (old > 0) & (self.label > 0) & (old != self.label)
        self.winner[p] = np.maximum(old, self.label)

    def support(self, cid, projected):
        # Full-image phrases can veto a discount but never count as a tile vote.
        supported = projected.flat[self.index] > 0
        self.weight[cid][supported & (self.second[cid] == 0)] = 0

    def apply(self, scores):
        import cv2
        stats = dict(strip_pixels=len(self.index), conflict_pixels=int(self.conflict.sum()),
                     agreement=0, increased=0, reduced=0, regions=0, classes={})
        for cid, layer in scores.items():
            m = layer.flat[self.index]
            q = self.second[cid]
            w = self.weight[cid].astype(np.float32) / BAND
            agree = q > 0
            delta = np.where(agree, .1*w*q*(1-m), -.1*w*m*(1-m))
            updated = np.clip(m + delta, 0, 1)
            layer.flat[self.index] = updated
            changed = updated != m
            regions = 0
            if changed.any():
                mask = np.zeros(self.shape, np.uint8)
                mask.flat[self.index[changed]] = 1
                regions = cv2.connectedComponents(mask, connectivity=4)[0] - 1
                del mask
            counts = dict(agreement=int(agree.sum()), increased=int((updated > m).sum()),
                          reduced=int((updated < m).sum()), regions=regions)
            for key, value in counts.items():
                stats[key] += value
            stats["classes"][cid] = dict(**counts, net_delta=float((updated-m).sum()),
                                         max_abs_delta=float(np.max(abs(updated-m), initial=0)))
        return stats
