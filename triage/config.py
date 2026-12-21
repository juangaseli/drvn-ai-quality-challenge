"""Configuration. The model is chosen here, never by the unpinned default alias.

Precedence: CLI flag > environment variable > default below.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from starter.fake_llm import KNOWN_MODELS

# Pinned on purpose. Omitting the model makes the fake use its "default" alias,
# which silently moves to drvn-sim-1.1 after 25 calls.
DEFAULT_MODEL = "drvn-sim-1.0"


class ConfigError(Exception):
    pass


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc


@dataclass(frozen=True)
class Config:
    model: str = DEFAULT_MODEL
    seed: int = 42
    max_attempts: int = 3            # model answers requested per run (initial + re-asks)
    max_transient_retries: int = 3   # extra tries for rate limits / timeouts, per run
    max_tool_rounds: int = 2         # tool-call rounds per attempt
    max_wait_s: float = 10.0         # cap on a single rate-limit wait
    time_scale: float = 0.05         # fraction of simulated latency the fake sleeps

    def validate(self) -> "Config":
        if self.model not in KNOWN_MODELS:
            raise ConfigError(
                f"model must be pinned to one of {', '.join(KNOWN_MODELS)}; got {self.model!r}"
            )
        if self.max_attempts < 1 or self.max_transient_retries < 0 or self.max_tool_rounds < 0:
            raise ConfigError("retry and tool-round limits must be non-negative, attempts >= 1")
        return self


def load_config(model: str | None = None, seed: int | None = None) -> Config:
    cfg = Config(
        model=model or os.environ.get("TRIAGE_MODEL") or DEFAULT_MODEL,
        seed=seed if seed is not None else _int("TRIAGE_SEED", 42),
        max_attempts=_int("TRIAGE_MAX_ATTEMPTS", 3),
        max_transient_retries=_int("TRIAGE_MAX_TRANSIENT_RETRIES", 3),
        max_tool_rounds=_int("TRIAGE_MAX_TOOL_ROUNDS", 2),
        max_wait_s=_float("TRIAGE_MAX_WAIT_S", 10.0),
    )
    return cfg.validate()
