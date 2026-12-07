"""Explorer storage structures under comparison.

Every structure answers  query(keys) -> (n, 3) array of [white wins, draws, black wins]
for 64-bit item keys, and reports nbytes() so we can compare at equal memory.

  ExactTable      ground truth; what Lichess does (every (position, move) stored exactly)
  TopK            keep only the K most-played items exactly; everything else reads as 0
  CountMin        Count-Min sketch whose cells hold a [W, D, L] vector
  Hybrid          exact top-K heavy hitters + Count-Min for the long tail

Both (position, move) items and (position, *) totals are inserted, so the query layer
can enforce tree consistency (see correct_children in evaluate.py).
"""
import numpy as np

from common import EXACT_ENTRY_BYTES, POS_ONLY, item_key, splitmix64


def aggregate(events) -> dict:
    """Group raw events into items. Returns keys (sorted), pos, code, counts (n, 3)."""
    pos, code, outcome = events["pos"], events["code"], events["outcome"]
    # Move items and position-total items, inserted together.
    all_pos = np.concatenate([pos, pos])
    all_code = np.concatenate([code, np.full_like(code, POS_ONLY)])
    all_out = np.concatenate([outcome, outcome])
    keys = item_key(all_pos, all_code)
    uniq, first, inv = np.unique(keys, return_index=True, return_inverse=True)
    counts = np.zeros((len(uniq), 3), dtype=np.uint32)
    for o in range(3):  # bincount is much faster than np.add.at on tens of millions of rows
        counts[:, o] = np.bincount(inv[all_out == o], minlength=len(uniq))
    return {"keys": uniq, "pos": all_pos[first], "code": all_code[first], "counts": counts}


class ExactTable:
    def __init__(self, items):
        self.keys = items["keys"]          # sorted
        self.counts = items["counts"]
        self.is_move = items["code"] != POS_ONLY
        self.n_move_items = int(self.is_move.sum())

    def query(self, keys):
        keys = np.asarray(keys, dtype=np.uint64)
        idx = np.searchsorted(self.keys, keys)
        idx = np.minimum(idx, len(self.keys) - 1)
        hit = self.keys[idx] == keys
        out = np.zeros((len(keys), 3), dtype=np.int64)
        out[hit] = self.counts[idx[hit]]
        return out

    def nbytes(self):
        # Position totals are derivable from move items, so only move items are charged.
        return self.n_move_items * EXACT_ENTRY_BYTES

    def name(self):
        return "exact"


