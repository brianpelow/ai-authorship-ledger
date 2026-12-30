"""Resolve whether a distinct human reviewed a commit.

Called only for commits already classified ai_attributed, so API cost is
proportional to the finding rather than to the corpus. The consequence, stated
plainly because it bounds what this tool may claim: the review rate reported
here is the review rate of AI-attributed commits, not of the repository.

Three distinctions carry the honesty of the result:

Self-approval is not review. A distinct human reviewer is an APPROVED review
by a login that is neither the commit author nor a declared agent or bot.

Not determinable is not unreviewed. A commit with no pull request association
was pushed directly, or predates the association window. Reporting that as
"unreviewed" would assert a fact the API never supplied.

A failed call is a gap, never an all-clear. If the API errors or rate-limits,
the record says so and the repository is marked incomplete.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from authorship.config import Signals


class ReviewVerdict(StrEnum):
    REVIEWED = "reviewed"
    UNREVIEWED = "unreviewed"
    UNDETERMINED = "undetermined"
    GAP = "gap"


@dataclass(frozen=True)
class ReviewState:
    sha: str
    verdict: ReviewVerdict
    pr_number: int | None = None
    reviewers: tuple[str, ...] = ()
    detail: str = ""


class ReviewLookupError(Exception):
    """The client could not answer. Never swallowed into a verdict of reviewed."""


def _is_agent_or_bot(login: str, signals: Signals) -> bool:
    low = login.lower()
    for patterns in signals.agent_identities.values():
        if any(p in low for p in patterns):
            return True
    return any(p in low for p in signals.bot_patterns)


def resolve(
    client,
    owner: str,
    repo: str,
    sha: str,
    author_login: str | None,
    signals: Signals,
) -> ReviewState:
    """Determine the review verdict for one commit."""
    try:
        pulls = client.get(f"/repos/{owner}/{repo}/commits/{sha}/pulls")
    except Exception as exc:
        return ReviewState(sha, ReviewVerdict.GAP, detail=f"pull lookup failed: {exc}"[:120])

    if not pulls:
        return ReviewState(
            sha,
            ReviewVerdict.UNDETERMINED,
            detail="no pull request association; direct push or outside API window",
        )

    # A commit can sit on several pull requests. The merged one is the one that
    # put it on the branch.
    pr = next((p for p in pulls if p.get("merged_at")), pulls[0])
    number = pr.get("number")
    own_logins = {
        login.lower()
        for login in (author_login, ((pr.get("user") or {}).get("login")))
        if login
    }

    try:
        reviews = client.get(f"/repos/{owner}/{repo}/pulls/{number}/reviews")
    except Exception as exc:
        return ReviewState(
            sha, ReviewVerdict.GAP, pr_number=number,
            detail=f"review lookup failed: {exc}"[:120],
        )

    approvers: list[str] = []
    for r in reviews or []:
        if (r.get("state") or "").upper() != "APPROVED":
            continue
        login = ((r.get("user") or {}).get("login") or "").strip()
        if not login:
            continue
        if login.lower() in own_logins:
            continue
        if _is_agent_or_bot(login, signals):
            continue
        approvers.append(login)

    if approvers:
        return ReviewState(
            sha, ReviewVerdict.REVIEWED, pr_number=number,
            reviewers=tuple(sorted(set(approvers))),
            detail="approved by a distinct human reviewer",
        )

    return ReviewState(
        sha, ReviewVerdict.UNREVIEWED, pr_number=number,
        detail="no approving review from a login other than the author",
    )


def resolve_many(
    client,
    owner: str,
    repo: str,
    commits,
    signals: Signals,
) -> tuple[ReviewState, ...]:
    """Resolve review state for an iterable of (sha, author_login) pairs."""
    return tuple(
        resolve(client, owner, repo, sha, login, signals) for sha, login in commits
    )
