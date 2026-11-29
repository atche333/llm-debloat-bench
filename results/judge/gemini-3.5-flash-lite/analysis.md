# LLM judgment analysis: gemini-3.5-flash-lite

Units judged: 533; all samples agree on 490 (91.9%); mean majority share 0.976; invalid replies 6/2664.

## Majority answer vs ground truth (labeled units)

| truth | keep | remove | uncertain |
|---|---|---|---|
| needed | 128 | 24 | 0 |
| removable | 38 | 155 | 0 |

Accuracy on units with a keep/remove majority: 0.82

## Calibration

| mean confidence | units | accuracy |
|---|---|---|
| 0.0-0.7 | 0 | None |
| 0.7-0.8 | 0 | None |
| 0.8-0.9 | 8 | 0.25 |
| 0.9-1.0 | 337 | 0.834 |

## Needed units the LLM said to remove, by kind of code

| kind of code | wrongly removed / needed |
|---|---|
| other logic | 17/97 |
| out-of-memory handling | 2/13 |
| locale / collation | 0/4 |
| error message / file-name quoting | 0/8 |
| other error reporting | 4/20 |
| I/O and write-error handling | 1/10 |
