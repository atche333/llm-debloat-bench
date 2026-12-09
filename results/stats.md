# Statistics

## Main metrics with 95% intervals (Wilson) and line-weighted versions

| Method | Needed deleted | 95% CI | Removable removed | 95% CI | Needed deleted (lines) | Removable removed (lines) |
|---|---|---|---|---|---|---|
| keep-all (no debloating) | 0/152 | 0.0-2.5% | 0/193 | 0.0-2.0% | 0/2470 (0.0%) | 0/4220 (0.0%) |
| coverage-only (Chisel-style) | 152/152 | 97.5-100.0% | 193/193 | 98.0-100.0% | 2470/2470 (100.0%) | 4220/4220 (100.0%) |
| random 50% (seed 691) | 81/152 | 45.4-61.0% | 94/193 | 41.7-55.7% | 1537/2470 (62.2%) | 2233/4220 (52.9%) |
| error-handling heuristic (RAZOR-style) | 122/152 | 73.2-85.8% | 151/193 | 71.9-83.5% | 1379/2470 (55.8%) | 2491/4220 (59.0%) |
| doc inputs (FIND) | 134/152 | 82.1-92.4% | 193/193 | 98.0-100.0% | 2249/2470 (91.1%) | 4220/4220 (100.0%) |
| doc inputs + heuristic | 106/152 | 62.0-76.5% | 151/193 | 71.9-83.5% | 1166/2470 (47.2%) | 2491/4220 (59.0%) |
| doc inputs + random kept-feature tests (no LLM) | 55/152 | 29.0-44.1% | 191/193 | 96.3-99.7% | 490/2470 (19.8%) | 4201/4220 (99.5%) |
| LLM only [gemini-3.1-flash-lite] (>=3/5 remove) | 29/152 | 13.6-26.1% | 159/193 | 76.4-87.1% | 1664/2470 (67.4%) | 3906/4220 (92.6%) |
| doc + LLM [gemini-3.1-flash-lite] (>=3/5 remove) | 28/152 | 13.1-25.3% | 159/193 | 76.4-87.1% | 1660/2470 (67.2%) | 3906/4220 (92.6%) |
| doc + LLM [gemini-3.1-flash-lite] (>=4/5 remove) | 25/152 | 11.4-23.2% | 158/193 | 75.8-86.7% | 1560/2470 (63.2%) | 3896/4220 (92.3%) |
| doc + LLM [gemini-3.1-flash-lite] (>=5/5 remove) | 23/152 | 10.3-21.7% | 157/193 | 75.3-86.2% | 646/2470 (26.2%) | 3892/4220 (92.2%) |
| LLM only [gemini-3.5-flash-lite] (>=3/5 remove) | 24/152 | 10.8-22.4% | 155/193 | 74.1-85.3% | 435/2470 (17.6%) | 3160/4220 (74.9%) |
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove) | 22/152 | 9.8-20.9% | 155/193 | 74.1-85.3% | 427/2470 (17.3%) | 3160/4220 (74.9%) |
| doc + LLM [gemini-3.5-flash-lite] (>=4/5 remove) | 18/152 | 7.6-17.9% | 151/193 | 71.9-83.5% | 283/2470 (11.5%) | 3145/4220 (74.5%) |
| doc + LLM [gemini-3.5-flash-lite] (>=5/5 remove) | 17/152 | 7.1-17.2% | 145/193 | 68.6-80.7% | 257/2470 (10.4%) | 3065/4220 (72.6%) |
| doc + LLM [gemini-3.5-flash-lite] + random kept-feature tests (no LLM) | 11/152 | 4.1-12.5% | 153/193 | 73.0-84.4% | 182/2470 (7.4%) | 3141/4220 (74.4%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] | 11/152 | 4.1-12.5% | 155/193 | 74.1-85.3% | 182/2470 (7.4%) | 3160/4220 (74.9%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] + random tests | 11/152 | 4.1-12.5% | 153/193 | 73.0-84.4% | 182/2470 (7.4%) | 3141/4220 (74.4%) |
| doc + both models agree [gemini-3.1-flash-lite & gemini-3.5-flash-lite] (>=3/5 each) | 17/152 | 7.1-17.2% | 150/193 | 71.3-83.0% | 395/2470 (16.0%) | 3099/4220 (73.4%) |

## Paired comparisons (exact McNemar; units only one method removes)

| Comparison | Needed deleted: only A / only B, p | Removable removed: only A / only B, p |
|---|---|---|
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove)  vs  doc + LLM [gemini-3.1-flash-lite] (>=3/5 remove) | 5 / 11, p=0.21 | 5 / 9, p=0.424 |
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove)  vs  doc + both models agree [gemini-3.1-flash-lite & gemini-3.5-flash-lite] (>=3/5 each) | 5 / 0, p=0.062 | 5 / 0, p=0.062 |
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove)  vs  doc + LLM [gemini-3.5-flash-lite] (>=5/5 remove) | 5 / 0, p=0.062 | 10 / 0, p=0.002 |
| doc + both models agree [gemini-3.1-flash-lite & gemini-3.5-flash-lite] (>=3/5 each)  vs  doc + LLM [gemini-3.5-flash-lite] (>=5/5 remove) | 3 / 3, p=1.0 | 8 / 3, p=0.227 |

## Name trap per program (needed units deleted; Fisher exact test)

| Model | Program | Mentions | Does not | p |
|---|---|---|---|---|
| gemini-3.5-flash-lite | mkdir | 0/0 | 0/56 | n/a |
| gemini-3.5-flash-lite | uniq | 2/3 | 2/38 | 0.021 |
| gemini-3.5-flash-lite | sort | 13/18 | 7/37 | 0.00022 |
| gemini-3.5-flash-lite | all | 15/21 | 9/131 | 2.4e-10 |
| gemini-3.1-flash-lite | mkdir | 0/0 | 2/56 | n/a |
| gemini-3.1-flash-lite | uniq | 3/3 | 4/38 | 0.0033 |
| gemini-3.1-flash-lite | sort | 13/18 | 7/37 | 0.00022 |
| gemini-3.1-flash-lite | all | 16/21 | 13/131 | 5e-10 |

## LLM decisions on unknown (unscored) units

| Model | Judged | Majority says remove | mkdir | uniq | sort |
|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 188/279 | 35 | 15/119 | 6/47 | 14/22 |
| gemini-3.1-flash-lite | 113/279 | 9 | 9/113 | 0/0 | 0/0 |

Removable labels by basis: only excluded features run it: 189, statically unreachable function: 4
