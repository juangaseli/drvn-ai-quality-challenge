"""Usage:
  python -m triage run <run.json> [--out triage_output.json] [--model drvn-sim-1.0] [--seed 42]

Writes the validated triage JSON to --out (default triage_output.json) and prints
the Slack summary text to stdout. Nothing is posted anywhere.

Exit codes: 0 validated result, 2 explicit failure, 1 bad input or configuration.
"""

from __future__ import annotations

import argparse
import json
import sys

from .agent import TriageAgent, TriageFailure, build_slack_summary, load_run
from .config import ConfigError, load_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m triage")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="triage one nightly run file")
    run_p.add_argument("run_file")
    run_p.add_argument("--out", default="triage_output.json")
    run_p.add_argument("--model", default=None, help="pinned model (default from config)")
    run_p.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)

    try:
        config = load_config(model=args.model, seed=args.seed)
        run = load_run(args.run_file)
    except (ConfigError, TriageFailure) as exc:
        print(f"Triage could not start: {exc}", file=sys.stderr)
        return 1

    try:
        result = TriageAgent(config).run(run)
    except TriageFailure as exc:
        result = {
            "status": "failed", "date": run.get("date"), "total_failures": len(run["raw_failures"]),
            "classified": 0, "unclassified_count": len(run["raw_failures"]),
            "classifications": [], "failure_reason": str(exc),
        }
        result["slack_summary"] = build_slack_summary(result)

    with open(args.out, "w") as fh:
        json.dump(result, fh, indent=2)
    print(result["slack_summary"])
    print(f"[triage JSON written to {args.out}; status={result['status']}]", file=sys.stderr)
    return 0 if result["status"] == "validated" else 2


if __name__ == "__main__":
    sys.exit(main())
