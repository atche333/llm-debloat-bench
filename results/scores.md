## All three programs

| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |
|---|---|---|---|---|---|
| keep-all (no debloating) | 0/152 (0.0%) | 0/193 (0.0%) | n/a | 0/194 | 0/11323 (0.0%) |
| coverage-only (Chisel-style) | 152/152 (100.0%) | 193/193 (100.0%) | 55.9% | 130/194 | 9379/11323 (82.8%) |
| random 50% (seed 691) | 81/152 (53.3%) | 94/193 (48.7%) | 53.7% | 108/194 | 4884/11323 (43.1%) |
| error-handling heuristic (RAZOR-style) | 122/152 (80.3%) | 151/193 (78.2%) | 55.3% | 119/194 | 6070/11323 (53.6%) |
| doc inputs (FIND) | 134/152 (88.2%) | 193/193 (100.0%) | 59.0% | 105/194 | 9158/11323 (80.9%) |
| doc inputs + heuristic | 106/152 (69.7%) | 151/193 (78.2%) | 58.8% | 93/194 | 5857/11323 (51.7%) |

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

### uniq

| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |
|---|---|---|---|---|---|
| keep-all (no debloating) | 0/41 (0.0%) | 0/25 (0.0%) | n/a | 0/62 | 0/2167 (0.0%) |
| coverage-only (Chisel-style) | 41/41 (100.0%) | 25/25 (100.0%) | 37.9% | 36/62 | 1714/2167 (79.1%) |
| random 50% (seed 691) | 21/41 (51.2%) | 12/25 (48.0%) | 36.4% | 34/62 | 1237/2167 (57.1%) |
| error-handling heuristic (RAZOR-style) | 28/41 (68.3%) | 19/25 (76.0%) | 40.4% | 32/62 | 674/2167 (31.1%) |
| doc inputs (FIND) | 38/41 (92.7%) | 25/25 (100.0%) | 39.7% | 32/62 | 1695/2167 (78.2%) |
| doc inputs + heuristic | 26/41 (63.4%) | 19/25 (76.0%) | 42.2% | 28/62 | 659/2167 (30.4%) |

### sort

| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |
|---|---|---|---|---|---|
| keep-all (no debloating) | 0/55 (0.0%) | 0/159 (0.0%) | n/a | 0/51 | 0/7418 (0.0%) |
| coverage-only (Chisel-style) | 55/55 (100.0%) | 159/159 (100.0%) | 74.3% | 31/51 | 6448/7418 (86.9%) |
| random 50% (seed 691) | 28/55 (50.9%) | 79/159 (49.7%) | 73.8% | 28/51 | 3047/7418 (41.1%) |
| error-handling heuristic (RAZOR-style) | 44/55 (80.0%) | 130/159 (81.8%) | 74.7% | 24/51 | 4546/7418 (61.3%) |
| doc inputs (FIND) | 45/55 (81.8%) | 159/159 (100.0%) | 77.9% | 24/51 | 6415/7418 (86.5%) |
| doc inputs + heuristic | 35/55 (63.6%) | 130/159 (81.8%) | 78.8% | 16/51 | 4517/7418 (60.9%) |
