"""Score (a) the original agent's recorded output and (b) the rebuilt agent against evals/gold.jsonl.

Usage: python evals/run_eval.py [--seed 42] [--seeds N] [--json evals/eval_report.json]

Metrics (gold set only, except run validity which uses the whole run):
  real_bug recall          gold items labeled real_bug that the system labeled real_bug / gold real_bug items
  coverage                 gold items that got one of the three labels / gold items
  valid-output rate        runs (dates that contain gold items) whose output is usable and complete:
      original: every raw failure is classified exactly once, with a known label
      rebuilt : status "validated" and classified + unclassified == total_failures
  accuracy                 gold items whose label matches (extra, not required)
  explicit failures        rebuilt runs that ended in status "failed" (reported, counted as invalid)

--seeds N repeats the rebuilt agent with seeds seed..seed+N-1 and reports the worst seed.
Exit code 1 if any threshold fails on the primary seed or on the worst of the repeated seeds.
Offline, standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from starter.fake_llm import FakeLLM  # noqa: E402
from triage.agent import TriageAgent, load_run  # noqa: E402
from triage.config import load_config  # noqa: E402
from triage.validate import LABELS, normalize_label  # noqa: E402

# Thresholds. Chosen for behaviour around the model (coverage, validity), not for
# model accuracy: recall is set below the original agent's so a regression is caught
# without rewarding prompt tuning against the fake. See 05-proof.md.
THRESHOLDS = {
    "real_bug_recall": 0.50,
    "coverage": 0.90,
    "valid_output_rate": 1.00,
}


def load_gold(path: Path) -> tuple[list[dict], str]:
    gold, how = [], ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            how = how or line.lstrip("# ").strip()
            continue
        gold.append(json.loads(line))
    if len(gold) < 10:
        raise SystemExit(f"gold set has {len(gold)} items; at least 10 required")
    return gold, how


def key(item: dict) -> tuple[str, str, str]:
    return (item["date"], item["test_file"], item["test_title"])


def original_outputs(dates: list[str]) -> tuple[dict, dict]:
    labels, valid = {}, {}
    for d in dates:
        run = json.loads((ROOT / "fixtures" / "history" / f"{d}.json").read_text())
        raw = [(f["test_file"], f["test_title"]) for f in run["raw_failures"]]
        seen = []
        for c in run.get("classifications", []):
            k = (c.get("test_file"), c.get("test_title"))
            lab = normalize_label(c.get("classification"))
            if k in raw and lab in LABELS:
                labels[(d, *k)] = lab
                seen.append(k)
        valid[d] = len(seen) == len(raw) and len(set(seen)) == len(raw)
    return labels, valid


def rebuilt_outputs(dates: list[str], seed: int) -> tuple[dict, dict, dict]:
    labels, valid, status = {}, {}, {}
    cfg = load_config(seed=seed)
    for d in dates:
        run = load_run(ROOT / "fixtures" / "history" / f"{d}.json")
        agent = TriageAgent(cfg, llm=FakeLLM(seed=seed, time_scale=0.0))
        res = agent.run(run)
        status[d] = res["status"]
        valid[d] = (res["status"] == "validated"
                    and res["classified"] + res["unclassified_count"] == res["total_failures"]
                    and res["classified"] == len(res["classifications"]))
        for c in res["classifications"]:
            labels[(d, c["test_file"], c["test_title"])] = c["classification"]
    return labels, valid, status


def score(gold: list[dict], labels: dict, valid: dict) -> dict:
    real = [g for g in gold if g["label"] == "real_bug"]
    hits = sum(1 for g in real if labels.get(key(g)) == "real_bug")
    covered = sum(1 for g in gold if labels.get(key(g)) in LABELS)
    correct = sum(1 for g in gold if labels.get(key(g)) == g["label"])
    return {
        "real_bug_recall": hits / len(real) if real else None,
        "real_bug_hits": f"{hits}/{len(real)}",
        "coverage": covered / len(gold),
        "coverage_hits": f"{covered}/{len(gold)}",
        "valid_output_rate": sum(valid.values()) / len(valid) if valid else None,
        "valid_runs": f"{sum(valid.values())}/{len(valid)}",
        "accuracy": correct / len(gold),
        "accuracy_hits": f"{correct}/{len(gold)}",
    }


def fmt(v) -> str:
    return "n/a" if v is None else f"{v:.2f}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--seeds", type=int, default=1, help="repeat rebuilt agent over N consecutive seeds")
    ap.add_argument("--gold", default=str(ROOT / "evals" / "gold.jsonl"))
    ap.add_argument("--json", default=None, help="optional path to write the full report")
    args = ap.parse_args()

    gold, how = load_gold(Path(args.gold))
    dates = sorted({g["date"] for g in gold})

    o_labels, o_valid = original_outputs(dates)
    original = score(gold, o_labels, o_valid)

    per_seed = {}
    statuses = {}
    for s in range(args.seed, args.seed + max(1, args.seeds)):
        r_labels, r_valid, st = rebuilt_outputs(dates, s)
        per_seed[s] = score(gold, r_labels, r_valid)
        statuses[s] = st
    rebuilt = per_seed[args.seed]

    print(f"Gold items: {len(gold)} across {len(dates)} runs ({', '.join(dates)}). Seed: {args.seed}")
    if how:
        print(f"{how}")
    print()
    header = f"{'metric':<22}{'original':>10}{'rebuilt':>10}{'threshold':>11}"
    print(header)
    print("-" * len(header))
    for m in ("real_bug_recall", "coverage", "valid_output_rate", "accuracy"):
        th = THRESHOLDS.get(m)
        print(f"{m:<22}{fmt(original[m]):>10}{fmt(rebuilt[m]):>10}{(fmt(th) if th is not None else '-'):>11}")
    print()
    print(f"real_bug hits     original {original['real_bug_hits']}, rebuilt {rebuilt['real_bug_hits']}")
    print(f"coverage          original {original['coverage_hits']}, rebuilt {rebuilt['coverage_hits']}")
    print(f"valid runs        original {original['valid_runs']}, rebuilt {rebuilt['valid_runs']}")
    print(f"accuracy          original {original['accuracy_hits']}, rebuilt {rebuilt['accuracy_hits']}")
    failed = [d for d, s in statuses[args.seed].items() if s == "failed"]
    print(f"rebuilt explicit failures: {len(failed)}{' (' + ', '.join(failed) + ')' if failed else ''}")

    print()
    print("Per gold item (original -> rebuilt):")
    r_labels, _, _ = rebuilt_outputs(dates, args.seed)
    for g in gold:
        k = key(g)
        print(f"  {g['date']} {g['test_file']}::{g['test_title']} | gold={g['label']} | "
              f"original={o_labels.get(k, 'missing')} | rebuilt={r_labels.get(k, 'unclassified')}")

    worst = {m: min(v[m] for v in per_seed.values()) for m in THRESHOLDS}
    if args.seeds > 1:
        print()
        print(f"Rebuilt over seeds {args.seed}..{args.seed + args.seeds - 1}, worst value: "
              + ", ".join(f"{m}={fmt(worst[m])}" for m in THRESHOLDS))

    problems = []
    for m, th in THRESHOLDS.items():
        if rebuilt[m] is None or rebuilt[m] < th:
            problems.append(f"{m} {fmt(rebuilt[m])} < {th:.2f} (seed {args.seed})")
        if args.seeds > 1 and worst[m] < th:
            problems.append(f"{m} worst {fmt(worst[m])} < {th:.2f} across seeds")
    print()
    if problems:
        print("THRESHOLDS FAILED: " + "; ".join(problems))
        rc = 1
    else:
        print("THRESHOLDS PASSED")
        rc = 0

    if args.json:
        Path(args.json).write_text(json.dumps({
            "seed": args.seed, "original": original, "rebuilt": rebuilt,
            "per_seed": {str(k): v for k, v in per_seed.items()},
            "thresholds": THRESHOLDS, "passed": rc == 0,
        }, indent=2))
    return rc


if __name__ == "__main__":
    sys.exit(main())
