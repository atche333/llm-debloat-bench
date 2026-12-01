## All three programs

| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |
|---|---|---|---|---|---|
| keep-all (no debloating) | 0/152 (0.0%) | 0/193 (0.0%) | n/a | 0/194 | 0/11323 (0.0%) |
| coverage-only (Chisel-style) | 152/152 (100.0%) | 193/193 (100.0%) | 55.9% | 130/194 | 9379/11323 (82.8%) |
| random 50% (seed 691) | 81/152 (53.3%) | 94/193 (48.7%) | 53.7% | 108/194 | 4884/11323 (43.1%) |
| error-handling heuristic (RAZOR-style) | 122/152 (80.3%) | 151/193 (78.2%) | 55.3% | 119/194 | 6070/11323 (53.6%) |
| doc inputs (FIND) | 134/152 (88.2%) | 193/193 (100.0%) | 59.0% | 105/194 | 9158/11323 (80.9%) |
| doc inputs + heuristic | 106/152 (69.7%) | 151/193 (78.2%) | 58.8% | 93/194 | 5857/11323 (51.7%) |
| doc inputs + random kept-feature tests (no LLM) | 55/152 (36.2%) | 191/193 (99.0%) | 77.6% | 34/194 | 7321/11323 (64.7%) |
| LLM only [gemini-3.1-flash-lite] (>=3/5 remove) | 29/152 (19.1%) | 159/193 (82.4%) | 84.6% | 36/194 | 5776/11323 (51.0%) |
| doc + LLM [gemini-3.1-flash-lite] (>=3/5 remove) | 28/152 (18.4%) | 159/193 (82.4%) | 85.0% | 31/194 | 5772/11323 (51.0%) |
| doc + LLM [gemini-3.1-flash-lite] (>=4/5 remove) | 25/152 (16.4%) | 158/193 (81.9%) | 86.3% | 31/194 | 5662/11323 (50.0%) |
| doc + LLM [gemini-3.1-flash-lite] (>=5/5 remove) | 23/152 (15.1%) | 157/193 (81.3%) | 87.2% | 18/194 | 4715/11323 (41.6%) |
| LLM only [gemini-3.5-flash-lite] (>=3/5 remove) | 24/152 (15.8%) | 155/193 (80.3%) | 86.6% | 20/194 | 4131/11323 (36.5%) |
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove) | 22/152 (14.5%) | 155/193 (80.3%) | 87.6% | 15/194 | 4123/11323 (36.4%) |
| doc + LLM [gemini-3.5-flash-lite] (>=4/5 remove) | 18/152 (11.8%) | 151/193 (78.2%) | 89.3% | 15/194 | 3939/11323 (34.8%) |
| doc + LLM [gemini-3.5-flash-lite] (>=5/5 remove) | 17/152 (11.2%) | 145/193 (75.1%) | 89.5% | 15/194 | 3719/11323 (32.8%) |
| doc + LLM [gemini-3.5-flash-lite] + random kept-feature tests (no LLM) | 11/152 (7.2%) | 153/193 (79.3%) | 93.3% | 10/194 | 3859/11323 (34.1%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] | 11/152 (7.2%) | 155/193 (80.3%) | 93.4% | 10/194 | 3878/11323 (34.2%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] + random tests | 11/152 (7.2%) | 153/193 (79.3%) | 93.3% | 10/194 | 3859/11323 (34.1%) |
| doc + both models agree [gemini-3.1-flash-lite & gemini-3.5-flash-lite] (>=3/5 each) | 17/152 (11.2%) | 150/193 (77.7%) | 89.8% | 15/194 | 3673/11323 (32.4%) |

## Per program

### mkdir

| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |
|---|---|---|---|---|---|
| keep-all (no debloating) | 0/56 (0.0%) | 0/9 (0.0%) | n/a | 0/81 | 0/1738 (0.0%) |
| coverage-only (Chisel-style) | 56/56 (100.0%) | 9/9 (100.0%) | 13.8% | 63/81 | 1217/1738 (70.0%) |
| random 50% (seed 691) | 32/56 (57.1%) | 3/9 (33.3%) | 8.6% | 46/81 | 600/1738 (34.5%) |
| error-handling heuristic (RAZOR-style) | 50/56 (89.3%) | 2/9 (22.2%) | 3.8% | 63/81 | 850/1738 (48.9%) |
| doc inputs (FIND) | 51/56 (91.1%) | 9/9 (100.0%) | 15.0% | 49/81 | 1048/1738 (60.3%) |
| doc inputs + heuristic | 45/56 (80.4%) | 2/9 (22.2%) | 4.3% | 49/81 | 681/1738 (39.2%) |
| doc inputs + random kept-feature tests (no LLM) | 26/56 (46.4%) | 7/9 (77.8%) | 21.2% | 21/81 | 744/1738 (42.8%) |
| LLM only [gemini-3.1-flash-lite] (>=3/5 remove) | 2/56 (3.6%) | 8/9 (88.9%) | 80.0% | 15/81 | 497/1738 (28.6%) |
| doc + LLM [gemini-3.1-flash-lite] (>=3/5 remove) | 2/56 (3.6%) | 8/9 (88.9%) | 80.0% | 15/81 | 497/1738 (28.6%) |
| doc + LLM [gemini-3.1-flash-lite] (>=4/5 remove) | 2/56 (3.6%) | 8/9 (88.9%) | 80.0% | 15/81 | 497/1738 (28.6%) |
| doc + LLM [gemini-3.1-flash-lite] (>=5/5 remove) | 1/56 (1.8%) | 8/9 (88.9%) | 88.9% | 2/81 | 306/1738 (17.6%) |
| LLM only [gemini-3.5-flash-lite] (>=3/5 remove) | 0/56 (0.0%) | 8/9 (88.9%) | 100.0% | 0/81 | 320/1738 (18.4%) |
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove) | 0/56 (0.0%) | 8/9 (88.9%) | 100.0% | 0/81 | 320/1738 (18.4%) |
| doc + LLM [gemini-3.5-flash-lite] (>=4/5 remove) | 0/56 (0.0%) | 8/9 (88.9%) | 100.0% | 0/81 | 305/1738 (17.5%) |
| doc + LLM [gemini-3.5-flash-lite] (>=5/5 remove) | 0/56 (0.0%) | 8/9 (88.9%) | 100.0% | 0/81 | 305/1738 (17.5%) |
| doc + LLM [gemini-3.5-flash-lite] + random kept-feature tests (no LLM) | 0/56 (0.0%) | 6/9 (66.7%) | 100.0% | 0/81 | 301/1738 (17.3%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] | 0/56 (0.0%) | 8/9 (88.9%) | 100.0% | 0/81 | 320/1738 (18.4%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] + random tests | 0/56 (0.0%) | 6/9 (66.7%) | 100.0% | 0/81 | 301/1738 (17.3%) |
| doc + both models agree [gemini-3.1-flash-lite & gemini-3.5-flash-lite] (>=3/5 each) | 0/56 (0.0%) | 8/9 (88.9%) | 100.0% | 0/81 | 304/1738 (17.5%) |

### uniq

| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |
|---|---|---|---|---|---|
| keep-all (no debloating) | 0/41 (0.0%) | 0/25 (0.0%) | n/a | 0/62 | 0/2167 (0.0%) |
| coverage-only (Chisel-style) | 41/41 (100.0%) | 25/25 (100.0%) | 37.9% | 36/62 | 1714/2167 (79.1%) |
| random 50% (seed 691) | 21/41 (51.2%) | 12/25 (48.0%) | 36.4% | 34/62 | 1237/2167 (57.1%) |
| error-handling heuristic (RAZOR-style) | 28/41 (68.3%) | 19/25 (76.0%) | 40.4% | 32/62 | 674/2167 (31.1%) |
| doc inputs (FIND) | 38/41 (92.7%) | 25/25 (100.0%) | 39.7% | 32/62 | 1695/2167 (78.2%) |
| doc inputs + heuristic | 26/41 (63.4%) | 19/25 (76.0%) | 42.2% | 28/62 | 659/2167 (30.4%) |
| doc inputs + random kept-feature tests (no LLM) | 6/41 (14.6%) | 25/25 (100.0%) | 80.6% | 3/62 | 615/2167 (28.4%) |
| LLM only [gemini-3.1-flash-lite] (>=3/5 remove) | 7/41 (17.1%) | 17/25 (68.0%) | 70.8% | 4/62 | 1221/2167 (56.3%) |
| doc + LLM [gemini-3.1-flash-lite] (>=3/5 remove) | 7/41 (17.1%) | 17/25 (68.0%) | 70.8% | 4/62 | 1221/2167 (56.3%) |
| doc + LLM [gemini-3.1-flash-lite] (>=4/5 remove) | 6/41 (14.6%) | 17/25 (68.0%) | 73.9% | 4/62 | 1136/2167 (52.4%) |
| doc + LLM [gemini-3.1-flash-lite] (>=5/5 remove) | 5/41 (12.2%) | 17/25 (68.0%) | 77.3% | 4/62 | 384/2167 (17.7%) |
| LLM only [gemini-3.5-flash-lite] (>=3/5 remove) | 4/41 (9.8%) | 15/25 (60.0%) | 78.9% | 4/62 | 377/2167 (17.4%) |
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove) | 4/41 (9.8%) | 15/25 (60.0%) | 78.9% | 4/62 | 377/2167 (17.4%) |
| doc + LLM [gemini-3.5-flash-lite] (>=4/5 remove) | 4/41 (9.8%) | 15/25 (60.0%) | 78.9% | 4/62 | 367/2167 (16.9%) |
| doc + LLM [gemini-3.5-flash-lite] (>=5/5 remove) | 4/41 (9.8%) | 15/25 (60.0%) | 78.9% | 4/62 | 361/2167 (16.7%) |
| doc + LLM [gemini-3.5-flash-lite] + random kept-feature tests (no LLM) | 1/41 (2.4%) | 15/25 (60.0%) | 93.8% | 1/62 | 356/2167 (16.4%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] | 1/41 (2.4%) | 15/25 (60.0%) | 93.8% | 1/62 | 356/2167 (16.4%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] + random tests | 1/41 (2.4%) | 15/25 (60.0%) | 93.8% | 1/62 | 356/2167 (16.4%) |
| doc + both models agree [gemini-3.1-flash-lite & gemini-3.5-flash-lite] (>=3/5 each) | 4/41 (9.8%) | 15/25 (60.0%) | 78.9% | 4/62 | 356/2167 (16.4%) |

