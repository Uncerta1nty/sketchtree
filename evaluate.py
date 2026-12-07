"""Compare explorer structures at equal memory budgets on explorer-style workloads.

For each query position we ask every structure for the stats of EVERY legal move (that is
what the explorer UI does), and compare against the exact table.

Metrics (per query, then averaged):
  rel_err    mean |est - true| / true over moves that were really played
  top1       did the structure rank the same most-played move first? (what users look at)
  phantoms   legal moves never played but shown with >= 1 game (a visible, embarrassing error)
  missing    moves really played but shown with 0 games
  score_err  |estimated - true| White score in percentage points, for moves with >= 20 games

Tree-consistency corrections (our contribution to test), applied to the sketch estimates:
  none       raw sketch output
  clip       no move can have more games than its parent position
  waterfill  sketch errors are additive and >= 0, so if the children sum to more than the
             parent, subtract the same amount delta from every child (floored at 0) until
             they sum to the parent. This is a projection onto the consistent region.
             Children the structure knows exactly (hybrid heavy hitters) are left untouched.

  python evaluate.py data/2013-01.npz data/q_browse.txt data/q_analysis.txt -o results.csv
"""
import argparse
import csv
import os
import time

import chess
import chess.polyglot
import numpy as np

from common import POS_ONLY, item_key, move_code
from structures import ExactTable, aggregate, build

BUDGETS = [0.003, 0.01, 0.03, 0.1, 0.3]  # fraction of the exact table's size
CONFIGS = [  # (structure, correction)
    ("topk", "none"),
    ("countmin", "none"),
    ("countmin", "clip"),
    ("countmin", "waterfill"),
    ("hybrid", "none"),
    ("hybrid", "waterfill"),
    ("headbloom", "none"),
]


def waterfill(x, total):
    """Largest delta >= 0 with sum(max(x - delta, 0)) == total (if sum(x) > total)."""
    if x.sum() <= total:
        return x
    if total <= 0:
        return np.zeros_like(x)
    s = np.sort(x)[::-1]
    cums = np.cumsum(s)
    k = np.arange(1, len(s) + 1)
    deltas = (cums - total) / k
    valid = s > deltas
    delta = deltas[np.nonzero(valid)[0][-1]]
    return np.maximum(x - max(delta, 0.0), 0.0)


def correct(children, parent, how, fixed=None):
    """children: (m, 3) estimated W/D/L; parent: (3,) estimated position total.
    fixed: (m,) bool, True where the structure knows the estimate is exact (never adjusted)."""
    if how == "none" or len(children) == 0:
        return children
    tot = children.sum(axis=1).astype(float)
    p = float(parent.sum())
    free = np.ones(len(tot), bool) if fixed is None else ~fixed
    new_tot = tot.copy()
    if how == "clip":
        new_tot[free] = np.minimum(tot[free], p)
    elif how == "waterfill":
        room = max(p - tot[~free].sum(), 0.0)  # games left over after the exactly-known moves
        new_tot[free] = waterfill(np.minimum(tot[free], p), room)
    else:
        raise ValueError(how)
    scale = np.divide(new_tot, tot, out=np.zeros_like(tot), where=tot > 0)
    return children * scale[:, None]


def prepare(fens):
    """Per query: the parent key and the keys of all legal moves."""
    queries = []
    for fen in fens:
        board = chess.Board(fen)
        pos = chess.polyglot.zobrist_hash(board)
        codes = [move_code(m) for m in board.legal_moves]
        keys = item_key(np.full(len(codes), pos, dtype=np.uint64), codes)
        queries.append((item_key(np.array([pos], dtype=np.uint64), [POS_ONLY])[0], keys))
    return queries


def batch_query(struct, queries):
    """One vectorized call per structure; returns per-query (parent_est, children_est, exact_mask)."""
    allkeys = np.concatenate([[q[0]] + list(q[1]) for q in queries]).astype(np.uint64)
    est = struct.query(allkeys).astype(float)
    exact = struct.exact_mask(allkeys) if hasattr(struct, "exact_mask") else np.zeros(len(allkeys), bool)
    out, i = [], 0
    for _, keys in queries:
        j = i + 1 + len(keys)
        out.append((est[i], est[i + 1: j], exact[i + 1: j]))
        i = j
    return out


def metrics(truth, est):
    tt, et = truth.sum(axis=1), est.sum(axis=1)
    played = tt > 0
    m = {"phantoms": int(((tt == 0) & (et >= 1)).sum()),
         "missing": int((played & (et < 1)).sum())}
    m["rel_err"] = float(np.mean(np.abs(et[played] - tt[played]) / tt[played])) if played.any() else np.nan
    m["top1"] = float(tt[np.argmax(et)] == tt.max()) if played.any() else np.nan
    big = tt >= 20
    if big.any():
        score = lambda c, t: (c[:, 0] + 0.5 * c[:, 1]) / np.maximum(t, 1e-9) * 100
        m["score_errs"] = list(np.abs(score(est[big], et[big]) - score(truth[big], tt[big])))
    else:
        m["score_errs"] = []
    return m


def summarize(per_query):
    se = [x for m in per_query for x in m["score_errs"]]
    return {
        "rel_err": np.nanmean([m["rel_err"] for m in per_query]),
        "top1": np.nanmean([m["top1"] for m in per_query]),
        "phantoms_per_query": np.mean([m["phantoms"] for m in per_query]),
        "missing_per_query": np.mean([m["missing"] for m in per_query]),
        "score_err_pp": np.mean(se) if se else np.nan,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("events")
    ap.add_argument("workloads", nargs="+", help="FEN files from workload.py")
    ap.add_argument("-o", "--out", default="results.csv")
    args = ap.parse_args()

    events = dict(np.load(args.events))
    items = aggregate(events)
    exact = ExactTable(items)
    print(f"{len(events['pos']):,} events -> {exact.n_move_items:,} move items, "
          f"exact table = {exact.nbytes() / 1e6:.1f} MB")

    rows = []
    for wl_path in args.workloads:
        wl = os.path.splitext(os.path.basename(wl_path))[0]
        queries = prepare(open(wl_path).read().split("\n")[:-1])
        truth = batch_query(exact, queries)
        for frac in BUDGETS:
            budget = int(exact.nbytes() * frac)
            built = {}
            for struct_name, how in CONFIGS:
                if struct_name not in built:
                    t0 = time.perf_counter()
                    built[struct_name] = build(struct_name, items, budget)
                    build_s = time.perf_counter() - t0
                struct = built[struct_name]
                t0 = time.perf_counter()
                est = batch_query(struct, queries)
                q_ms = (time.perf_counter() - t0) * 1000 / len(queries)
                per_q = [metrics(t_children, correct(e_children, e_parent, how, fixed))
                         for (_, t_children, _), (e_parent, e_children, fixed) in zip(truth, est)]
                row = {"workload": wl, "method": struct_name, "correction": how,
                       "budget_frac": frac, "bytes": struct.nbytes(),
                       **{k: round(float(v), 4) for k, v in summarize(per_q).items()},
                       "query_ms": round(q_ms, 3), "build_s": round(build_s, 2)}
                rows.append(row)
                print(f"{wl:12s} {frac:>6.1%} {struct_name:9s} {how:9s} "
                      f"rel_err={row['rel_err']:<8} top1={row['top1']:<6} "
                      f"phantoms={row['phantoms_per_query']:<7} score_err={row['score_err_pp']}")

    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
