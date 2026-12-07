# Pitch Sequence Lab

[Launch the public practice replay](https://yogiratanpara-lang.github.io/pitch-sequence-lab/) · [Read the real benchmark](benchmark.json) · [Interview walkthrough](INTERVIEW.md)

The public page uses clearly labeled simulated pitches. The verified MLB benchmark is shown separately. Follow the local setup below to replay real Statcast pitches.

Pitch Sequence Lab asks which two pitches a hitter should prepare for and how well those picks cover a real MLB outing. It extends Rotation Lab with a pitch-level decision and replay workflow. The report uses **prep coverage**, the fraction of eligible pitches whose type was in the plan.

## Open the featured replay

Choose **Tarik Skubal · Detroit at Los Angeles Dodgers · March 27, 2025**, with **All counts** and **Both hands**. This is the earliest held-out Skubal outing with at least 75 classified pitches. The demo was selected by date and volume, independently of the difference between models.

1. Choose **Four-seam** and **Changeup**, or press **Use historical picks**, then lock the plan.
2. Reveal the first pitch. The four-seam at `778546-4-1` was covered. Use **Find a miss** to reach the slider at `778546-5-3`; the fixed plan missed and the model covered it.
3. Open the evidence and inspect the frozen source counts. The fixed plan covers **54/80** pitches. LightGBM covers **55/80**. Open **Print brief** for a one-page report.
4. Start over and choose **0–0 / Left-handed**. Only eight pitches qualify. The narrow historical group falls back to the pitcher's record against left-handed batters. Historical and LightGBM picks each cover **5/8**.

## Rebuild the public demo

Run `python3 public_demo.py` from the full source tree and open `public-build/index.html`. The public replay uses the dependency-free sequence model and a deterministic fixture.

## Reproduce the analysis

Use Python 3.9+ and a browser. LightGBM uses OpenMP. On Apple Silicon with Homebrew, `brew install libomp` provides the runtime. A virtual environment keeps the modeling dependencies local to the project.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-model.txt
python fetch.py local-data/savant.csv
python lab.py import local-data/pitches.sqlite local-data/savant.csv
python lab.py build local-data/pitches.sqlite --engine lightgbm --output dist
python -m unittest discover -s tests -v
open dist/index.html
```

If Baseball Savant downloads work through your browser, run `python -c 'from fetch import URL; print(URL)'` to print the exact query. Point the importer at the saved CSV. The HTML replay runs offline. A dependency-free sequence model is also available with `--engine sequence`; its results are calculated separately.

## Evaluation

| Partition | Dates | Classified pitches | Whole MLB games |
|---|---|---:|---:|
| Train | Mar 30–Sep 27, 2023 | 7,586 | 79 |
| Validation | Mar 28–Sep 29, 2024 | 7,561 | 81 |
| Test | Mar 27–Sep 26, 2025 | 4,417 | 48 |

| Held-out method | Prep coverage | Multiclass log loss ↓ |
|---|---:|---:|
| Smoothed historical count and hand | 2,826 / 4,417 (64.0%) | 1.5135 |
| LightGBM with previous pitch | 2,737 / 4,417 (62.0%) | 1.5294 |

The paired game bootstrap gave a 95% interval of **−2.84 to −1.18 percentage points** for LightGBM minus the baseline. The baseline had better coverage and lower log loss. The replay shows why the aggregate matters: the boosted model gets one additional pitch in the featured outing and still loses across the holdout. Results cover this three-pitcher cohort and should be revalidated on a larger sample.

The dataset has 19,618 source rows across 208 games for Gerrit Cole, Aaron Nola, and Tarik Skubal. Of those, 19,564 had classified pitch labels. The 54 unclassified rows remain in the database for sequence integrity and stay out of scoring. Plate tracking is missing on 54 source rows (0.28%); velocity and release coordinates are missing on 50 (0.25%). The manifest records CSV SHA-256, exclusions, ranges, and missing data. The audited raw Statcast export remains local. Sources are [Baseball Savant Search](https://baseballsavant.mlb.com/statcast_search) and the [Statcast CSV definitions](https://baseballsavant.mlb.com/csv-docs).

## What the app does

- **SQLite import.** A unique game/plate-appearance/pitch key removes identical duplicate records. Conflicting duplicates fail the import with the key. A SQL window function gives each pitch its immediately prior pitch within the same pitcher and plate appearance. Gaps yield an unknown previous pitch.
- **Frozen history.** The historical estimator starts at the training pool and adds pitcher, handedness, and count. It shrinks each distribution toward its parent. The 2024 validation set picks the minimum support by log loss. The selected cutoff requires 64 pitches and two games. The exact split was available on 3,474 of 4,417 held-out pitches, covering 2,228 of them.
- **LightGBM.** The multiclass model uses pitcher, batter hand, pitcher hand, count, and the immediately previous pitch. Training fits in 2023 and early stopping uses 2024. A fixed 2% blend with historical probabilities gives nonzero support to held-out pitch types absent from tree training. Native TreeSHAP values explain the unblended LightGBM logits. Current pitch type, location, velocity, release, movement, and outcome are excluded from features.
- **Evidence and sensitivity.** The fixed card shows its cutoff, comparison group, record IDs, and 2023 pitch and game counts. Dropping each of up to eight recent training outings recomputes the score and fallback. This is sensitivity to the available training history. It is not a confidence interval.
- **Shift alert.** The detector sums historical probabilities for the revealed pitch's count and hand, compares them with observed counts, and checks total variation after at least 20 pitches. The threshold of 0.32 fired on 6/81 eligible validation outings and 9/48 eligible test matchups. These are alert frequencies. Intentional strategy changes have no ground-truth labels. Use the all-count replay to see a fired alert as it happens; filtered views show the full-matchup alert after the slice is complete.
- **Tracking and print.** Revealed pitches drive the pitch location chart, half-foot location grid, transition table, speed and release summaries, and deterministic scouting brief. A count-filtered replay shows the preceding pitch from the full recorded plate appearance even when it falls outside the chosen slice.

A matchup groups appearances by the same pitcher and venue/team pairing within four calendar days. The data identifies appearances by selected pitchers and cannot reconstruct every unpitched game in a series. An all-count replay offers a genuinely fixed pitcher-level plan; the held-out baseline chooses a fixed pair for each count/hand context. The models share the same training cutoff. Prep coverage is an anticipation metric and does not measure hitting, runs, or causal effects.
