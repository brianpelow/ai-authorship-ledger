"""Four classes, and the rule that absence is not evidence."""

from __future__ import annotations

from authorship.classify import Attribution, classify, coverage
from authorship.config import Signals
from authorship.gitlog import CommitRecord

SIGNALS = Signals(
    coverage_floor=0.30,
    trailer_keys=("Co-authored-by", "Assisted-by"),
    agent_identities={"claude": ("anthropic.com", "claude"), "copilot": ("copilot",)},
    bot_patterns=("dependabot", "github-actions[bot]"),
    bot_message_prefixes=("chore(agent):",),
)


def rec(sha="a" * 40, an="Dev", ae="dev@example.com", subject="feat: x",
        trailers="", is_merge=False):
    return CommitRecord(
        sha=sha, author_name=an, author_email=ae, committer_name=an,
        committer_email=ae, authored_at="2026-08-17T00:00:00+00:00",
        subject=subject, trailers=trailers, is_merge=is_merge, files=(),
    )


def test_bare_commit_is_unattributed_not_human():
    """Author identity is on every commit; it carries no attribution information."""
    assert classify(rec(), SIGNALS).attribution is Attribution.UNATTRIBUTED


def test_agent_trailer_is_ai():
    c = classify(rec(trailers="Co-authored-by: Claude <noreply@anthropic.com>"), SIGNALS)
    assert c.attribution is Attribution.AI
    assert c.agent == "claude"


def test_agent_as_author_is_ai():
    c = classify(rec(an="Copilot", ae="copilot@github.com"), SIGNALS)
    assert c.attribution is Attribution.AI


def test_human_coauthor_is_human():
    c = classify(rec(trailers="Co-authored-by: Ana <ana@example.com>"), SIGNALS)
    assert c.attribution is Attribution.HUMAN


def test_signoff_is_human():
    assert classify(rec(trailers="Signed-off-by: Ana <ana@example.com>"),
                    SIGNALS).attribution is Attribution.HUMAN


def test_bot_author_is_automated():
    assert classify(rec(an="dependabot[bot]", ae="dependabot@github.com"),
                    SIGNALS).attribution is Attribution.AUTOMATED


def test_bot_subject_prefix_is_automated():
    assert classify(rec(subject="chore(agent): nightly update"),
                    SIGNALS).attribution is Attribution.AUTOMATED


def test_bot_beats_agent_trailer():
    """Automation carrying an agent trailer is still automation."""
    c = classify(rec(an="github-actions[bot]",
                     trailers="Co-authored-by: Claude <noreply@anthropic.com>"), SIGNALS)
    assert c.attribution is Attribution.AUTOMATED


def test_coverage_excludes_automated_and_merges():
    commits = (
        rec(sha="1" * 40, trailers="Co-authored-by: Claude <noreply@anthropic.com>"),
        rec(sha="2" * 40),
        rec(sha="3" * 40, an="dependabot[bot]", ae="dependabot@github.com"),
        rec(sha="4" * 40, is_merge=True),
    )
    cov, _ = coverage(commits, SIGNALS)
    assert cov.considered == 2
    assert cov.attributed == 1
    assert cov.excluded_automated == 1
    assert cov.excluded_merge == 1
    assert cov.fraction == 0.5
    assert cov.sufficient is True


def test_below_floor_is_insufficient():
    commits = tuple(rec(sha=str(i) * 40) for i in range(10))
    cov, _ = coverage(commits, SIGNALS)
    assert cov.fraction == 0.0
    assert cov.sufficient is False


def test_empty_corpus_is_insufficient_not_perfect():
    cov, _ = coverage((), SIGNALS)
    assert cov.considered == 0
    assert cov.sufficient is False


def test_all_automated_yields_no_denominator():
    commits = (rec(sha="1" * 40, subject="chore(agent): x"),)
    cov, _ = coverage(commits, SIGNALS)
    assert cov.considered == 0
    assert cov.sufficient is False


def test_portfolio_trailer_is_recognized_by_the_shipped_config():
    """The trailer this portfolio adopted in December 2026, against config/signals.toml."""
    from pathlib import Path

    from authorship.config import load_signals

    shipped = load_signals(Path(__file__).resolve().parent.parent / "config" / "signals.toml")
    c = classify(rec(trailers="Assisted-by: Claude (claude-opus-5-5)"), shipped)
    assert c.attribution is Attribution.AI
    assert c.agent == "claude"
