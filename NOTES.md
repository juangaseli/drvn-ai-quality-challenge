# NOTES

## What works
The agent command, response validation, completeness checks, bounded retries, the pinned model, the bounded tool loop, a gold set of 14 failures, the eval, and the CI workflow. The eval passes its thresholds at seed 42.

## What I left out or would revisit
- Gold labels: two are low-confidence judgments. I labeled `booking/groups.spec.ts::should handle group booking case 3` as environment (a timeout waiting for /dashboard, which could be a product hang), and `booking/multileg.spec.ts::should price multi-leg itinerary 5` as flaky (a detached DOM error with no retry).
- Seed sensitivity: the recall threshold (0.50) fails on 1 of seeds 42-61. CI uses only seed 42, the fixed seed the challenge asks for.
- Known misses: two gold real bugs with HTTP 500 (2026-08-17 SMS and 2026-09-16 expired token) are now classified, but as environment, because the fake model maps server errors to environment.
- Rows 8 and 9 of 04-changes.md (pinned model, bounded retries) are challenge requirements, not fixes tied to a defect measured in section 2.
- Tests: I did not commit unit tests. I checked the failure paths by hand, injecting timeouts, truncated answers, endless tool calls, and omitted failures.


- Small change to check that the GitHub Actions workflow runs on pull requests.