class TopK:
    """Keep the K items with the largest totals; drop the rest (classic 'prune rare lines')."""

    def __init__(self, items, budget_bytes):
        k = max(1, budget_bytes // EXACT_ENTRY_BYTES)
        totals = items["counts"].sum(axis=1)
        keep = np.argsort(-totals, kind="stable")[:k]
        order = np.argsort(items["keys"][keep])
        self.keys = items["keys"][keep][order]
        self.counts = items["counts"][keep][order]
        self.k = len(self.keys)

    query = ExactTable.query

    def nbytes(self):
        return self.k * EXACT_ENTRY_BYTES

    def name(self):
        return "topk"


class CountMin:
    """Count-Min sketch with vector cells. Estimate = cell from the row with the smallest total."""

    def __init__(self, width, depth=4, seed=0):
        self.width, self.depth = int(width), int(depth)
        rng = np.random.default_rng(seed)
        self.seeds = rng.integers(1, 2**63, size=depth, dtype=np.uint64)
        self.table = np.zeros((depth, self.width, 3), dtype=np.uint32)

    @classmethod
    def with_budget(cls, budget_bytes, depth=4, seed=0):
        return cls(max(1, budget_bytes // (depth * 3 * 4)), depth, seed)

    def _cols(self, keys):
        keys = np.asarray(keys, dtype=np.uint64)
        return [(splitmix64(keys ^ s) % np.uint64(self.width)).astype(np.int64) for s in self.seeds]

    def add(self, keys, counts):
        for d, col in enumerate(self._cols(keys)):
            for o in range(3):
                add = np.bincount(col, weights=counts[:, o], minlength=self.width)
                self.table[d, :, o] += add.astype(np.uint32)

    def query(self, keys):
        cells = np.stack([self.table[d][col] for d, col in enumerate(self._cols(keys))])  # (depth, n, 3)
        best = cells.sum(axis=2).argmin(axis=0)
        return cells[best, np.arange(cells.shape[1])].astype(np.int64)

    def nbytes(self):
        return self.table.nbytes

    def name(self):
        return "countmin"


class Hybrid:
    """Exact table for heavy hitters + Count-Min for everything else, splitting one budget."""

    def __init__(self, items, budget_bytes, heavy_fraction=0.5, depth=4):
        self.heavy = TopK(items, int(budget_bytes * heavy_fraction))
        self.cms = CountMin.with_budget(budget_bytes - self.heavy.nbytes(), depth)
        light = ~np.isin(items["keys"], self.heavy.keys)
        self.cms.add(items["keys"][light], items["counts"][light])

    def exact_mask(self, keys):
        """True where the answer comes from the exact heavy-hitter table."""
        keys = np.asarray(keys, dtype=np.uint64)
        idx = np.minimum(np.searchsorted(self.heavy.keys, keys), len(self.heavy.keys) - 1)
        return self.heavy.keys[idx] == keys

    def query(self, keys):
        keys = np.asarray(keys, dtype=np.uint64)
        out = self.cms.query(keys)
        idx = np.minimum(np.searchsorted(self.heavy.keys, keys), len(self.heavy.keys) - 1)
        hit = self.heavy.keys[idx] == keys
        out[hit] = self.heavy.counts[idx[hit]]
        return out

    def nbytes(self):
        return self.heavy.nbytes() + self.cms.nbytes()

    def name(self):
        return "hybrid"


class HeadBloom:
    """Exact top-K head + Bloom filter over the remaining (tail) move items.

    Real data: ~97% of the exact table's entries were played exactly once, so for the tail the
    only useful fact is "this move was played". A Bloom filter stores that in ~1-2 bytes per item
    instead of 22, and its errors are rare false positives (phantoms) rather than missing moves.
    A tail hit is reported as the mean W/D/L vector of tail items (about one game).
    """

    def __init__(self, items, budget_bytes, heavy_fraction=0.5, seed=0):
        self.heavy = TopK(items, int(budget_bytes * heavy_fraction))
        tail = ~np.isin(items["keys"], self.heavy.keys) & (items["code"] != POS_ONLY)
        tail_keys = items["keys"][tail]
        n = max(len(tail_keys), 1)
        self.m = max(8, (budget_bytes - self.heavy.nbytes()) * 8)  # bits
        self.k = max(1, int(round(self.m / n * np.log(2))))
        self.seeds = np.random.default_rng(seed).integers(1, 2**63, size=self.k, dtype=np.uint64)
        self.bits = np.zeros(self.m, dtype=bool)  # 1 byte per bit in RAM; nbytes() counts bits
        for col in self._cols(tail_keys):
            self.bits[col] = True
        self.tail_value = items["counts"][tail].mean(axis=0) if tail.any() else np.ones(3) / 3

    def _cols(self, keys):
        keys = np.asarray(keys, dtype=np.uint64)
        return [(splitmix64(keys ^ s) % np.uint64(self.m)).astype(np.int64) for s in self.seeds]

    exact_mask = Hybrid.exact_mask

    def query(self, keys):
        keys = np.asarray(keys, dtype=np.uint64)
        in_bloom = np.all([self.bits[c] for c in self._cols(keys)], axis=0)
        out = np.zeros((len(keys), 3), dtype=float)
        out[in_bloom] = self.tail_value
        idx = np.minimum(np.searchsorted(self.heavy.keys, keys), len(self.heavy.keys) - 1)
        hit = self.heavy.keys[idx] == keys
        out[hit] = self.heavy.counts[idx[hit]]
        return out

    def nbytes(self):
        return self.heavy.nbytes() + (self.m + 7) // 8

    def name(self):
        return "headbloom"


def build(method, items, budget_bytes):
    if method == "headbloom":
        return HeadBloom(items, budget_bytes)
    if method == "topk":
        return TopK(items, budget_bytes)
    if method == "countmin":
        s = CountMin.with_budget(budget_bytes)
        s.add(items["keys"], items["counts"])
        return s
    if method == "hybrid":
        return Hybrid(items, budget_bytes)
    raise ValueError(method)
