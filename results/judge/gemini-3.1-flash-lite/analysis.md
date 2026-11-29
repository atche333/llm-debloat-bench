# LLM judgment analysis: gemini-3.1-flash-lite

Units judged: 458; all samples agree on 441 (96.3%); mean majority share 0.99; invalid replies 1/2286.

## Majority answer vs ground truth (labeled units)

| truth | keep | remove | uncertain |
|---|---|---|---|
| needed | 123 | 29 | 0 |
| removable | 34 | 159 | 0 |

Accuracy on units with a keep/remove majority: 0.817

## Calibration

| mean confidence | units | accuracy |
|---|---|---|
| 0.0-0.7 | 0 | None |
| 0.7-0.8 | 0 | None |
| 0.8-0.9 | 1 | 1.0 |
| 0.9-1.0 | 344 | 0.817 |

## Needed units the LLM said to remove, by kind of code

| kind of code | wrongly removed / needed |
|---|---|
| other logic | 16/97 |
| out-of-memory handling | 5/13 |
| locale / collation | 0/4 |
| error message / file-name quoting | 2/8 |
| other error reporting | 5/20 |
| I/O and write-error handling | 1/10 |
