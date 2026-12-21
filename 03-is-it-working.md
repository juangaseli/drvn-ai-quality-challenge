# 03 — Is it working?

## One measurement without labels: coverage

Coverage here is the share of raw failures that appear in the agent's classifications.

- Input failures: 595
- Classifications: 571
- Coverage: 571 / 595 = **96.0%**
- Runs that dropped at least one failure: **7 / 30**

This does not say whether the labels are right. It only says the output is not a complete account of the input. A summary that says "failures explained" is measuring the output against itself, not against the run.

## What the six escaped bugs can show

Five of the six linked tests do fail in these nightlies. Before or on the report date, none of those five was consistently `real_bug`:

| Jira | Reported | Linked test, on or before the report |
|---|---|---|
| IT-3312 | 2026-08-21 | dropped once, flaky 4 times, environment once; never `real_bug` |
| IT-3390 | 2026-09-02 | flaky 5, environment 4, dropped 2, `real_bug` 1 |
| IT-3418 | 2026-09-09 | flaky 4, environment 4; never `real_bug` |
| IT-3455 | 2026-09-15 | flaky 6, environment 7, dropped 1, `real_bug` 2 |
| IT-3471 | 2026-09-18 | flaky 6, environment 9, `real_bug` 3; on the report date, flaky at 0.91 |
| IT-3466 | 2026-09-17 | the linked test `booking/groups.spec.ts::should apply group discount for 10+ passengers` does not appear in any of the 30 runs |

They can show that failures tied to later production bugs were often labeled flaky or environment, dropped, or, for IT-3466, never present. The 2026-09-18 payment case is the clearest single example.

They cannot show the agent's accuracy. There is no label for the other failures, and this file only lists defects that were later found in production. A linked test also fails with several different errors across nights (timeouts, detached DOM, connection refused, assertions), so a failure of that test is not automatically the production defect. IT-3466 may be a missing or passing test, not a bad classification. Six cases are too few, and too selected, to estimate recall.