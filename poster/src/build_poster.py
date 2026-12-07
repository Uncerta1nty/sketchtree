"""Builds the black-and-white SketchTree poster artboard (Main.dc.html) with data-driven inline SVG."""
import csv
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = sys.argv[1]  # poster root (holds project/)
SRC = sys.argv[2]   # opening-sketch project folder (CSVs and data)
os.makedirs(os.path.join(ROOT, "project"), exist_ok=True)

INK, MUTED, GRID, GRAY, BLUE = "#111111", "#5f5f5f", "#e4e4e4", "#8a8a8a", "#1757ac"
FONT = "Inter, system-ui, sans-serif"
W = 1392

# ---------- data ----------
sc = list(csv.DictReader(open(os.path.join(SRC, "scaling.csv"))))


def series(method, metric):
    return sorted((float(r["budget_mb"]) * 8e6 / int(r["move_items"]), float(r[metric]))
                  for r in sc if r["workload"] == "browse" and r["method"] == method)


# ---------- chart helpers ----------
def text(x, y, s, size=26, anchor="start", fill=MUTED, weight=400):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-family="{FONT}" fill="{fill}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{s}</text>')


STYLES = {
    "headbloom": dict(color=BLUE, width=6, dash=None, marker="circle"),
    "topk": dict(color=INK, width=4, dash="16 10", marker="square"),
    "hybrid": dict(color=GRAY, width=4, dash="2 11", marker="triangle"),
}


def marker(kind, x, y, color):
    if kind == "circle":
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="10" fill="{color}" stroke="#ffffff" stroke-width="3"></circle>'
    if kind == "square":
        return (f'<rect x="{x - 9:.1f}" y="{y - 9:.1f}" width="18" height="18" fill="#ffffff" '
                f'stroke="{color}" stroke-width="4"></rect>')
    return (f'<path d="M {x:.1f} {y - 12:.1f} L {x + 11:.1f} {y + 8:.1f} L {x - 11:.1f} {y + 8:.1f} Z" '
            f'fill="{color}" stroke="#ffffff" stroke-width="2"></path>')


def styled_line(pts, style):
    s = STYLES[style]
    d = " ".join(f"{'M' if i == 0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y) in enumerate(pts))
    dash = f' stroke-dasharray="{s["dash"]}"' if s["dash"] else ""
    path = (f'<path d="{d}" fill="none" stroke="{s["color"]}" stroke-width="{s["width"]}"{dash} '
            f'stroke-linejoin="round" stroke-linecap="round"></path>')
    return path + "".join(marker(s["marker"], x, y, s["color"]) for x, y in pts)


def legend_sample(style):
    s = STYLES[style]
    dash = f' stroke-dasharray="{s["dash"]}"' if s["dash"] else ""
    return (f'<svg aria-hidden="true" width="76" height="26" viewBox="0 0 76 26"><path d="M 4 13 L 72 13" fill="none" '
            f'stroke="{s["color"]}" stroke-width="{s["width"]}"{dash} stroke-linecap="round"></path>'
            f'{marker(s["marker"], 38, 13, s["color"])}</svg>')


def log_chart(w, h, ylo, yhi, yticks, yfmt, lines, labels, ref_label, aria, ref_top=False):
    L, R, T, B = 100, 210, 24, 74
    x0, x1, y0, y1 = L, w - R, T, h - B
    lo, hi = 0.2, 80.0
    fx = lambda v: x0 + (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo)) * (x1 - x0)
    fy = lambda v: y1 - (v - ylo) / (yhi - ylo) * (y1 - y0)
    out = [f'<svg role="img" aria-label="{aria}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="display: block">']
    for t in yticks:
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{fy(t):.1f}" y2="{fy(t):.1f}" stroke="{GRID}" stroke-width="1.5"></line>')
        out.append(text(x0 - 14, fy(t) + 9, yfmt(t), anchor="end"))
    for t in (0.25, 0.5, 1, 2, 4, 8, 16, 32, 64):
        out.append(f'<line x1="{fx(t):.1f}" x2="{fx(t):.1f}" y1="{y1}" y2="{y1 + 10}" stroke="{INK}" stroke-width="2"></line>')
        out.append(text(fx(t), y1 + 40, f"{t:g}", anchor="middle"))
    out.append(f'<line x1="{x0}" x2="{x1}" y1="{y1}" y2="{y1}" stroke="{INK}" stroke-width="2.5"></line>')
    out.append(text((x0 + x1) / 2, h - 4, "Memory per stored entry (bits, log scale)", anchor="middle"))
    xr = fx(62.6)
    out.append(f'<line x1="{xr:.1f}" x2="{xr:.1f}" y1="{y0}" y2="{y1}" stroke="#9a9a9a" stroke-width="2.5" stroke-dasharray="4 8" stroke-linecap="round"></line>')
    out.append(text(xr - 12, (y0 + 26) if ref_top else (y1 - 16), ref_label, size=24, anchor="end"))
    for pts, style in lines:
        out.append(styled_line([(fx(x), fy(y)) for x, y in pts], style))
    for (x, y, s, anchor, dx, dy) in labels:
        out.append(text(fx(x) + dx, fy(y) + dy, s, size=28, anchor=anchor, fill=INK, weight=700))
    out.append("</svg>")
    return "".join(out)


