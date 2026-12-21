# 02 — Evidence

## Defect 1 — Any failure with a retry is labeled flaky

**What it is.** The prompt rule "If a test passed when it was retried, it is flaky" is applied as a hard override. The error itself is ignored.

**Evidence.** Of 571 classified failures, 252 have `retry_count > 0`. All 252 are `flaky`. None of those 252 is `real_bug` or `environment`. The other 319 classified failures have `retry_count == 0`, and none of them is `flaky`.

When there is no retry, the label follows the error family:

| Error family, `retry_count == 0` | Label | Count |
|---|---|---|
| assertion (`expect(...)`) | `real_bug` | 65 |
| timeout | `environment` | 158 |
| detached DOM | `environment` | 75 |
| connection refused | `environment` | 21 |

So an assertion failure is a real bug only if it was not retried. The same assertion after a retry is flaky.

The payment defect is one of those cases. On 2026-09-18, `payment/checkout.spec.ts::should capture card payment` failed with `Expected: 200, Received: 500`, `retry_count` 1, and was classified `flaky` with confidence 0.91. The rationale is "Passed on a retry, treated as intermittent." That is IT-3471, "Card payment captured twice on retry", reported the same day.

**Predicted in §1?** Yes, prediction 1.

**Cost.** A product failure that happens to pass on retry is reported as "not a real problem". That is the path by which a payment bug reached production while the morning summary called it flaky.

## Defect 2 — Failures disappear, and the Slack summary does not say so

**What it is.** Some raw failures are missing from the agent's output. The summary reports the smaller number as if the run were fully explained.

**Evidence.** Across 30 runs the input has 595 failures and the output has 571 classifications. 24 failures are missing, on 7 runs:

| Date | `total_failures` | In output | Missing |
|---|---|---|---|
| 2026-08-11 | 11 | 7 | 4 |
| 2026-08-17 | 9 | 5 | 4 |
| 2026-08-26 | 7 | 5 | 2 |
| 2026-08-28 | 10 | 6 | 4 |
| 2026-09-01 | 31 | 27 | 4 |
| 2026-09-09 | 25 | 23 | 2 |
| 2026-09-16 | 35 | 31 | 4 |

On each of those runs, `failures_accounted_for` equals the output count, and `slack_summary` ends with that same smaller number plus "failures explained". It never mentions the gap against `total_failures`. Example: 2026-09-16 has 35 failures, and Slack says "31 failures explained."

Two of the missing failures are linked to bugs that later escaped:

- 2026-08-11 dropped `booking/quote.spec.ts::should apply corporate rate card` (IT-3312, reported 2026-08-21).
- 2026-08-28 and 2026-09-01 dropped `portal/login.spec.ts::should authenticate VIP account` (IT-3390, reported 2026-09-02).
- 2026-08-17 dropped `dispatch/notify.spec.ts::should send assignment SMS` (IT-3455, reported 2026-09-15).

**Predicted in §1?** Yes, prediction 2. I predicted a summary that can claim less than the run. I did not predict the exact 7 dates.

**Cost.** The team reads "explained" as complete. A failure that never appears cannot be investigated that morning.

## Defect 3 — On 2026-09-18 the Slack text disagrees with the agent's own JSON

**What it is.** Even when every failure is present in the JSON, the posted summary can still under-count.

**Evidence.** 2026-09-18 has `total_failures` 27, `failures_accounted_for` 27, and 27 classifications: 5 `real_bug`, 13 `environment`, 9 `flaky`. The Slack text is:

> 3 clusters. 5 real bug, 13 environment, 8 flaky. 26 failures explained.

That is one flaky failure short, and one failure short overall. The cluster sizes are 15 + 8 + 3 = 26, while the classifications assigned to "Assertion mismatches in booking flow" are 16, not 15. This is the only run where the Slack counts differ from the classification list. The other 29 runs match their own classification counts, including the 7 runs that had already dropped failures before the summary was written.

The challenge story says that morning's run had 38 failures and quotes this same Slack sentence. The file for 2026-09-18 records 27 failures, not 38. I am using the file.

**Predicted in §1?** Partly. Prediction 2 said the summary can diverge from the classifications. I did not predict that this would happen on a run whose JSON was complete.

**Cost.** The one morning in the story, the channel was told 8 flaky and 26 explained, while the recorded output had 9 flaky and 27 classified. The payment failure classified flaky that day is inside that mismatch only if it is the missing flaky count; I did not prove which item the summary omitted.

## Defect 4 — Confidence does not separate the labels

**What it is.** Every confidence is between 0.83 and 0.92, and the three labels have almost the same average.

**Evidence.** 571 scores, minimum 0.83, maximum 0.92. Means: `flaky` 0.874 (n=252), `real_bug` 0.872 (n=65), `environment` 0.873 (n=254). The payment failure called flaky on 2026-09-18 has 0.91, inside the same band as real-bug calls.

**Predicted in §1?** Yes, prediction 3.

**Cost.** A high score looks like a reason to trust the label. It is not. The team cannot use 0.91 to decide that a flaky call is safe to ignore.

## Which defect matters most

Defect 1. It is true of every retried failure, not of a few runs, and it is the classification on the payment test the day IT-3471 was reported. Defect 2 hides failures entirely, which is also serious, but it affects 24 of 595 failures. Defect 1 affects all 252 retried failures and turns assertion failures into flaky ones.