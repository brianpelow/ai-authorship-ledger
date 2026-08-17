"""Assign each commit an authorship class.

Four classes, and the distinction between the last two is the point of this
tool. Absence of an attribution signal is not evidence of human authorship: it
is absence of evidence. A repository with no attribution practice must not be
able to report that its code was human-written.

Author identity is present on every commit by construction, so it is not an
attribution signal. Only an explicit trailer, or an author field matching a
declared agent or bot, carries information about how the code was produced.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from authorship.config import Signals
from authorship.gitlog import CommitRecord


class Attribution(StrEnum):
    AI = "ai_attributed"
    HUMAN = "human_attributed"
    AUTOMATED = "automated"
    UNATTRIBUTED = "unattributed"


@dataclass(frozen=True)
class Classification:
    attribution: Attribution
    agent: str | None = None
    evidence: str = ""


@dataclass(frozen=True)
class Coverage:
    """How much of the corpus carries any attribution signal at all."""

    considered: int
    attributed: int
    excluded_automated: int
    excluded_merge: int
    floor: float

    @property
    def fraction(self) -> float:
        return (self.attributed / self.considered) if self.considered else 0.0

    @property
    def sufficient(self) -> bool:
        return self.considered > 0 and self.fraction >= self.floor


def _trailer_values(trailers: str, keys: tuple[str, ...]) -> list[str]:
    wanted = {k.lower() for k in keys}
    out: list[str] = []
    for line in trailers.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        if key.strip().lower() in wanted:
            out.append(value.strip())
    return out


def _matches_any(haystack: str, needles: tuple[str, ...]) -> str | None:
    low = haystack.lower()
    for n in needles:
        if n in low:
            return n
    return None


def classify(commit: CommitRecord, signals: Signals) -> Classification:
    author_blob = f"{commit.author_name} {commit.author_email}"

    hit = _matches_any(author_blob, signals.bot_patterns)
    if hit:
        return Classification(Attribution.AUTOMATED, evidence=f"bot author: {hit}")
    for prefix in signals.bot_message_prefixes:
        if commit.subject.startswith(prefix):
            return Classification(Attribution.AUTOMATED, evidence=f"bot subject: {prefix}")

    values = _trailer_values(commit.trailers, signals.trailer_keys)
    for agent, patterns in signals.agent_identities.items():
        for value in values:
            hit = _matches_any(value, patterns)
            if hit:
                return Classification(Attribution.AI, agent=agent, evidence=f"trailer: {hit}")
        hit = _matches_any(author_blob, patterns)
        if hit:
            return Classification(Attribution.AI, agent=agent, evidence=f"author: {hit}")

    if values:
        return Classification(Attribution.HUMAN, evidence="explicit trailer, no agent match")
    if re.search(r"(?im)^Signed-off-by:", commit.trailers):
        return Classification(Attribution.HUMAN, evidence="sign-off")

    return Classification(Attribution.UNATTRIBUTED, evidence="no attribution signal")


def coverage(
    commits: tuple[CommitRecord, ...],
    signals: Signals,
) -> tuple[Coverage, dict[str, Classification]]:
    """Compute signal coverage and per-commit classifications.

    Automated and merge commits are excluded from the denominator: neither is
    AI-authored nor human-authored in the sense being measured, and a repo
    running a nightly agent would otherwise report unmeasurable coverage.
    """
    results: dict[str, Classification] = {}
    considered = attributed = n_auto = n_merge = 0

    for c in commits:
        cls = classify(c, signals)
        results[c.sha] = cls
        if cls.attribution is Attribution.AUTOMATED:
            n_auto += 1
            continue
        if c.is_merge:
            n_merge += 1
            continue
        considered += 1
        if cls.attribution in (Attribution.AI, Attribution.HUMAN):
            attributed += 1

    return (
        Coverage(
            considered=considered,
            attributed=attributed,
            excluded_automated=n_auto,
            excluded_merge=n_merge,
            floor=signals.coverage_floor,
        ),
        results,
    )
