"""Configuration loading. Fails loud, never falls back.

A tool that silently substitutes defaults for a malformed rule file reports
confident numbers derived from rules nobody wrote. Every load error raises.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class ConfigError(Exception):
    """A configuration file is missing, malformed, or incomplete."""


@dataclass(frozen=True)
class PathClass:
    name: str
    severity: str
    globs: tuple[str, ...]


@dataclass(frozen=True)
class Signals:
    coverage_floor: float
    trailer_keys: tuple[str, ...]
    agent_identities: dict[str, tuple[str, ...]]
    bot_patterns: tuple[str, ...]
    bot_message_prefixes: tuple[str, ...]


VALID_SEVERITIES = ("critical", "high", "medium", "low")


def _read(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"malformed TOML in {path}: {exc}") from exc


def load_signals(path: Path) -> Signals:
    raw = _read(path)

    floor = raw.get("coverage_floor")
    if not isinstance(floor, (int, float)):
        raise ConfigError(
            f"coverage_floor must be a number, got {type(floor).__name__!r}"
        )
    if not 0.0 <= float(floor) <= 1.0:
        raise ConfigError(f"coverage_floor must be between 0 and 1, got {floor!r}")

    keys = raw.get("trailer_keys")
    if not isinstance(keys, list) or not keys:
        raise ConfigError("trailer_keys must be a non-empty list")

    agents_raw = raw.get("agent_identities")
    if not isinstance(agents_raw, dict) or not agents_raw:
        raise ConfigError("agent_identities must be a non-empty table")
    agents: dict[str, tuple[str, ...]] = {}
    for name, pats in agents_raw.items():
        if not isinstance(pats, list) or not pats:
            raise ConfigError(f"agent_identities.{name} must be a non-empty list")
        agents[name] = tuple(str(p).lower() for p in pats)

    bots = raw.get("bot_authors", {})
    if not isinstance(bots, dict):
        raise ConfigError("bot_authors must be a table")

    return Signals(
        coverage_floor=float(floor),
        trailer_keys=tuple(str(k) for k in keys),
        agent_identities=agents,
        bot_patterns=tuple(str(p).lower() for p in bots.get("patterns", [])),
        bot_message_prefixes=tuple(str(p) for p in bots.get("message_prefixes", [])),
    )


def load_path_classes(path: Path) -> tuple[PathClass, ...]:
    raw = _read(path)
    entries = raw.get("classes")
    if not isinstance(entries, list) or not entries:
        raise ConfigError("path classes file must define at least one [[classes]]")

    seen: set[str] = set()
    out: list[PathClass] = []
    for i, e in enumerate(entries):
        name = e.get("name")
        if not name:
            raise ConfigError(f"class {i} has no name")
        if name in seen:
            raise ConfigError(f"duplicate class name: {name}")
        seen.add(name)

        sev = e.get("severity")
        if sev not in VALID_SEVERITIES:
            raise ConfigError(
                f"class {name} has severity {sev!r}, expected one of {VALID_SEVERITIES}"
            )

        globs = e.get("globs")
        if not isinstance(globs, list) or not globs:
            raise ConfigError(f"class {name} must declare a non-empty globs list")

        out.append(PathClass(name=name, severity=sev, globs=tuple(str(g) for g in globs)))

    return tuple(out)
