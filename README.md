# Nightly triage agent (rebuilt)

Requires Python 3.11+. Standard library only, so there is nothing to install (`requirements.txt` is empty).
Run the agent on one night: `python -m triage run fixtures/history/2026-09-18.json`
It writes `triage_output.json`, prints the Slack summary, and posts nothing. Exit 0 means validated, exit 2 means an explicit failure.
Model and seed: `TRIAGE_MODEL` (default `drvn-sim-1.0`, pinned) and `TRIAGE_SEED` (default 42), or `--model` / `--seed`.
Run the eval: `python evals/run_eval.py --seed 42`. It exits 1 if a threshold fails.
Check other seeds: `python evals/run_eval.py --seed 42 --seeds 20`.
CI: `.github/workflows/eval.yml` runs the eval on pull requests.
Docs: `01`–`03` diagnosis, `04-changes.md` changes, `05-proof.md` proof, `NOTES.md` limits.