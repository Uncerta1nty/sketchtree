"""Stream PGN file(s) into a compact array of explorer events.

One event = "in game g, at position P (ply p), move m was played; the game ended W/D/L".
The output .npz is the ground-truth input for every structure we compare.

  python extract.py data/lichess_db_standard_rated_2013-01.pgn.zst -o data/2013-01.npz
  python extract.py sample.pgn -o data/sample.npz --max-ply 50
"""
import argparse
import os
import time

import chess
import chess.pgn
import chess.polyglot
import numpy as np

from common import RESULT_INDEX, move_code, open_pgn, rating_band, speed_of


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pgns", nargs="+", help=".pgn or .pgn.zst files")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--max-ply", type=int, default=50, help="index only the first N plies of each game")
    ap.add_argument("--max-games", type=int)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    cols = {k: [] for k in ("pos", "code", "ply", "band", "speed", "outcome", "game")}
    n_games = skipped = 0
    t0 = time.time()
    for path in args.pgns:
        with open_pgn(path) as handle:
            while args.max_games is None or n_games < args.max_games:
                game = chess.pgn.read_game(handle)
                if game is None:
                    break
                h = game.headers
                outcome = RESULT_INDEX.get(h.get("Result"))
                if outcome is None:
                    skipped += 1
                    continue
                band = rating_band(h.get("WhiteElo"), h.get("BlackElo"))
                speed = speed_of(h.get("TimeControl"))
                board = game.board()
                for ply, move in enumerate(game.mainline_moves()):
                    if ply >= args.max_ply:
                        break
                    cols["pos"].append(chess.polyglot.zobrist_hash(board))
                    cols["code"].append(move_code(move))
                    cols["ply"].append(ply)
                    cols["band"].append(band)
                    cols["speed"].append(speed)
                    cols["outcome"].append(outcome)
                    cols["game"].append(n_games)
                    board.push(move)
                n_games += 1
                if n_games % 10_000 == 0:
                    print(f"{n_games:,} games, {len(cols['pos']):,} events, {time.time() - t0:.0f}s")

    dtypes = {"pos": np.uint64, "code": np.uint16, "ply": np.uint8, "band": np.uint8,
              "speed": np.uint8, "outcome": np.uint8, "game": np.uint32}
    arrays = {k: np.array(v, dtype=dtypes[k]) for k, v in cols.items()}
    np.savez_compressed(args.out, **arrays)
    print(f"Done: {n_games:,} games ({skipped} unfinished skipped), {len(arrays['pos']):,} events "
          f"in {time.time() - t0:.0f}s -> {args.out}")


if __name__ == "__main__":
    main()
