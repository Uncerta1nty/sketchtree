# SketchTree: Opening Explorers in Megabytes, Not Terabytes

**One-line pitch for the poster:** *Lichess's opening explorer stores exact statistics for every
position ever played: terabytes of data, 97% of it describing moves played exactly once. Across
1–6 months of games, explorer quality depends only on **bits per indexed entry**. Generic sketches
lose to simple pruning, while an exact head plus a Bloom-filter tail reaches 87–96% top-move
agreement at 12–18 bits per entry, 3.5–5× less than the zstd-compressed exact table (about 63
bits).*

> Status: the pipeline has run on **real Lichess data**: January–June 2013, 966,028 games. Results
> use one random seed. Run the remaining experiments (Section 6) before writing final claims.

---

## 1. The problem

The Lichess [opening explorer](https://github.com/lichess-org/lila-openingexplorer) answers this
query: *given a position, for every legal move, how many games played it, and how many of those did
White win, draw or lose?* It can also filter by rating band and time control. It shows up in two
places:

- **Browsing.** A user clicks through popular openings from the start position.
- **Game analysis.** The analysis board shows explorer stats for *every* position of *your* game,
  including the weird ones.

The explorer stores **exact** counts for every (position, move) pair. Its import docs say the
database ends up below about 3× the size of the compressed PGN, and the PGN archive is multiple TB.

**Research question:** how much smaller can an explorer get before users notice, and which data
structure gives the best accuracy per byte?

## 2. Results so far (real data, January 2013)

### 2.1 Characterization: the tail dominates
121,332 games; first 50 plies indexed; 5.44M (position, move) events; 4.42M distinct entries.

| | |
|---|---|
| Exact table, 22 bytes per entry | **97.2 MB** |
| Exact table, delta-encoded + zstd-19 | **35.4 MB** (2.0× the 17.8 MB PGN, consistent with Lichess's "below 3×") |
| Share of entries played exactly once | **97.2%** of storage (79% of events) |
| Share of entries played more than 100 times | 0.0% of storage, but 10.1% of events |
| Singleton share at ply 10 / 15 / 20 | 65% / 93% / 99% |

![Singleton share by ply](figures/singletons_by_ply.png)

### 2.2 Main comparison at 9.7 MB (10% of the raw exact table)

| Structure | Browse: top-1 | Browse: missing / phantom moves per query | Analysis: top-1 | Analysis: missing / phantom |
|---|---|---|---|---|
| Top-K pruning | 81.3% | 1.46 / 0 | 31.6% | 1.16 / 0 |
| Count-Min + waterfill | 70.2% | 1.45 / 6.41 | 23.8% | 0.73 / 13.07 |
| Hybrid (exact head + CMS) + waterfill | 80.3% | 1.32 / 4.18 | 29.5% | 0.64 / 15.69 |
| **HeadBloom (exact head + Bloom tail)** | **95.8%** | **0 / 0.21** | **86.7%** | **0 / 0.37** |

Full results for all budgets (0.3%–30%) are in `results_2013-01.csv`, and the plots are in
`figures/`.

![Analysis workload tradeoff](figures/tradeoff_analysis.png)

### 2.3 What this means (the paper's story)
1. **Reexamination: generic sketches lose.** Count-Min's errors are *phantom moves*: up to 28 per
   query, a visible and embarrassing failure. Plain Top-K pruning beats every Count-Min variant on
   top-1 accuracy at every budget.
2. **Tree-consistent correction ("waterfill") helps sketches a lot, but not enough.** It cuts
   Count-Min's relative error by about 20× (15.0 → 0.75 at 10%). With exactness-awareness it
   raises the hybrid's top-1 accuracy from 59.8% to 80.3%. It still doesn't beat Top-K.
3. **The data says what to build.** 97% of the tail was played exactly once, so the only fact worth
   storing about a tail entry is "this move was played", which is one bit of information. A Bloom
   filter stores that in about 2 bytes instead of 22. **HeadBloom** keeps the popular entries
   exactly and puts the rest in a Bloom filter. It never misses a played move. At 10% memory it
   shows 0.2–0.4 phantom moves per query, and at 30% it shows none.
4. **Where it breaks:** below about 3% memory, the Bloom filter is too small and phantoms explode
   (14–27 per query). Top-K is the right choice at tiny budgets. Section 2.4 puts this crossover
   in units that don't depend on data size.

### 2.4 Scaling: 1 → 6 months at fixed memory (E4)

| Months | Games | Entries | Exact (22 B) | Exact (delta + zstd-9) | Singleton share |
|---|---|---|---|---|---|
| 1 | 121,332 | 4.42M | 97 MB | 36.9 MB | 97.2% |
| 2 | 245,293 | 8.78M | 193 MB | 71.6 MB | 97.2% |
| 4 | 561,799 | 19.80M | 436 MB | 158.0 MB | 97.1% |
| 6 | 966,028 | 33.57M | 738 MB | 262.7 MB | 97.1% |

- **Exact storage grows linearly**, and the singleton share stays at 97% regardless of data size.
  The tail never shrinks.
- **At a fixed number of MB, HeadBloom degrades as data grows.** With 30 MB on the analysis
  workload, top-1 is 100% at 1 month, 98% at 2, 63% at 4 and 43% at 6. Top-K degrades slowly
  instead (40% → 32%).
- **The collapse (key figure).** Plot every run against *bits per indexed entry* and all four data
  sizes fall on a single curve per structure:

![Bits per entry, analysis](figures/bits_per_entry_analysis.png)

| Bits per entry | HeadBloom browse top-1 / phantoms | Top-K browse top-1 | From which run |
|---|---|---|---|
| 5.4 | 77.8% / 4.1 | 77.4% | 1 month, 3 MB |
| 7.1 | 81.7% / 2.4 | 80.8% | 6 months, 30 MB |
| 9.1 | 82.9% / 1.6 | 79.0% | 2 months, 10 MB |
| 12.1 | 87.4% / 0.69 | 80.7% | 4 months, 30 MB |
| 18.1 | 96.2% / 0.18 | 80.4% | 1 month, 10 MB |
| 27.3 | 99.9% / 0.01 | 80.7% | 2 months, 30 MB |
| ~63 | (exact, delta + zstd) | | |

5. **What the paper can conclude:** explorer storage needs to scale with the *number of entries*,
   but the constant can drop a lot. HeadBloom needs about 1.5–2.3 bytes per entry for near-exact
   answers, against about 7.8 bytes for compressed exact storage. Below about 5 bits per entry,
   use Top-K. HeadBloom's phantom rate falls roughly exponentially with bits per entry, as Bloom
   filter theory predicts. The paper should overlay the theoretical false-positive curve.

## 3. What's novel
A quick literature search found prior work on chess *game compression* (Lichess's Huffman
encoding, community arithmetic-coding experiments) and on *frequency sketches* in general. It found
nothing on approximate structures for opening-explorer statistics. **Do a proper Google Scholar
search before claiming novelty.**

Contributions the paper can claim:
1. **Characterization** of explorer data: the singleton tail, and the ply at which the tree goes
   unique.
2. **A user-centric evaluation framework:** browse and analysis workloads; top-1, phantom moves,
   missing moves and score-error metrics.
3. **Tree-consistent correction for sketches** (exactness-aware waterfill), using the invariant
   `count(position) = Σ count(position, move)` at no memory cost.
4. **A negative result:** off-the-shelf frequency sketches are the wrong tool for this workload.
5. **HeadBloom**, a structure derived from the data's shape, which dominates at moderate budgets.

## 4. Pipeline

```
PGN(.zst) --extract.py--> events.npz --+--> characterize.py --> growth / singleton CSVs
                                       +--> workload.py ------> browse + analysis queries (FENs)
                                       +--> evaluate.py ------> results.csv --plot.py--> figures/
```

| File | Role |
|---|---|
| `extract.py` | One event per (position, move) with outcome, ply, rating band and speed. Position = 64-bit Zobrist hash (Polyglot). |
| `structures.py` | `ExactTable`, `TopK`, `CountMin` (W/D/L vector cells), `Hybrid` (exact head + CMS), `HeadBloom` (exact head + Bloom tail). |
| `workload.py` | `browse` (popularity-weighted random walk) and `analysis` (random position from a random game). |
| `evaluate.py` | Every structure at 0.3%–30% of exact size, with none / clip / waterfill correction. |
| `characterize.py` | Data statistics for the motivation section. |
| `plot.py` | Paper-ready figures (PDF + PNG). |
| `make_sample.py` | Synthetic games for quick tests. **Never report numbers from these.** |
| `paper/` | IEEE two-column LaTeX skeleton plus references. |

## 5. Reproducing

```powershell
pip install -r requirements.txt
python extract.py data/lichess_db_standard_rated_2013-01.pgn.zst -o data/2013-01.npz
python characterize.py data/2013-01.npz --outdir figures/data
python workload.py data/2013-01.npz --kind browse -n 2000 -o data/browse.txt
python workload.py data/2013-01.npz --kind analysis -n 2000 -o data/analysis.txt
python evaluate.py data/2013-01.npz data/browse.txt data/analysis.txt -o results_2013-01.csv
python plot.py results_2013-01.csv --data figures/data --outdir figures

# E4 scaling (after extracting 2013-02 … 2013-06 the same way; months can be extracted in parallel)
python scaling.py data/2013-01.npz data/2013-02.npz data/2013-03.npz data/2013-04.npz data/2013-05.npz data/2013-06.npz --steps 1 2 4 6 -o scaling.csv
python plot_scaling.py scaling.csv --outdir figures
```

Timings on this laptop: extraction about 7 minutes per month (20–40 minutes each when 5 run in
parallel), evaluation a few minutes. The 6-month scaling step loads 43M events at once, so give
it a machine with plenty of RAM (it ran fine on a 16 GB laptop). Data comes from
<https://database.lichess.org/>. Download the next months' files (2013-02, 2013-03, ...) from the
same page and pass several to `extract.py`. The folder is inside OneDrive, so consider moving it to
keep `data/` out of sync.

## 6. Remaining experiments (each one is a figure plus a paragraph)

| # | Experiment | Why a reviewer cares | Owner |
|---|---|---|---|
| ~~E4~~ | **Done (Section 2.4).** Follow-up: overlay the theoretical Bloom false-positive rate on the bits-per-entry plot, and extend to 12 months to confirm the collapse holds. | Does it scale? | A |
| E5 | **Head/tail split sweep:** HeadBloom's `heavy_fraction` (currently 0.5). Find the best split per budget and the crossover with Top-K. | Tuning and the crossover point | B |
| E6 | **Keep tail outcomes:** HeadBloom reports one average W/D/L for every tail move, so the result of a game played once is lost. Use three Bloom filters (one each for white win, draw, black win) and measure the cost. | Fair comparison with exact | C |
| E7 | **Fair baselines:** compare against the compressed exact table (35.4 MB) and a succinct exact encoding (e.g., store singletons as key + 2-bit outcome). | Strongest exact baseline | A |
| E8 | **Ply-stratified memory:** more Bloom bits for early plies, which are queried more. | Workload-aware design | C |
| E9 | **Rating and speed filters:** per-band structures vs. band in the key. | Real explorer feature | A |
| E10 | **Robustness:** 3–5 random seeds (error bars), and sensitivity to `--p-stop`. | Statistical rigor | B |
| E11 | **Systems:** build time, query latency (all under 0.1 ms per query in Python now), merging monthly structures. | It's a DB paper | B |

**Suggested team split:**
- **A, data:** E4, E7, E9. Writes paper Sections 1 and 3.
- **B, evaluation:** E5, E10, E11. Writes paper Sections 5 and 6.
- **C, design:** E6, E8, poster, and a side-by-side demo UI. Writes paper Sections 2 and 4.

## 7. Limitations to state in the paper
- Only the first 50 plies are indexed (`--max-ply`). Check Lichess's cutoff before comparing
  directly.
- Workloads are *models* of user behaviour, not real Lichess query logs.
- Top-1 counts ties as correct. In tail positions several moves can share the maximum true count
  (often 1), which makes top-1 easier there. Also report top-1 restricted to positions with a
  unique maximum.
- 22 bytes per entry is a naive layout. Always also quote the 35.4 MB compressed baseline.
- 64-bit Zobrist collisions are ignored.
- Six months of 2013 data only. Rating pools, openings and volume have changed a lot since then;
  check a recent month if you can stream one.
- Main comparison (2.2) and scaling (2.4) use different query samples, so the 10 MB, 1-month
  numbers differ slightly (95.8% vs 96.2%). Report seeds and error bars (E10).
