# 04 — Changes

Defect numbers refer to 02-evidence.md: (1) any failure with a retry was labeled flaky, (2) failures disappeared and Slack did not say so, (3) on 2026-09-18 the Slack text disagreed with the agent's own JSON, (4) confidence did not separate the labels.

| # | Change (prompt or code) | Defect it addresses |
|---|---|---|
| 1 | Prompt: removed "If a test passed when it was retried, it is flaky" and replaced it with "a retry that passed does not by itself make a failure flaky" (triage/prompt.py, version triage-2.0, recorded in the output). | 1 |
| 2 | Code: offer get_test_history and execute the calls the model makes, always with before_date = the run date, so history never includes the run itself or later nights. The loop is bounded to 2 tool rounds per attempt. | 1 |
| 3 | Code: after validation, compare the classifications with the input raw_failures. Missing failures are re-asked (up to 3 attempts, asking only for the missing ones). If still missing, they are listed as unclassified and named in the Slack text. | 2 |
| 4 | Code: the Slack summary is built by code from the validated classifications, never taken from the model. It reports total failures, classified, and unclassified, and a final consistency check requires classified + unclassified = total and label counts = classified. | 2, 3 |
| 5 | Code: cluster sizes are recomputed from the validated classifications instead of trusting the model's cluster list. | 3 |
| 6 | Code: confidence is recorded but used for no decision and not shown in Slack. A bad confidence value is set to null instead of discarding the label. | 4 |
| 7 | Code: every model response is validated before use (see the contract table below). | 2, 3 |
| 8 | Code: the model is pinned in config (drvn-sim-1.0 by default, TRIAGE_MODEL or --model). The unpinned default alias is refused, and a response served by a different model than configured fails the run. | Not a §2 defect of the recorded output; required by Part B ("the model is a config decision"). It guards against the alias drift described in fake_llm.py. |
| 9 | Code: bounded retries for RateLimitError (waits retry_after_s, capped) and LLMTimeoutError (backoff), 3 transient retries per run. When retries run out, the run ends as an explicit failure. | Not a §2 defect; required by Part B resilience. |

Rows 8 and 9 are requirements of the challenge rather than fixes for a measured defect. I list them so the table is complete, but under the rule "changes you cannot tie to evidence do not count" they should not be counted as evidence-based changes.

## Contract: what happens to each kind of bad output

| Bad output | Decision |
|---|---|
| Rate limit (RateLimitError) | Retry, waiting retry_after_s (max 10 s), within the transient-retry budget; then fail loudly. |
| Timeout (LLMTimeoutError) | Retry with backoff, within the budget; then fail loudly. |
| Other API error (LLMError, e.g. unknown model) | Fail loudly, no retry. |
| Truncated output (finish_reason=length) | Retry (new attempt); if every attempt is truncated, fail loudly. |
| Not parseable JSON | Retry; then fail loudly. |
| Complete JSON wrapped in code fences or with leading/trailing prose | Repair: extract the JSON object. |
| Top-level JSON array instead of object | Repair: treat it as the classifications list. |
| Missing or invalid classifications list | Retry; then fail loudly. |
| Classification with wrong casing or spacing (Real Bug, FLAKY) | Repair: normalize to real_bug, flaky, environment. |
| Classification that is not one of the three labels | Drop that item; the failure stays missing and is re-asked, then marked unclassified. |
| Confidence as a numeric string | Repair: convert to a number. |
| Confidence missing, non-numeric, or outside 0-1 | Repair: set to null (confidence drives no decision). |
| Missing cluster | Repair: set to unclustered. |
| Invented test (not in the input, e.g. a title with " (retry)") | Drop the item and log it. |
| Duplicate classification for the same test | Repair: keep the first, ignore the rest. |
| Input failures missing from the answer | Retry asking only for the missing ones; after the last attempt mark them unclassified and say so in Slack. |
| Response with no valid classification at all | Retry; if no attempt produced anything valid, fail loudly. |
| Model keeps requesting tools past 2 rounds | Discard that answer and retry; if nothing valid was ever obtained, fail loudly. |
| Served model differs from the configured model | Fail loudly. |

A run ends either as status "validated" (exit 0) or status "failed" (exit 2). On failure the Slack text says the triage failed, that 0 failures were classified, and asks to read the raw report.