chart_top1 = log_chart(
    W, 530, 0.6, 1.0, (0.6, 0.7, 0.8, 0.9, 1.0), lambda t: f"{int(round(t * 100))}%",
    [(series("hybrid", "top1"), "hybrid"), (series("topk", "top1"), "topk"), (series("headbloom", "top1"), "headbloom")],
    [(54.3, 1.0, "HeadBloom", "start", 22, 10), (54.3, 0.833, "Top-K", "start", 22, -4),
     (54.3, 0.806, "Hybrid", "start", 22, 30)],
    "≈63 bits: exact, compressed",
    "Top move right versus memory per entry, browsing users. HeadBloom rises from 68 percent at under 1 bit to 87 percent at 12 bits, 96 percent at 18 bits and 100 percent at 54 bits. Top-K stays between 70 and 83 percent; the hybrid sketch between 67 and 81 percent.")
chart_phantom = log_chart(
    W, 460, 0, 14, (0, 4, 8, 12), lambda t: f"{t:g}",
    [(series("hybrid", "phantoms_per_query"), "hybrid"), (series("topk", "phantoms_per_query"), "topk"),
     (series("headbloom", "phantoms_per_query"), "headbloom")],
    [(54.3, 1.69, "Hybrid", "start", 22, 10), (0.22, 0.0, "Top-K: always 0, but hides real moves", "start", 0, -18),
     (12.5, 2.0, "HeadBloom", "start", 8, 0)],
    "≈63 bits: exact, compressed",
    "Phantom moves per query versus memory per entry, browsing users. HeadBloom falls from about 13 at under 1 bit to 0.7 at 12 bits and 0.2 at 18 bits. The hybrid sketch still shows 4 to 5 at 12 to 27 bits. Top-K never shows phantoms.", ref_top=True)

