"""Generate query workloads (lists of FENs) that mimic how people use an opening explorer.

  browse    A user clicks through the explorer from the start position, usually following
            popular moves. Random walk that picks each move in proportion to how often it was
            played and stops with probability --p-stop at each step. Hits the HEAD of the tree.
  analysis  A user analyses one of their own games and the explorer panel shows stats for
            every position. Uniform random (game, ply). Hits the long TAIL of the tree.

  python workload.py data/2013-01.npz --kind browse   -n 2000 -o data/q_browse.txt
  python workload.py data/2013-01.npz --kind analysis -n 2000 -o data/q_analysis.txt
"""
import argparse
import os

import chess
import chess.polyglot
import numpy as np

from common import item_key, move_code
from structures import ExactTable, aggregate


def decode_move(code: int) -> chess.Move:
    promo, rem = divmod(int(code), 4096)
    return chess.Move(rem // 64, rem % 64, promotion=promo or None)


def browse(events, exact, n, p_stop, max_ply, rng):
    out = []
    while len(out) < n:
        board = chess.Board()
        while len(out) < n and board.ply() < max_ply:
            out.append(board.fen())
            moves = list(board.legal_moves)
            pos = chess.polyglot.zobrist_hash(board)
            counts = exact.query(item_key(np.full(len(moves), pos, dtype=np.uint64),
                                          [move_code(m) for m in moves])).sum(axis=1)
            if counts.sum() == 0 or rng.random() < p_stop:
                break
            board.push(moves[rng.choice(len(moves), p=counts / counts.sum())])
    return out


def analysis(events, n, rng):
    game, ply, code = events["game"], events["ply"], events["code"]
    starts = np.searchsorted(game, np.unique(game))  # events are stored game by game, ply order
    ends = np.append(starts[1:], len(game))
    out = []
    for g in rng.integers(0, len(starts), size=n):
        lo, hi = starts[g], ends[g]
        stop = rng.integers(lo, hi)  # query the position before event `stop`
        board = chess.Board()
        for c in code[lo:stop]:
            board.push(decode_move(c))
        assert board.ply() == ply[stop]
        out.append(board.fen())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("events")
    ap.add_argument("--kind", choices=["browse", "analysis"], required=True)
    ap.add_argument("-n", type=int, default=2000)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--p-stop", type=float, default=0.15)
    ap.add_argument("--max-ply", type=int, default=50)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    rng = np.random.default_rng(args.seed)
    events = dict(np.load(args.events))
    if args.kind == "browse":
        fens = browse(events, ExactTable(aggregate(events)), args.n, args.p_stop, args.max_ply, rng)
    else:
        fens = analysis(events, args.n, rng)
    with open(args.out, "w") as f:
        f.write("\n".join(fens) + "\n")
    print(f"Wrote {len(fens)} {args.kind} queries to {args.out}")


if __name__ == "__main__":
    main()
