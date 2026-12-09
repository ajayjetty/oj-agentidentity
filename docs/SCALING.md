# Scaling

Measured 2026-12-09 on an Apple M5, made-up copies of the development world (eval/scale.py, runs/2026-12-09-scaling.txt):

| Grants | Keys | Load | Per decision, with the log write |
|---|---|---|---|
| 14 | 11 | 0.3 ms | 0.059 ms |
| 140 | 110 | 1.0 ms | 0.057 ms |
| 1,400 | 1,100 | 8.4 ms | 0.061 ms |

Lookups are by id, so a decision does not slow down with more grants. What breaks first, and the plan:

| At | Breaks | Plan |
|---|---|---|
| several gate processes | the seen-nonce set is per process, so a replay to another process would pass | a shared nonce store with expiry (not built) |
| very large logs | `verify` reads the whole file | daily log files, each chain starting from the last hash of the day before |
| many writers | one file, appended by one process | one log per gate process, merged by time for audit |
| 100x domains | longest-prefix match is a loop over domain paths | a prefix tree (not needed at the measured sizes) |
