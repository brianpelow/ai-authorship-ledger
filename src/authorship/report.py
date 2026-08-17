"""Render scan results.

One rule governs everything here: below the coverage floor, no percentage is
printed. A figure computed from four percent signal coverage is not a small
number with a caveat, it is a number about nothing. The report says what it
observed, what it could not observe, and what would be needed to answer the
question.

When coverage is sufficient, the headline is not the share of AI-written code.
It is AI-attributed changes that reached a regulated path without a distinct
human reviewer, because that is the question an examiner asks.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from authorship.classify import Attribution, Coverage
from authorship.review import ReviewVerdict


@dataclass(frozen=True)
class Exposure:
    """An AI-attributed change that reached a classified path."""

    sha: str
    path_class: str
    severity: str
    review: str
    paths: tuple[str, ...]


def _bar(label: str, n: int, total: int, width: int = 24) -> str:
    filled = int(round((n / total) * width)) if total else 0
    return f"  {label:<18} {'#' * filled}{'.' * (width - filled)}  {n}"


def render_markdown(
    repo: str,
    scanned_at: str,
    coverage: Coverage,
    counts: dict[str, int],
    exposures: tuple[Exposure, ...],
    gaps: int = 0,
) -> str:
    lines: list[str] = []
    lines.append(f"# Authorship provenance: {repo}")
    lines.append("")
    lines.append(f"**Scanned:** {scanned_at}  ")
    lines.append("**Method:** deterministic. Every conclusion derives from the sealed")
    lines.append("configuration in this scan's ledger record.")
    lines.append("")
    lines.append("---")
    lines.append("")

    total = sum(counts.values())
    lines.append("## Commit classification")
    lines.append("")
    lines.append("```")
    for key in ("ai_attributed", "human_attributed", "unattributed", "automated"):
        lines.append(_bar(key, counts.get(key, 0), total))
    lines.append("```")
    lines.append("")
    lines.append("`unattributed` is not `human_attributed`. Author identity appears on")
    lines.append("every commit and carries no information about how the code was written.")
    lines.append("")

    lines.append("## Signal coverage")
    lines.append("")
    lines.append(f"- Commits considered: {coverage.considered}")
    lines.append(f"- Carrying an attribution signal: {coverage.attributed}")
    lines.append(f"- Excluded as automated: {coverage.excluded_automated}")
    lines.append(f"- Excluded as merges: {coverage.excluded_merge}")
    lines.append(f"- Required floor: {coverage.floor:.0%}")
    lines.append("")

    if not coverage.sufficient:
        needed = max(0, int(coverage.floor * coverage.considered) - coverage.attributed)
        lines.append("### INSUFFICIENT SIGNAL")
        lines.append("")
        lines.append(
            f"Observed coverage is {coverage.fraction:.1%}, "
            f"below the {coverage.floor:.0%}"
        )
        lines.append("floor. **No authorship percentage is reported.**")
        lines.append("")
        lines.append("This is not a finding about how the code was written. It is a finding")
        lines.append("about what this repository can demonstrate: with attribution signals")
        lines.append("on this share of commits, the question cannot be answered either way.")
        lines.append("")
        if coverage.considered:
            lines.append(f"Reaching the floor requires attribution on {needed} more of the")
            lines.append(f"{coverage.considered} commits considered.")
        else:
            lines.append("No commits were eligible for consideration.")
        lines.append("")
    else:
        lines.append(f"Coverage is {coverage.fraction:.1%}, at or above the floor.")
        lines.append("")
        lines.append("## Regulated-path exposure")
        lines.append("")
        if not exposures:
            lines.append("No AI-attributed change reached a classified path.")
        else:
            lines.append("| Commit | Path class | Severity | Review |")
            lines.append("|--------|-----------|----------|--------|")
            for e in exposures:
                lines.append(
                    f"| `{e.sha[:8]}` | {e.path_class} | {e.severity} | {e.review} |"
                )
        lines.append("")

    if gaps:
        lines.append("## Data gaps")
        lines.append("")
        lines.append(f"{gaps} review lookups did not complete. Those commits are recorded")
        lines.append("as gaps, not as reviewed or unreviewed.")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("*Attribution signals are self-reported. This tool measures the coverage")
    lines.append("and consistency of those signals, not the ground truth of authorship.*")
    return "\n".join(lines) + "\n"


def render_json(
    repo: str,
    scanned_at: str,
    coverage: Coverage,
    counts: dict[str, int],
    exposures: tuple[Exposure, ...],
    gaps: int = 0,
) -> str:
    payload = {
        "repo": repo,
        "scanned_at": scanned_at,
        "coverage": {
            "considered": coverage.considered,
            "attributed": coverage.attributed,
            "excluded_automated": coverage.excluded_automated,
            "excluded_merge": coverage.excluded_merge,
            "floor": coverage.floor,
            "fraction": round(coverage.fraction, 4),
            "sufficient": coverage.sufficient,
        },
        "counts": counts,
        "exposures": [
            {
                "sha": e.sha,
                "path_class": e.path_class,
                "severity": e.severity,
                "review": e.review,
                "paths": list(e.paths),
            }
            for e in exposures
        ],
        "review_gaps": gaps,
    }
    if not coverage.sufficient:
        payload["authorship_percentage"] = None
        payload["reason"] = "insufficient signal coverage"
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def critical_unreviewed(exposures: tuple[Exposure, ...]) -> tuple[Exposure, ...]:
    return tuple(
        e for e in exposures
        if e.severity == "critical" and e.review == ReviewVerdict.UNREVIEWED.value
    )


def count_attributions(results: dict) -> dict[str, int]:
    counts = {a.value: 0 for a in Attribution}
    for c in results.values():
        counts[c.attribution.value] += 1
    return counts
