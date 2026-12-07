"""Figures for E4 (scaling at fixed memory) from scaling.csv.

  python plot_scaling.py scaling.csv --outdir figures
"""
import argparse
import csv
import os
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

LABEL = {"topk": "Top-K", "hybrid": "Hybrid + waterfill", "headbloom": "HeadBloom"}


def save(fig, outdir, name):
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(outdir, f"{name}.{ext}"), bbox_inches="tight", dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scaling")
    ap.add_argument("--outdir", default="figures")
    args = ap.parse_args()
    rows = list(csv.DictReader(open(args.scaling)))
    os.makedirs(args.outdir, exist_ok=True)
    budgets = sorted({float(r["budget_mb"]) for r in rows})

    # Exact storage growth.
    seen = {}
    for r in rows:
        seen[int(r["games"])] = (float(r["exact_mb"]), float(r["exact_zstd_mb"]))
    g = sorted(seen)
    fig, ax = plt.subplots(figsize=(4, 3))
    ax.plot([x / 1e3 for x in g], [seen[x][0] for x in g], marker="o", label="exact, 22 B/entry")
    ax.plot([x / 1e3 for x in g], [seen[x][1] for x in g], marker="o", label="exact, delta + zstd")
    for b in budgets:
        ax.axhline(b, color="gray", lw=0.6, ls=":")
    ax.set_xlabel("Games indexed (thousands)")
    ax.set_ylabel("MB")
    ax.legend(fontsize=7)
    ax.grid(alpha=0.3)
    save(fig, args.outdir, "scaling_exact_size")

    # Accuracy at fixed memory as data grows.
    for wl in ("browse", "analysis"):
        for metric, ylabel in (("top1", "Top-1 move agreement"), ("phantoms_per_query", "Phantom moves / query")):
            fig, axes = plt.subplots(1, len(budgets), figsize=(3.2 * len(budgets), 2.8), sharey=True)
            for ax, b in zip(axes, budgets):
                series = defaultdict(list)
                for r in rows:
                    if r["workload"] == wl and float(r["budget_mb"]) == b:
                        series[r["method"]].append((int(r["games"]), float(r[metric])))
                for m, pts in series.items():
                    pts.sort()
                    ax.plot([p[0] / 1e3 for p in pts], [p[1] for p in pts], marker="o", label=LABEL.get(m, m))
                ax.set_title(f"{b:g} MB")
                ax.set_xlabel("Games (thousands)")
                ax.grid(alpha=0.3)
            axes[0].set_ylabel(ylabel)
            h, lab = axes[0].get_legend_handles_labels()
            fig.legend(h, lab, loc="lower center", ncol=len(lab), fontsize=8,
                       bbox_to_anchor=(0.5, -0.12), frameon=False)
            fig.suptitle(f"{wl} workload, fixed memory", y=1.04)
            save(fig, args.outdir, f"scaling_{wl}_{metric}")
    # Collapse plot: accuracy vs memory per indexed entry, across every (months, budget) run.
    # If the points from different data sizes fall on one curve, memory per entry is what matters.
    markers = {1: "o", 2: "s", 4: "^", 6: "D"}
    for wl in ("browse", "analysis"):
        fig, axes = plt.subplots(1, 2, figsize=(8, 3))
        for ax, (metric, ylabel) in zip(axes, (("top1", "Top-1 move agreement"),
                                               ("phantoms_per_query", "Phantom moves / query"))):
            for m in LABEL:
                pts = sorted((float(r["budget_mb"]) * 8e6 / int(r["move_items"]), float(r[metric]), int(r["months"]))
                             for r in rows if r["workload"] == wl and r["method"] == m)
                line, = ax.plot([p[0] for p in pts], [p[1] for p in pts], lw=0.8, alpha=0.6, label=LABEL[m])
                for x, y, k in pts:
                    ax.scatter(x, y, marker=markers.get(k, "o"), color=line.get_color(), s=18)
            zstd_bits = [float(r["exact_zstd_mb"]) * 8e6 / int(r["move_items"]) for r in rows]
            ax.axvline(sum(zstd_bits) / len(zstd_bits), color="gray", ls="--", lw=0.8)
            ax.set_xscale("log")
            ax.set_xlabel("Bits per indexed (position, move) entry")
            ax.set_ylabel(ylabel)
            ax.grid(alpha=0.3)
        axes[1].text(0.98, 0.95, "dashed: exact, delta+zstd\nmarkers: 1/2/4/6 months (o s ^ D)",
                     transform=axes[1].transAxes, ha="right", va="top", fontsize=7)
        h, lab = axes[0].get_legend_handles_labels()
        fig.legend(h, lab, loc="lower center", ncol=len(lab), fontsize=8, bbox_to_anchor=(0.5, -0.16), frameon=False)
        fig.suptitle(f"{wl} workload: all data sizes and budgets", y=1.03)
        save(fig, args.outdir, f"bits_per_entry_{wl}")
    print(f"Figures written to {args.outdir}")


if __name__ == "__main__":
    main()
