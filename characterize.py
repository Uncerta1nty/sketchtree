"""Section 3 of the paper: what does explorer data actually look like?

Writes two CSVs for plotting and prints headline numbers:
  growth.csv   distinct (position, move) items after the first g games  (does it ever flatten?)
  by_ply.csv   per ply: share of events whose item occurs only once     (where the tree goes unique)

  python characterize.py data/2013-01.npz --outdir figures/data
"""
import argparse
import csv
import os

import numpy as np

from common import EXACT_ENTRY_BYTES, item_key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("events")
    ap.add_argument("--outdir", default="figures/data")
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)

    ev = dict(np.load(args.events))
    keys = item_key(ev["pos"], ev["code"])
    uniq, first, inv, cnt = np.unique(keys, return_index=True, return_inverse=True, return_counts=True)
    n_games = int(ev["game"].max()) + 1
    n_pos = len(np.unique(ev["pos"]))

    print(f"games                 {n_games:,}")
    print(f"events (pos, move)    {len(keys):,}")
    print(f"distinct positions    {n_pos:,}")
    print(f"distinct items        {len(uniq):,}  -> exact table {len(uniq) * EXACT_ENTRY_BYTES / 1e6:.1f} MB")
    for lo, hi in ((1, 1), (2, 5), (6, 100), (101, 10**12)):
        sel = (cnt >= lo) & (cnt <= hi)
        print(f"items played {lo}-{hi if hi < 10**12 else 'inf':>4}x: {sel.mean():6.1%} of storage, "
              f"{cnt[sel].sum() / len(keys):6.1%} of events")

    # Growth curve: distinct items vs games seen.
    first_game = ev["game"][first]
    per_game_new = np.bincount(first_game, minlength=n_games)
    cum = np.cumsum(per_game_new)
    steps = np.unique(np.geomspace(1, n_games, 60).astype(int)) - 1
    with open(os.path.join(args.outdir, "growth.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["games", "distinct_items"])
        w.writerows([(int(g) + 1, int(cum[g])) for g in steps])

    # Singleton share per ply.
    single = cnt[inv] == 1
    with open(os.path.join(args.outdir, "by_ply.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ply", "events", "singleton_share"])
        for p in range(int(ev["ply"].max()) + 1):
            sel = ev["ply"] == p
            if sel.any():
                w.writerow([p, int(sel.sum()), round(float(single[sel].mean()), 4)])
    print(f"Wrote growth.csv and by_ply.csv to {args.outdir}")


if __name__ == "__main__":
    main()
