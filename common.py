"""Shared helpers: PGN reading, move/position keys, hashing, Lichess speed & rating bands."""
import io

import chess
import numpy as np

# Lichess explorer rating bands (lower bounds on the average rating of the two players).
RATING_BANDS = [0, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500]
SPEEDS = ["ultraBullet", "bullet", "blitz", "rapid", "classical", "correspondence"]

# Pseudo move code meaning "the position itself" (total over all moves played from it).
POS_ONLY = np.uint16(0xFFFF)

# Bytes per entry in a plain exact table: 8 (position hash) + 2 (move) + 3 x 4 (W/D/L counts).
EXACT_ENTRY_BYTES = 22

_GOLDEN = np.uint64(0x9E3779B97F4A7C15)
_M1 = np.uint64(0xBF58476D1CE4E5B9)
_M2 = np.uint64(0x94D049BB133111EB)


def open_pgn(path: str):
    if path.endswith(".zst"):
        import zstandard

        stream = zstandard.ZstdDecompressor().stream_reader(open(path, "rb"))
        return io.TextIOWrapper(stream, encoding="utf-8", errors="replace")
    return open(path, encoding="utf-8", errors="replace")


def move_code(move: chess.Move) -> int:
    """Pack a move into 16 bits: from (6) + to (6) + promotion piece (0..5)."""
    return move.from_square * 64 + move.to_square + (move.promotion or 0) * 4096


def splitmix64(x: np.ndarray) -> np.ndarray:
    """Vectorized 64-bit mixer (uint64 arithmetic wraps, which is what we want)."""
    with np.errstate(over="ignore"):
        z = np.asarray(x, dtype=np.uint64) + _GOLDEN
        z = (z ^ (z >> np.uint64(30))) * _M1
        z = (z ^ (z >> np.uint64(27))) * _M2
        return z ^ (z >> np.uint64(31))


def item_key(pos_hash, code) -> np.ndarray:
    """64-bit key for a (position, move) item. code == POS_ONLY gives the position-total key."""
    pos = np.asarray(pos_hash, dtype=np.uint64)
    c = np.asarray(code, dtype=np.uint64)
    with np.errstate(over="ignore"):
        return splitmix64(pos ^ (c * _GOLDEN))


def rating_band(white_elo, black_elo) -> int:
    try:
        avg = (int(white_elo) + int(black_elo)) / 2
    except (TypeError, ValueError):
        return 0
    return max(i for i, lo in enumerate(RATING_BANDS) if avg >= lo)


def speed_of(time_control: str) -> int:
    """Lichess speed rule: estimated duration = base + 40 * increment (seconds)."""
    if not time_control or time_control == "-":
        return SPEEDS.index("correspondence")
    try:
        base, inc = (int(x) for x in time_control.split("+"))
    except ValueError:
        return SPEEDS.index("correspondence")
    est = base + 40 * inc
    for limit, name in ((29, "ultraBullet"), (179, "bullet"), (479, "blitz"), (1499, "rapid")):
        if est <= limit:
            return SPEEDS.index(name)
    return SPEEDS.index("classical")


RESULT_INDEX = {"1-0": 0, "1/2-1/2": 1, "0-1": 2}  # columns: white wins, draws, black wins