# ---------- opening tree (real games) ----------
# ---------- storage by play count (real data) ----------
def storage_bars():
    ev = np.load(os.path.join(SRC, "data", "2013-01.npz"))
    pairs = np.stack([ev["pos"], ev["code"].astype(np.uint64)], axis=1)
    _, cnt = np.unique(pairs, axis=0, return_counts=True)
    n = len(cnt)
    rows = []
    for lo, hi, lab in ((1, 1, "Played once"), (2, 2, "Played 2 times"), (3, 9, "3 to 9 times"),
                        (10, 99, "10 to 99 times"), (100, 10**12, "100+ times")):
        k = int(((cnt >= lo) & (cnt <= hi)).sum())
        rows.append((lab, k, k * 22 / 1e6, k / n))
    top = rows[0][2]
    out = ['<div style="display: flex; flex-direction: column; gap: 46px">']
    for i, (lab, k, mb, share) in enumerate(rows):
        width = max(mb / top * 100, 0.6)
        first = i == 0
        fill = "{{accent}}" if first else INK
        mbtxt = f"{mb:.1f} MB" if mb >= 0.1 else "under 0.1 MB"
        inside = (f'<span style="color: #ffffff; font-size: 34px; font-weight: 700; padding-left: 24px; white-space: nowrap">'
                  f'{share:.1%} of the table</span>') if first else ""
        out.append(
            f'<div style="display: grid; grid-template-columns: 280px minmax(0, 1fr) 220px; gap: 24px; align-items: center">'
            f'<div style="display: flex; flex-direction: column; gap: 2px"><span style="font-size: 32px; font-weight: 700">{lab}</span>'
            f'<span style="font-size: 26px; color: #5f5f5f; font-variant-numeric: tabular-nums">{k:,} entries</span></div>'
            f'<div style="height: {130 if first else 80}px; display: flex; align-items: center; border-left: 3px solid {INK}">'
            f'<div style="width: {width:.2f}%; height: 100%; background: {fill}; display: flex; align-items: center">{inside}</div></div>'
            f'<div style="font-size: {40 if first else 32}px; font-weight: {800 if first else 600}; text-align: right; '
            f'font-variant-numeric: tabular-nums; white-space: nowrap">{mbtxt}</div></div>')
    out.append("</div>")
    print("storage rows:", [(r[0], r[1], round(r[2], 2)) for r in rows])
    return "".join(out)


chart_storage = storage_bars()


# ---------- Bloom filter bit row ----------
def bits_svg():
    n, size, bx, by = 24, 50, 96, 122
    ones = {1, 2, 5, 7, 8, 11, 13, 14, 16, 19, 20, 22}
    hit_a, hit_b = (2, 7, 13), (5, 10, 19)
    cx = lambda i: bx + size * i + size / 2
    out = ['<svg role="img" aria-label="A row of 24 squares, about half black. The played move h4 points to three squares that are all black, so the filter says maybe played and the move is shown. The unplayed move Kf2 points to three squares and one of them is white, so the filter says never played and the move is hidden." width="1392" height="300" viewBox="0 0 1392 300" style="display: block">']
    for i in range(n):
        fill = INK if i in ones else "#ffffff"
        sw = 6 if i == 10 else 2.5  # square 10 is the white one that rules Kf2 out
        out.append(f'<rect x="{bx + size * i + 4}" y="{by + 4}" width="{size - 8}" height="{size - 8}" fill="{fill}" stroke="{INK}" stroke-width="{sw}"></rect>')
    # query A (above)
    out.append(f'<rect x="96" y="6" width="150" height="58" fill="{INK}"></rect>')
    out.append(text(171, 45, "h4", 30, "middle", "#ffffff", 700))
    out.append(text(266, 45, "played once", 28, "start", MUTED, 400))
    for i in hit_a:
        out.append(f'<line x1="171" y1="64" x2="{cx(i):.1f}" y2="{by - 6}" stroke="{INK}" stroke-width="3"></line>')
        out.append(f'<circle cx="{cx(i):.1f}" cy="{by - 6}" r="6" fill="{INK}"></circle>')
    out.append(text(1296, 45, "All three black: maybe played, show it", 28, "end", INK, 700))
    # query B (below)
    out.append(f'<rect x="97.5" y="237.5" width="147" height="55" fill="#ffffff" stroke="{INK}" stroke-width="3"></rect>')
    out.append(text(171, 275, "Kf2", 30, "middle", INK, 700))
    out.append(text(266, 275, "never played", 28, "start", MUTED, 400))
    for i in hit_b:
        out.append(f'<line x1="171" y1="236" x2="{cx(i):.1f}" y2="{by + size + 6}" stroke="{INK}" stroke-width="3"></line>')
        out.append(f'<circle cx="{cx(i):.1f}" cy="{by + size + 6}" r="6" fill="{INK}"></circle>')
    out.append(text(1296, 275, "A white square: never played, hide it", 28, "end", INK, 700))
    out.append("</svg>")
    return "".join(out)


