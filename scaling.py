"""E4 scaling: index 1, 2, 4, 6 months of games, hold structure memory FIXED, and watch accuracy.

The exact table grows with every game. A structure of fixed size cannot, so the question is how
fast each structure degrades as the data grows. Queries are regenerated from the cumulative data
at each step (the explorer always serves the data it has indexed).

  python scaling.py data/2013-01.npz data/2013-02.npz ... data/2013-06.npz --steps 1 2 4 6 -o scaling.csv
"""
import argparse
import csv
import time

import numpy as np
import zstandard

from common import POS_ONLY
from evaluate import batch_query, correct, metrics, prepare, summarize
from structures import ExactTable, aggregate, build
from workload import analysis, browse

METHODS = [("topk", "none"), ("hybrid", "waterfill"), ("headbloom", "none")]


def load_months(paths):
    """Concatenate monthly event files, renumbering games so ids stay unique and ordered."""
    parts, offset = [], 0
    for p in paths:
        ev = dict(np.load(p))
        ev["game"] = ev["game"].astype(np.uint32) + np.uint32(offset)
        offset = int(ev["game"].max()) + 1
        parts.append(ev)
    return {k: np.concatenate([e[k] for e in parts]) for k in parts[0]}


def compressed_exact_bytes(items, level=9):
    """Fair exact baseline: move table sorted by (position, move), delta-coded, zstd-compressed."""
    mv = items["code"] != POS_ONLY
    order = np.lexsort((items["code"][mv], items["pos"][mv]))
    pos = items["pos"][mv][order]
    raw = (np.diff(pos, prepend=np.uint64(0)).tobytes() + items["code"][mv][order].tobytes()
           + items["counts"][mv][order].astype(np.uint32).tobytes())
    return len(zstandard.ZstdCompressor(level=level, threads=-1).compress(raw))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("months", nargs="+", help="monthly .npz files in time order")
    ap.add_argument("--steps", type=int, nargs="+", default=[1, 2, 4, 6], help="cumulative months")
    ap.add_argument("--budgets-mb", type=float, nargs="+", default=[1, 3, 10, 30])
    ap.add_argument("-n", type=int, default=1000, help="queries per workload per step")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("-o", "--out", default="scaling.csv")
    args = ap.parse_args()

    rows = []
    for k in args.steps:
        t0 = time.time()
        events = load_months(args.months[:k])
        items = aggregate(events)
        exact = ExactTable(items)
        moves = items["code"] != POS_ONLY
        singles = float((items["counts"][moves].sum(axis=1) == 1).mean())
        zbytes = compressed_exact_bytes(items)
        base = {"months": k, "games": int(events["game"].max()) + 1, "events": len(events["pos"]),
                "move_items": exact.n_move_items, "singleton_share": round(singles, 4),
                "exact_mb": round(exact.nbytes() / 1e6, 2), "exact_zstd_mb": round(zbytes / 1e6, 2)}
        print(f"[{k} months] {base}  ({time.time() - t0:.0f}s)")

        rng = np.random.default_rng(args.seed)
        workloads = {"browse": browse(events, exact, args.n, 0.15, 50, rng),
                     "analysis": analysis(events, args.n, rng)}
        for wl, fens in workloads.items():
            queries = prepare(fens)
            truth = batch_query(exact, queries)
            for mb in args.budgets_mb:
                budget = int(mb * 1e6)
                for method, how in METHODS:
                    struct = build(method, items, budget)
                    est = batch_query(struct, queries)
                    per_q = [metrics(tc, correct(ec, ep, how, fx))
                             for (_, tc, _), (ep, ec, fx) in zip(truth, est)]
                    s = summarize(per_q)
                    row = {**base, "workload": wl, "budget_mb": mb, "method": method, "correction": how,
                           **{key: round(float(v), 4) for key, v in s.items()}}
                    rows.append(row)
                    print(f"  {wl:8s} {mb:>5}MB {method:9s} top1={row['top1']:<7} "
                          f"missing={row['missing_per_query']:<7} phantoms={row['phantoms_per_query']}")
        del events, items, exact
        with open(args.out, "w", newline="") as f:  # rewrite after each step so partial runs are kept
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
