"""Review resolution. No network: the client is a dict-backed fake."""

from __future__ import annotations

import pytest

from authorship.config import Signals
from authorship.review import ReviewVerdict, resolve

SIGNALS = Signals(
    coverage_floor=0.30,
    trailer_keys=("Co-authored-by",),
    agent_identities={"claude": ("claude", "anthropic"), "copilot": ("copilot",)},
    bot_patterns=("dependabot", "github-actions[bot]"),
    bot_message_prefixes=("chore(agent):",),
)


class FakeClient:
    """Dict-backed GitHub stub.

    Routing is by suffix, not substring. The reviews URL
    /repos/o/r/pulls/7/reviews also contains "/pulls", so substring matching
    returned the pull payload for a reviews call and every approval silently
    vanished. Three tests failed; the negative-path tests passed for the wrong
    reason, which is worse. Routes are asserted to be unambiguous on use.
    """

    def __init__(self, responses: dict, errors: dict | None = None):
        self.responses = responses
        self.errors = errors or {}
        self.calls: list[str] = []

    @staticmethod
    def _route(path: str) -> str:
        if path.endswith("/reviews"):
            return "reviews"
        if path.endswith("/pulls"):
            return "pulls"
        raise AssertionError(f"FakeClient has no route for {path!r}")

    def get(self, path: str):
        self.calls.append(path)
        route = self._route(path)
        for frag, exc in self.errors.items():
            if self._route_key(frag) == route:
                raise exc
        for frag, val in self.responses.items():
            if self._route_key(frag) == route:
                return val
        return []

    @staticmethod
    def _route_key(frag: str) -> str:
        return frag.strip("/").split("/")[-1]


def review(state, login):
    return {"state": state, "user": {"login": login}}


SHA = "a" * 40


def test_approved_by_other_human_is_reviewed():
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("APPROVED", "ana")]})
    r = resolve(c, "o", "r", SHA, "bob", SIGNALS)
    assert r.verdict is ReviewVerdict.REVIEWED
    assert r.reviewers == ("ana",)
    assert r.pr_number == 7


def test_self_approval_is_not_review():
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("APPROVED", "bob")]})
    assert resolve(c, "o", "r", SHA, "bob", SIGNALS).verdict is ReviewVerdict.UNREVIEWED


def test_agent_approval_is_not_review():
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("APPROVED", "copilot")]})
    assert resolve(c, "o", "r", SHA, "bob", SIGNALS).verdict is ReviewVerdict.UNREVIEWED


def test_bot_approval_is_not_review():
    c = FakeClient({"/pulls": [{"number": 7}],
                    "/reviews": [review("APPROVED", "github-actions[bot]")]})
    assert resolve(c, "o", "r", SHA, "bob", SIGNALS).verdict is ReviewVerdict.UNREVIEWED


def test_comment_only_is_not_approval():
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("COMMENTED", "ana")]})
    assert resolve(c, "o", "r", SHA, "bob", SIGNALS).verdict is ReviewVerdict.UNREVIEWED


def test_changes_requested_is_not_approval():
    c = FakeClient({"/pulls": [{"number": 7}],
                    "/reviews": [review("CHANGES_REQUESTED", "ana")]})
    assert resolve(c, "o", "r", SHA, "bob", SIGNALS).verdict is ReviewVerdict.UNREVIEWED


def test_no_pr_is_undetermined_not_unreviewed():
    """Direct push. The API supplied no review fact, so none is asserted."""
    c = FakeClient({"/pulls": []})
    assert resolve(c, "o", "r", SHA, "bob", SIGNALS).verdict is ReviewVerdict.UNDETERMINED


def test_pull_lookup_failure_is_gap():
    c = FakeClient({}, errors={"/pulls": RuntimeError("HTTP 403")})
    r = resolve(c, "o", "r", SHA, "bob", SIGNALS)
    assert r.verdict is ReviewVerdict.GAP
    assert "403" in r.detail


def test_review_lookup_failure_is_gap_not_unreviewed():
    c = FakeClient({"/pulls": [{"number": 7}]},
                   errors={"/reviews": RuntimeError("rate limited")})
    r = resolve(c, "o", "r", SHA, "bob", SIGNALS)
    assert r.verdict is ReviewVerdict.GAP
    assert r.pr_number == 7


def test_gap_never_reports_reviewed():
    """A failed call must not become an all-clear under any input."""
    for exc in (RuntimeError("boom"), TimeoutError(), ValueError("bad json")):
        c = FakeClient({}, errors={"/pulls": exc})
        assert resolve(c, "o", "r", SHA, "bob", SIGNALS).verdict is not ReviewVerdict.REVIEWED


def test_multiple_approvers_deduplicated_and_sorted():
    c = FakeClient({"/pulls": [{"number": 7}],
                    "/reviews": [review("APPROVED", "zoe"), review("APPROVED", "ana"),
                                 review("APPROVED", "ana")]})
    assert resolve(c, "o", "r", SHA, "bob", SIGNALS).reviewers == ("ana", "zoe")


def test_author_unknown_still_counts_distinct_approver():
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("APPROVED", "ana")]})
    assert resolve(c, "o", "r", SHA, None, SIGNALS).verdict is ReviewVerdict.REVIEWED


@pytest.mark.parametrize("login", ["Ana", "ANA", "ana"])
def test_self_approval_case_insensitive(login):
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("APPROVED", login)]})
    assert resolve(c, "o", "r", SHA, "ana", SIGNALS).verdict is ReviewVerdict.UNREVIEWED


def test_fake_client_routes_pulls_and_reviews_separately():
    """The fake must distinguish two URLs that share a substring."""
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("APPROVED", "ana")]})
    assert c.get("/repos/o/r/commits/abc/pulls") == [{"number": 7}]
    assert c.get("/repos/o/r/pulls/7/reviews") == [review("APPROVED", "ana")]


def test_resolve_calls_both_endpoints():
    c = FakeClient({"/pulls": [{"number": 7}], "/reviews": [review("APPROVED", "ana")]})
    resolve(c, "o", "r", SHA, "bob", SIGNALS)
    assert len(c.calls) == 2
    assert c.calls[0].endswith("/pulls")
    assert c.calls[1].endswith("/reviews")
