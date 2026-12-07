# Interview notes

## 90-second walkthrough

“Imagine you’re facing Tarik Skubal and can only prepare for two pitches. Pitch Sequence Lab lets you lock your picks and then step through a real MLB outing to see how often your plan covers what he throws.

I start with four-seam and changeup against the Dodgers on March 27, 2025. The first pitch is a four-seam, so my plan covers it. A few pitches later Skubal throws a slider. My plan misses it and LightGBM covers it. I can inspect what the model saw before the pitch and why the historical card picked those two.

The data pipeline validates Statcast files in Python and stores pitches in SQLite using game, plate appearance, and pitch number as the key. I trained on 2023, tuned on 2024, and evaluated on 2025, keeping games intact. The baseline uses historical pitcher, count, and batter hand. LightGBM also sees the previous pitch and exposes TreeSHAP explanations.

Across the holdout the baseline covered 64% of 4,417 pitches, compared with 62% for LightGBM. So I would lead with the baseline for this cohort. The app makes it clear which context has enough history, whether removing an outing changes the recommendation, and when the revealed mix differs from the frozen card.”

## Five technical follow-ups

1. **How did you prevent leakage?** Current pitch tracking and outcome are displayed only after reveal. A SQL window reads the previous pitch within the same game, plate appearance, and pitcher. Training, validation, and test are separated by date with a whole-game integrity check.
2. **How do you make the comparison fair?** Both are scored on the same 4,417 classified pitches. Both use the same training cutoff. The baseline pick set stays fixed for any specific pitcher, count, and hand. LightGBM can change with the previous pitch. The all-count demo also shows a fixed pitcher-level plan.
3. **What if a count split only has a handful of pitches?** Validation chose 64 pitches and the scouting model also requires two games. Thin groups fall back to the closest supported parent. The card shows the exact and selected group counts.
4. **What does SHAP tell you?** The native tree contributions explain the selected class's raw logit. They describe the model's behavior and do not establish what caused the pitcher to throw a pitch.
5. **Can you call the alerts strategy changes?** No. The detector compares revealed and expected pitch distributions after conditioning on pre-pitch count and handedness. It found 9 alerts over 48 eligible test matchups and had no labels for pitchers' intent.

## Résumé bullets

- Built a Python/SQLite scouting replay that ingested 19,618 MLB Statcast pitches across 208 games, with locked two-pitch plans, historical evidence records, and an offline printable scouting brief.
- Backtested LightGBM and a smoothed historical baseline on 4,417 held-out pitches across 48 games. The baseline achieved 64.0% top-two coverage versus 62.0% for LightGBM, with paired game-level uncertainty and TreeSHAP explanations.

Use these bullets after reviewing the code and running the demo. Describe your own contribution and the role Codex played in the implementation.
