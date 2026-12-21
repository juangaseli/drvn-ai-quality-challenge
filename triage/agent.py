"""Agent loop: call the model, run requested tools, validate, retry within bounds.

A run ends in exactly one of two states:
  - status "validated": every input failure is either classified with a validated
    label or listed as unclassified, and the Slack text is built from that.
  - status "failed": nothing usable was validated; the Slack text says the triage
    failed and asks for the raw report. No classifications are reported.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from starter.fake_llm import FakeLLM, LLMError, LLMTimeoutError, RateLimitError
from starter.history_tool import GET_TEST_HISTORY_SPEC, get_test_history

from .config import Config
from .prompt import PROMPT_VERSION, RETRY_NOTE, SYSTEM_PROMPT
from .validate import failure_key, validate_response

ROOT = Path(__file__).resolve().parent.parent


class TriageFailure(Exception):
    pass


def load_run(path: str | Path) -> dict:
    p = Path(path)
    try:
        run = json.loads(p.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise TriageFailure(f"cannot read run file {p}: {exc}") from exc
    if not isinstance(run, dict) or not isinstance(run.get("raw_failures"), list):
        raise TriageFailure(f"{p} has no raw_failures list")
    for f in run["raw_failures"]:
        if not isinstance(f, dict) or "test_file" not in f or "test_title" not in f:
            raise TriageFailure(f"{p} has a raw failure without test_file/test_title")
    if not run.get("date"):
        run["date"] = p.stem
    return run


class TriageAgent:
    def __init__(self, config: Config, llm: FakeLLM | None = None,
                 history_dir: str | Path | None = None, sleep=time.sleep):
        self.config = config
        self.llm = llm or FakeLLM(seed=config.seed, time_scale=config.time_scale)
        self.history_dir = Path(history_dir) if history_dir else ROOT / "fixtures" / "history"
        self.sleep = sleep

    # ------------------------------------------------------------------ public
    def run(self, run: dict) -> dict:
        failures = run["raw_failures"]
        date = run["date"]
        expected_keys = [failure_key(f) for f in failures]
        log: dict = {
            "attempts": 0, "model_calls": 0, "transient_retries": 0,
            "tool_rounds": 0, "tool_calls_executed": 0,
            "models_served": [], "repairs": [], "dropped_items": [],
            "invented_items": [], "rejected_responses": [], "events": [],
        }

        if not failures:
            return self._result(run, {}, log, status="validated")

        merged: dict = {}
        transient_left = self.config.max_transient_retries
        reason = "no answer yet"
        try:
            for attempt in range(1, self.config.max_attempts + 1):
                log["attempts"] = attempt
                pending = [f for f in failures if failure_key(f) not in merged]
                messages = self._initial_messages(pending, attempt, reason, len(failures))
                outcome, transient_left = self._attempt(messages, pending, date, log, transient_left)
                if outcome is None:
                    reason = log["rejected_responses"][-1] if log["rejected_responses"] else reason
                    continue
                for k, v in outcome.items():
                    merged.setdefault(k, v)
                if all(k in merged for k in expected_keys):
                    break
                missing = sum(1 for k in expected_keys if k not in merged)
                reason = f"{missing} input failure(s) were missing or invalid"
                log["events"].append(f"attempt {attempt}: {reason}")
        except TriageFailure as exc:
            reason = str(exc)

        if not merged:
            return self._result(run, {}, log, status="failed",
                                failure_reason=f"no valid model output after retries: {reason}")
        return self._result(run, merged, log, status="validated")

    # ---------------------------------------------------------------- internals
    @staticmethod
    def _initial_messages(pending, attempt, reason, total) -> list[dict]:
        text = "Nightly failures (JSON array):\n" + json.dumps(pending, indent=1)
        if attempt > 1:
            text += "\n\n" + RETRY_NOTE.format(reason=reason)
            if len(pending) < total:
                text += (" Only the failures listed above still need a classification; "
                         "return one for each of them.")
        return [{"role": "user", "content": text}]

    def _call(self, messages, log, transient_left):
        """One model call with bounded retries for transient errors."""
        backoff = 0.5
        while True:
            log["model_calls"] += 1
            try:
                resp = self.llm.complete(
                    system=SYSTEM_PROMPT, messages=messages,
                    model=self.config.model, tools=[GET_TEST_HISTORY_SPEC],
                )
            except RateLimitError as exc:
                if transient_left <= 0:
                    raise TriageFailure("rate limited and transient retries exhausted") from exc
                transient_left -= 1
                log["transient_retries"] += 1
                wait = min(max(float(exc.retry_after_s), 0.0), self.config.max_wait_s)
                log["events"].append(f"rate limited; waited {wait:.1f}s and retried")
                self.sleep(wait)
                continue
            except LLMTimeoutError as exc:
                if transient_left <= 0:
                    raise TriageFailure("timed out and transient retries exhausted") from exc
                transient_left -= 1
                log["transient_retries"] += 1
                log["events"].append(f"timeout; retried after {backoff:.1f}s")
                self.sleep(backoff)
                backoff *= 2
                continue
            except LLMError as exc:
                raise TriageFailure(f"non-retryable model error: {exc}") from exc
            if resp.model not in log["models_served"]:
                log["models_served"].append(resp.model)
            if resp.model != self.config.model:
                raise TriageFailure(
                    f"served model {resp.model!r} differs from configured {self.config.model!r}")
            return resp, transient_left

    def _attempt(self, messages, pending, date, log, transient_left):
        """Returns validated items for this attempt, or None if the answer was unusable."""
        tool_rounds = 0
        while True:
            resp, transient_left = self._call(messages, log, transient_left)
            if resp.finish_reason == "tool_use" or resp.tool_calls:
                if tool_rounds >= self.config.max_tool_rounds:
                    log["rejected_responses"].append("model kept requesting tools past the limit")
                    log["events"].append("tool loop limit reached; answer discarded")
                    return None, transient_left
                tool_rounds += 1
                log["tool_rounds"] += 1
                messages = messages + [{"role": "assistant", "tool_calls": resp.tool_calls}]
                for call in resp.tool_calls:
                    messages.append(self._execute_tool(call, pending, date, log))
                continue
            v = validate_response(resp.content, resp.finish_reason, pending)
            log["repairs"].extend(v.repairs)
            log["dropped_items"].extend(v.dropped)
            log["invented_items"].extend(v.invented)
            if not v.ok:
                log["rejected_responses"].append(v.reason)
                return None, transient_left
            return v.items, transient_left

    def _execute_tool(self, call: dict, pending, date, log) -> dict:
        call_id = call.get("id")
        name = call.get("name")
        args = call.get("arguments") or {}
        if name != "get_test_history":
            content = {"error": f"unknown tool {name!r}"}
        else:
            test_id = args.get("test_id")
            allowed = {f"{k[0]}::{k[1]}" for k in map(failure_key, pending)}
            if not isinstance(test_id, str) or test_id not in allowed:
                content = {"error": "test_id is not one of the failures in this request"}
            else:
                try:
                    nights = int(args.get("nights", 5))
                except (TypeError, ValueError):
                    nights = 5
                # before_date is forced to the run date: history never includes the
                # run itself or later nights, whatever the model asked for.
                content = get_test_history(test_id, before_date=date, nights=nights,
                                           history_dir=self.history_dir)
                log["tool_calls_executed"] += 1
        return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(content)}

    def _result(self, run, merged, log, status, failure_reason=None) -> dict:
        failures = run["raw_failures"]
        classifications, unclassified = [], []
        for f in failures:
            k = failure_key(f)
            if status == "validated" and k in merged:
                classifications.append(merged[k])
            else:
                unclassified.append({"test_file": k[0], "test_title": k[1]})

        counts = {label: 0 for label in ("real_bug", "environment", "flaky")}
        clusters: dict[str, int] = {}
        for c in classifications:
            counts[c["classification"]] += 1
            clusters[c["cluster"]] = clusters.get(c["cluster"], 0) + 1

        result = {
            "status": status,
            "run_id": run.get("run_id"),
            "date": run["date"],
            "prompt_version": PROMPT_VERSION,
            "model_configured": self.config.model,
            "models_served": log["models_served"],
            "total_failures": len(failures),
            "classified": len(classifications),
            "unclassified_count": len(unclassified),
            "counts": counts,
            "clusters": [{"name": n, "size": s} for n, s in clusters.items()],
            "classifications": classifications,
            "unclassified": unclassified,
            "failure_reason": failure_reason,
            "agent_log": {k: v for k, v in log.items()},
        }
        result["slack_summary"] = build_slack_summary(result)
        check_consistency(result)
        return result


def build_slack_summary(result: dict) -> str:
    """Built by code from validated data only. Never claims more than was validated."""
    date = result["date"]
    total = result["total_failures"]
    if result["status"] == "failed":
        return (f"Nightly triage {date}: FAILED. 0 of {total} failures classified "
                f"({result['failure_reason']}). Please read the raw Playwright report.")
    n = result["classified"]
    c = result["counts"]
    parts = [f"Nightly triage {date}: {total} failures, {n} classified, "
             f"{result['unclassified_count']} unclassified.",
             f"{len(result['clusters'])} clusters. {c['real_bug']} real bug, "
             f"{c['environment']} environment, {c['flaky']} flaky."]
    if result["unclassified"]:
        names = ", ".join(f"{u['test_file']}::{u['test_title']}" for u in result["unclassified"])
        parts.append(f"Not classified (review manually): {names}.")
    return " ".join(parts)


def check_consistency(result: dict) -> None:
    """Last guard: the numbers we report must add up to the input."""
    if result["classified"] + result["unclassified_count"] != result["total_failures"]:
        raise TriageFailure("internal inconsistency: classified + unclassified != total")
    if sum(result["counts"].values()) != result["classified"]:
        raise TriageFailure("internal inconsistency: label counts != classified")
    if sum(c["size"] for c in result["clusters"]) != result["classified"]:
        raise TriageFailure("internal inconsistency: cluster sizes != classified")
    keys = [(c["test_file"], c["test_title"]) for c in result["classifications"]]
    if len(keys) != len(set(keys)):
        raise TriageFailure("internal inconsistency: duplicate classification")
