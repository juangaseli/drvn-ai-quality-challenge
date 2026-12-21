# 01 — First read

## 1. A retry that passes is forced to "flaky" (prompt rule, not the model)

The prompt says: "If a test passed when it was retried, it is flaky." That rule treats a retry success as proof that the failure was not a real defect. A real bug can still pass on retry: a race, a double submit, or a payment captured twice can fail once and pass the next time. The story already describes a payment defect classified as flaky with confidence 0.91, so this rule is the first place I would look.

**Confirm:** failures whose input shows a retry that passed (`retry_count > 0`, or a retry status of passed) are classified `flaky`, including cases whose error text describes an application fault (assertion on a business result, duplicate charge, wrong state). The rationale repeats the retry rule instead of the error.

**Rule out:** retried failures are split across `real_bug`, `flaky`, and `environment` according to the error, or retried failures classified `flaky` are ones whose history shows intermittent passes and fails rather than a consistent product defect.

## 2. The Slack summary can report less than the run, and nobody checks it (not about the model - design)

The prompt asks the model for JSON with clusters and classifications. It never defines `slack_summary`, and it never says the output must cover every failure in the input. "Always assign every failure to a cluster" is an instruction to the model, not a check on what gets posted. The story's morning summary says "26 failures explained" for a run of 38 failures, which is consistent with a summary that drops failures.

**Confirm:** `failures_accounted_for` is lower than `total_failures` on some runs, or `slack_summary` quotes counts that do not match `total_failures`, the classifications, or the cluster sizes. Input tests missing from `classifications`.

**Rule out:** on every run, every raw failure appears exactly once in `classifications`, cluster sizes add up to that count, and the Slack text uses those same numbers.

## 3. Confidence is asked for, but never defined, and history is never offered

The prompt says to include a confidence from 0.0 to 1.0 "so the team knows how sure you are", but it gives no rubric and no threshold for acting on it. It also never tells the model to look at previous nights, even though a history tool exists for Part B. A single night cannot separate a flaky test from a real regression, so a high confidence number can be decoration.

**Confirm:** confidence is high and narrow (for example mostly above 0.8) regardless of classification, including on `flaky` calls for tests that later escaped to production. Rationales do not mention previous nights.

**Rule out:** confidence varies with the evidence, low confidence shows up on ambiguous failures, and rationales refer to prior results or to specific error signals.