# ---------- arrows (flow diagram) ----------
_arrow_n = [0]


def arrow(left, top, w, h, d, label=None):
    """One straight segment; head when label given (named arrow), else a plain hidden line."""
    st = (f'position: absolute; left: {left}px; top: {top}px; width: {w}px; height: {h}px; overflow: visible; '
          f'fill: none; stroke: {INK}; stroke-width: 4; stroke-linecap: square; stroke-linejoin: miter')
    if label is None:
        return (f'<svg aria-hidden="true" width="{w}" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
                f'style="{st}"><path d="{d}"></path></svg>')
    _arrow_n[0] += 1
    i = _arrow_n[0]
    return (f'<svg role="img" aria-label="{label}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
            f'style="{st}"><defs><marker id="dc-arrow-head-filled-{i}" orient="auto" markerWidth="5" markerHeight="5" '
            f'refX="2" refY="2" overflow="visible"><path d="M0 0 L4 2 L0 4 Z" fill="{INK}" stroke="none" '
            f'style="stroke: none; fill: {INK}; fill: context-stroke"/></marker></defs>'
            f'<path d="{d}" marker-end="url(#dc-arrow-head-filled-{i})"></path></svg>')


arrows = "\n".join([
    arrow(692, 110, 8, 50, "M 4 0 L 4 42", "From A player opens a position to Popular move"),
    arrow(232, 256, 204, 8, "M 204 4 L 0 4"),
    arrow(228, 260, 8, 160, "M 4 0 L 4 152", "From Popular move to Head exact table, if yes"),
    arrow(956, 256, 204, 8, "M 0 4 L 204 4"),
    arrow(1156, 260, 8, 160, "M 4 0 L 4 152", "From Popular move to Tail Bloom filter, if no"),
    arrow(228, 660, 8, 70, "M 4 0 L 4 62", "From Head exact table to show the exact numbers"),
    arrow(1156, 660, 8, 30, "M 4 0 L 4 30"),
    arrow(696, 686, 464, 8, "M 0 4 L 464 4"),
    arrow(692, 690, 8, 40, "M 4 0 L 4 32", "From Tail Bloom filter to show it as 1 game, if the filter says maybe"),
    arrow(1156, 690, 8, 40, "M 4 0 L 4 32", "From Tail Bloom filter to hide the move, if the filter says never"),
])

legend = "".join(
    f'<span style="display: inline-flex; align-items: center; gap: 14px">{legend_sample(k)}{name}</span>'
    for k, name in (("headbloom", "HeadBloom (ours)"), ("topk", "Top-K pruning"), ("hybrid", "Hybrid sketch")))

html = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "poster_template.html"), encoding="utf-8").read()
for key, val in (("@@STORAGE_BARS@@", chart_storage), ("@@CHART_TOP1@@", chart_top1), ("@@CHART_PHANTOM@@", chart_phantom),
                 ("@@ARROWS@@", arrows), ("@@BITS@@", bits_svg()), ("@@LEGEND@@", legend)):
    html = html.replace(key, val)
assert "@@" not in html
open(os.path.join(ROOT, "project", "Main.dc.html"), "w", encoding="utf-8").write(html)

canvas = {"v": 3, "createdOnFiles": {"v": 1, "at": sys.argv[3]}, "title": "SketchTree Research Poster",
          "launch": {"view": "focused", "file": "Main.dc.html"}, "pages": [],
          "boards": {"Main.dc.html": {"x": 0, "y": 0, "w": 4608, "h": 3456, "title": "Poster · 48 × 36 in"}},
          "order": ["Main.dc.html"], "notes": {}, "designSystems": []}
json.dump(canvas, open(os.path.join(ROOT, "project", "canvas.json"), "w", encoding="utf-8"), ensure_ascii=False)
print("chars:", len(html))
