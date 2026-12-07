"""Turn results.csv and characterize.py output into paper figures (PDF + PNG).

  python plot.py results.csv --data figures/data --outdir figures
"""
import argparse
import csv
import os
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

METRICS = [("rel_err", "Mean relative count error"), ("top1", "Top-1 move agreement"),
           ("phantoms_per_query", "Phantom moves per query"), ("score_err_pp", "Score error (pp)")]


def read(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def save(fig, outdir, name):
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(outdir, f"{name}.{ext}"), bbox_inches="tight", dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--data", default="figures/data")
    ap.add_argument("--outdir", default="figures")
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)

    rows = read(args.results)
    for wl in sorted({r["workload"] for r in rows}):
        fig, axes = plt.subplots(1, len(METRICS), figsize=(4 * len(METRICS), 3.2))
        series = defaultdict(list)
        for r in rows:
            if r["workload"] == wl:
                series[f"{r['method']}+{r['correction']}"].append(r)
        for ax, (key, label) in zip(axes, METRICS):
            for name, rs in sorted(series.items()):
                rs = sorted(rs, key=lambda r: float(r["bytes"]))
                ax.plot([float(r["bytes"]) / 1e6 for r in rs], [float(r[key]) for r in rs],
                        marker="o", label=name.replace("+none", ""))
            ax.set_xscale("log")
            if key == "rel_err":
                ax.set_yscale("log")
            ax.set_xlabel("Memory (MB)")
            ax.set_title(label)
            ax.grid(alpha=0.3)
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="lower center", ncol=len(labels), fontsize=8,
                   bbox_to_anchor=(0.5, -0.12), frameon=False)
        fig.suptitle(f"Workload: {wl}", y=1.04)
        save(fig, args.outdir, f"tradeoff_{wl}")

    growth = os.path.join(args.data, "growth.csv")
    if os.path.exists(growth):
        g = read(growth)
        fig, ax = plt.subplots(figsize=(4, 3))
        ax.loglog([int(r["games"]) for r in g], [int(r["distinct_items"]) for r in g], marker=".")
        ax.set_xlabel("Games indexed")
        ax.set_ylabel("Distinct (position, move) items")
        ax.grid(alpha=0.3)
        save(fig, args.outdir, "growth")

    by_ply = os.path.join(args.data, "by_ply.csv")
    if os.path.exists(by_ply):
        b = read(by_ply)
        fig, ax = plt.subplots(figsize=(4, 3))
        ax.plot([int(r["ply"]) for r in b], [float(r["singleton_share"]) for r in b])
        ax.set_xlabel("Ply")
        ax.set_ylabel("Share of items seen only once")
        ax.grid(alpha=0.3)
        save(fig, args.outdir, "singletons_by_ply")
    print(f"Figures written to {args.outdir}")


if __name__ == "__main__":
    main()
