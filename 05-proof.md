# 05 — Proof

Eval: python evals/run_eval.py --seed 42. Gold set: 14 failures I labeled myself in evals/gold.jsonl, across 5 runs.

Result at seed 42:

| metric | original | rebuilt | threshold |
|---|---|---|---|
| real_bug recall | 0.43 (3/7) | 0.71 (5/7) | 0.50 |
| coverage | 0.71 (10/14) | 1.00 (14/14) | 0.90 |
| valid-output rate | 0.20 (1/5) | 1.00 (5/5) | 1.00 |
| accuracy (extra) | 0.43 (6/14) | 0.79 (11/14) | - |

Thresholds passed, exit code 0.

Definitions. Coverage: gold failures that received one of the three labels, divided by gold failures. Valid-output rate: share of the 5 runs that contain gold failures whose output is complete. For the original, complete means every raw failure is classified exactly once with a known label. For the rebuilt agent, it means status "validated" and classified + unclassified = total failures.

## What the eval proves, and what it doesn't

It proves, on these 14 failures, that the rebuilt agent returns a validated answer for every gold failure (coverage 1.00) and that each of the 5 runs ends complete (valid-output rate 1.00). The original output missed 4 of the 14 gold failures, all on runs where it dropped failures, and 4 of those 5 runs were incomplete. It also shows that the 2026-09-18 payment failure is now real_bug instead of flaky.

It does not prove accuracy in general. The 14 labels are my own judgments, picked partly because they were easy to defend, and 7 of them are real bugs. It does not measure precision: a system that labels everything real_bug would get recall 1.00. Recall depends on the fake model's heuristics and on the seed. Over seeds 42-61, 19 seeds gave 5/7 and one seed gave 3/7 (0.43), so the 0.50 recall threshold is only guaranteed for seed 42. Two gold real bugs that the original dropped (2026-08-17 SMS and 2026-09-16 expired token, both HTTP 500) are now classified, but as environment, because the fake model maps server errors on write endpoints to environment. Coverage went up; those two labels are still wrong.

The valid-output and unclassified paths were also checked by injecting faults (a model that always times out, always truncates, always asks for tools, or always omits one failure). Those checks are not part of the committed eval.

## What result would make me revert

- Any run that ends with a summary claiming more than was validated, or a silent partial result. That is the failure the rebuild exists to prevent.
- Coverage on the gold set below 0.90, or valid-output rate below 1.00, at the fixed seed.
- Real-bug recall below the original agent's 0.43 at the fixed seed, which would mean the rebuild hides real bugs more often than before.
- A crash or a non-explicit exit on a transient error.

## What the fix probably made worse

- Cost and latency: the tool loop and the re-asks add model calls. On 2026-09-18 with seed 42 the run took 2 calls; with retries it takes more.
- More noise for the team: failures that cannot be classified are now listed as unclassified, and a failed run produces a failure message. That is louder than the old summary, on purpose.
- More real_bug calls from history: the fake model marks a retried test as real_bug when it failed on 3 or more of the previous nights, whatever the error. On 2026-09-18, booking/multileg.spec.ts::should price multi-leg itinerary 8 (connection refused, which I labeled environment) came back real_bug with "Recurring: failed 5 of the last 5 nights". Recurring infrastructure failures can now be reported as product bugs.
- The Slack text is longer when there are unclassified failures, because it names them.
