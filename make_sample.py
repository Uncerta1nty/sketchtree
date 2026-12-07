"""Synthetic games with a realistic SHAPE (popular openings, then a long unique tail), so the
whole pipeline can be tested without downloading anything. Never report these numbers.

At each position, legal moves get a fixed pseudo-random 'popularity order' (same order in
every game) and the move is drawn with a geometric distribution over that order. Early
plies therefore repeat across games (opening theory) and later plies diverge (the tail).

  python make_sample.py sample.pgn --games 3000
"""
import argparse
import hashlib
import os
import random

import chess
import chess.pgn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--games", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--p", type=float, default=0.45, help="geometric parameter; higher = more theory")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    rng = random.Random(args.seed)
    results = ["1-0", "1/2-1/2", "0-1"]
    with open(args.out, "w", encoding="utf-8") as f:
        for i in range(args.games):
            board = chess.Board()
            while not board.is_game_over() and board.ply() < 80:
                fen = board.board_fen()
                moves = sorted(board.legal_moves,
                               key=lambda m: hashlib.md5((fen + m.uci()).encode()).digest())
                idx = 0
                while idx < len(moves) - 1 and rng.random() > args.p:
                    idx += 1
                board.push(moves[idx])
            game = chess.pgn.Game.from_board(board)
            game.headers["Result"] = rng.choices(results, weights=[0.48, 0.05, 0.47])[0]
            game.headers["WhiteElo"] = str(rng.randint(800, 2600))
            game.headers["BlackElo"] = str(rng.randint(800, 2600))
            game.headers["TimeControl"] = rng.choice(["60+0", "180+0", "300+3", "600+0", "1800+0"])
            print(game, file=f, end="\n\n")
    print(f"Wrote {args.games} games to {args.out}")


if __name__ == "__main__":
    main()
