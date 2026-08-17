"""Append-only, hash-chained scan records.

Each record seals the full text of the configuration that produced it, not
merely a hash of it. A hash proves the rules did not change between runs but
cannot say what they were. This tool claims its findings are reproducible from
rules alone, and a rule set nobody can read does not satisfy that claim: an
auditor reading a two-year-old record must be able to see the rules without
recovering the repository at that commit.

Records chain by prev_hash. Altering any historical record breaks verification
at that point, and verify() reports which record failed rather than only that
the chain is invalid.

The ledger is evidence about a scan, not about the code. It proves what the
tool observed and under which rules. It does not prove the observation was
correct.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

GENESIS = "0" * 64


class LedgerError(Exception):
    """The ledger is unreadable, malformed, or fails verification."""


@dataclass(frozen=True)
class LedgerRecord:
    sequence: int
    recorded_at: str
    repo: str
    prev_hash: str
    config: dict[str, str]
    summary: dict[str, object]
    commits: list[dict[str, str]] = field(default_factory=list)

    def payload(self) -> str:
        """Canonical serialization. Excludes the record's own hash."""
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    def digest(self) -> str:
        return hashlib.sha256(self.payload().encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def read(path: Path) -> list[tuple[LedgerRecord, str]]:
    """Read every record and its stored hash. Raises on malformed input."""
    if not path.exists():
        return []
    out: list[tuple[LedgerRecord, str]] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            stored = obj.pop("record_hash")
            out.append((LedgerRecord(**obj), stored))
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise LedgerError(f"malformed ledger line {i}: {exc}") from exc
    return out


def append(
    path: Path,
    repo: str,
    config: dict[str, str],
    summary: dict[str, object],
    commits: list[dict[str, str]] | None = None,
) -> LedgerRecord:
    """Append one record, chained to the current tail."""
    existing = read(path)
    prev_hash = existing[-1][1] if existing else GENESIS
    record = LedgerRecord(
        sequence=len(existing) + 1,
        recorded_at=_now(),
        repo=repo,
        prev_hash=prev_hash,
        config=dict(config),
        summary=dict(summary),
        commits=list(commits or []),
    )
    line = json.loads(record.payload())
    line["record_hash"] = record.digest()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n")
    return record


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    records: int
    failed_at: int | None = None
    reason: str = ""


def verify(path: Path) -> VerifyResult:
    """Recompute every digest and follow the chain."""
    try:
        entries = read(path)
    except LedgerError as exc:
        return VerifyResult(False, 0, failed_at=None, reason=str(exc))

    if not entries:
        return VerifyResult(True, 0, reason="empty ledger")

    expected_prev = GENESIS
    for record, stored in entries:
        if record.digest() != stored:
            return VerifyResult(
                False, len(entries), failed_at=record.sequence,
                reason="record content does not match its stored hash",
            )
        if record.prev_hash != expected_prev:
            return VerifyResult(
                False, len(entries), failed_at=record.sequence,
                reason="chain broken: prev_hash does not match the preceding record",
            )
        expected_prev = stored

    for i, (record, _) in enumerate(entries, 1):
        if record.sequence != i:
            return VerifyResult(
                False, len(entries), failed_at=record.sequence,
                reason=f"sequence gap: expected {i}",
            )

    return VerifyResult(True, len(entries), reason="chain intact")


def seal_config(*paths: Path) -> dict[str, str]:
    """Read config files verbatim for sealing into a record."""
    sealed: dict[str, str] = {}
    for p in paths:
        if not p.exists():
            raise LedgerError(f"cannot seal missing config: {p}")
        sealed[p.name] = p.read_text(encoding="utf-8")
    return sealed
