# Name-blind ablation: gemini-3.5-flash-lite, majority of 3 samples

Units compared: 345 labeled units judged in both runs.

| Units | Normal: removed | Blind: removed | only normal / only blind | McNemar p |
|---|---|---|---|---|
| needed, mentions a removed feature | 15/21 (71%) | 15/21 (71%) | 4 / 4 | 1 |
| needed, does not | 9/131 (7%) | 15/131 (11%) | 2 / 8 | 0.109 |
| needed, all | 24/152 (16%) | 30/152 (20%) | 6 / 12 | 0.238 |
| removable, all | 154/193 (80%) | 166/193 (86%) | 8 / 20 | 0.0357 |