### sort

| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |
|---|---|---|---|---|---|
| keep-all (no debloating) | 0/55 (0.0%) | 0/159 (0.0%) | n/a | 0/51 | 0/7418 (0.0%) |
| coverage-only (Chisel-style) | 55/55 (100.0%) | 159/159 (100.0%) | 74.3% | 31/51 | 6448/7418 (86.9%) |
| random 50% (seed 691) | 28/55 (50.9%) | 79/159 (49.7%) | 73.8% | 28/51 | 3047/7418 (41.1%) |
| error-handling heuristic (RAZOR-style) | 44/55 (80.0%) | 130/159 (81.8%) | 74.7% | 24/51 | 4546/7418 (61.3%) |
| doc inputs (FIND) | 45/55 (81.8%) | 159/159 (100.0%) | 77.9% | 24/51 | 6415/7418 (86.5%) |
| doc inputs + heuristic | 35/55 (63.6%) | 130/159 (81.8%) | 78.8% | 16/51 | 4517/7418 (60.9%) |
| doc inputs + random kept-feature tests (no LLM) | 23/55 (41.8%) | 159/159 (100.0%) | 87.4% | 10/51 | 5962/7418 (80.4%) |
| LLM only [gemini-3.1-flash-lite] (>=3/5 remove) | 20/55 (36.4%) | 134/159 (84.3%) | 87.0% | 17/51 | 4058/7418 (54.7%) |
| doc + LLM [gemini-3.1-flash-lite] (>=3/5 remove) | 19/55 (34.5%) | 134/159 (84.3%) | 87.6% | 12/51 | 4054/7418 (54.7%) |
| doc + LLM [gemini-3.1-flash-lite] (>=4/5 remove) | 17/55 (30.9%) | 133/159 (83.6%) | 88.7% | 12/51 | 4029/7418 (54.3%) |
| doc + LLM [gemini-3.1-flash-lite] (>=5/5 remove) | 17/55 (30.9%) | 132/159 (83.0%) | 88.6% | 12/51 | 4025/7418 (54.3%) |
| LLM only [gemini-3.5-flash-lite] (>=3/5 remove) | 20/55 (36.4%) | 132/159 (83.0%) | 86.8% | 16/51 | 3434/7418 (46.3%) |
| doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove) | 18/55 (32.7%) | 132/159 (83.0%) | 88.0% | 11/51 | 3426/7418 (46.2%) |
| doc + LLM [gemini-3.5-flash-lite] (>=4/5 remove) | 14/55 (25.5%) | 128/159 (80.5%) | 90.1% | 11/51 | 3267/7418 (44.0%) |
| doc + LLM [gemini-3.5-flash-lite] (>=5/5 remove) | 13/55 (23.6%) | 122/159 (76.7%) | 90.4% | 11/51 | 3053/7418 (41.2%) |
| doc + LLM [gemini-3.5-flash-lite] + random kept-feature tests (no LLM) | 10/55 (18.2%) | 132/159 (83.0%) | 93.0% | 9/51 | 3202/7418 (43.2%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] | 10/55 (18.2%) | 132/159 (83.0%) | 93.0% | 9/51 | 3202/7418 (43.2%) |
| doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite] + random tests | 10/55 (18.2%) | 132/159 (83.0%) | 93.0% | 9/51 | 3202/7418 (43.2%) |
| doc + both models agree [gemini-3.1-flash-lite & gemini-3.5-flash-lite] (>=3/5 each) | 13/55 (23.6%) | 127/159 (79.9%) | 90.7% | 11/51 | 3013/7418 (40.6%) |
