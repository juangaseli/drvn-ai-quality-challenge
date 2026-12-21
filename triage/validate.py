"""Contract checks for one model response.

Outcome of validate_response():
  - ok=True  : items holds validated classifications keyed by (test_file, test_title)
  - ok=False : the whole response is unusable; reason says why and the caller retries

Per-item problems never abort the response; the item is dropped and the failure it
referred to stays missing (counted as unclassified unless a later attempt fills it).
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

LABELS = ("real_bug", "flaky", "environment")
_LABEL_ALIASES = {
    "real bug": "real_bug", "realbug": "real_bug",
    "flaky": "flaky",
    "environment": "environment", "env": "environment",
}

Key = tuple[str, str]


@dataclass
class ValidationResult:
    ok: bool
    reason: str = ""
    items: dict[Key, dict] = field(default_factory=dict)
    repairs: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    invented: list[str] = field(default_factory=list)


def failure_key(f: dict) -> Key:
    return (str(f.get("test_file", "")), str(f.get("test_title", "")))


def extract_json(text: str) -> tuple[object | None, str | None]:
    """Return (object, repair_note). Finds the JSON object/array in the text,
    which also strips code fences and leading/trailing prose."""
    if not isinstance(text, str) or not text.strip():
        return None, None
    stripped = text.strip()
    try:
        return json.loads(stripped), None
    except json.JSONDecodeError:
        pass
    dec = json.JSONDecoder()
    for i, ch in enumerate(stripped):
        if ch not in "{[":
            continue
        try:
            obj, _end = dec.raw_decode(stripped[i:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "classifications" in obj:
            return obj, "extracted JSON object from surrounding text/fences"
        if isinstance(obj, list):
            return obj, "extracted JSON array from surrounding text/fences"
    return None, None


def normalize_label(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    v = re.sub(r"[\s_\-]+", " ", value.strip().lower())
    return _LABEL_ALIASES.get(v)


def coerce_confidence(value: object) -> tuple[float | None, bool]:
    """Return (confidence or None, was_repaired). None means unusable."""
    repaired = False
    if isinstance(value, str):
        try:
            value = float(value.strip())
            repaired = True
        except ValueError:
            return None, False
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, False
    value = float(value)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        return None, False
    return value, repaired


def validate_response(content: str | None, finish_reason: str,
                      expected: list[dict]) -> ValidationResult:
    if finish_reason == "length":
        return ValidationResult(False, "response truncated (finish_reason=length)")
    if content is None:
        return ValidationResult(False, "empty response")

    obj, note = extract_json(content)
    if obj is None:
        return ValidationResult(False, "response is not parseable JSON (possibly truncated)")

    res = ValidationResult(True)
    if note:
        res.repairs.append(note)

    if isinstance(obj, list):
        raw_items = obj
        res.repairs.append("top-level array treated as the classifications list")
    elif isinstance(obj, dict):
        raw_items = obj.get("classifications")
    else:
        return ValidationResult(False, "JSON is neither an object nor an array")

    if not isinstance(raw_items, list):
        return ValidationResult(False, "missing or invalid 'classifications' list")

    expected_keys = {failure_key(f) for f in expected}

    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            res.dropped.append(f"item {idx}: not an object")
            continue
        key = (item.get("test_file"), item.get("test_title"))
        if not all(isinstance(k, str) for k in key):
            res.dropped.append(f"item {idx}: missing test_file/test_title")
            continue
        if key not in expected_keys:
            res.invented.append(f"{key[0]}::{key[1]}")
            continue
        label_in = item.get("classification")
        label = normalize_label(label_in)
        if label is None:
            res.dropped.append(f"{key[0]}::{key[1]}: invalid classification {label_in!r}")
            continue
        if label_in != label:
            res.repairs.append(
                f"{key[0]}::{key[1]}: normalized classification {label_in!r} -> {label}")
        conf_in = item.get("confidence")
        conf, repaired = coerce_confidence(conf_in)
        if conf is None:
            # Confidence drives no decision (see defect 4), so a bad value is recorded
            # as null instead of throwing away a usable label.
            res.repairs.append(f"{key[0]}::{key[1]}: unusable confidence {conf_in!r} set to null")
        elif repaired:
            res.repairs.append(f"{key[0]}::{key[1]}: coerced confidence {conf_in!r} to number")
        cluster = item.get("cluster")
        if not isinstance(cluster, str) or not cluster.strip():
            cluster = "unclustered"
            res.repairs.append(f"{key[0]}::{key[1]}: missing cluster set to 'unclustered'")
        rationale = item.get("rationale")
        if not isinstance(rationale, str):
            rationale = ""
        if key in res.items:
            res.repairs.append(f"{key[0]}::{key[1]}: duplicate classification ignored")
            continue
        res.items[key] = {
            "test_file": key[0],
            "test_title": key[1],
            "cluster": cluster.strip(),
            "classification": label,
            "confidence": conf,
            "rationale": rationale,
        }

    if not res.items:
        res.ok = False
        res.reason = "no valid classification matched an input failure"
    return res
