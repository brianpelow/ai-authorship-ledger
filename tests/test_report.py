"""Reporting must never print a number it cannot support."""

from __future__ import annotations

import json
import re

import pytest

from authorship.classify import Coverage
from authorship.report import (
    Exposure,
    count_attributions,
    critical_unreviewed,
    render_json,
    render_markdown,
)

COUNTS = {"ai_attributed": 2, "human_attributed": 1, "unattributed": 6, "automated": 3}


def cov(considered=10, attributed=1, floor=0.30, auto=0, merge=0):
    return Coverage(considered, attributed, auto, merge, floor)


def exposure(sev="critical", review="unreviewed", sha="a" * 40):
    return Exposure(sha, "payments", sev, review, ("payments/ledger.py",))


PERCENT = re.compile(r"\d+(\.\d+)?\s?%")


def test_below_floor_prints_only_coverage_and_floor_percentages():
    """The document may state what it observed and what it required.

    It may not state an authorship figure. Any percentage appearing below the
    floor must be one of those two, so the set of percentages in the rendered
    document is asserted exactly rather than spot-checked.
    """
    md = render_markdown("o/r", "t", cov(considered=10, attributed=1), COUNTS, ())
    assert "INSUFFICIENT SIGNAL" in md
    found = {m.group(0).replace(" ", "") for m in PERCENT.finditer(md)}
    assert found == {"10.0%", "30%"}, found


def test_authorship_figure_is_structurally_absent_below_floor():
    """The absence of an authorship figure is a contract, not a wording choice.

    An earlier version of this test scanned the prose for forbidden phrases and
    matched "share of commits" against "share of ai". A blocklist of fragments
    tests the sentence, not the property. The property lives in the JSON.
    """
    below = json.loads(render_json("o/r", "t", cov(attributed=1), COUNTS, ()))
    above = json.loads(render_json("o/r", "t", cov(attributed=5), COUNTS, ()))

    assert below["authorship_percentage"] is None
    assert below["coverage"]["sufficient"] is False
    assert "authorship_percentage" not in above
    assert above["coverage"]["sufficient"] is True


def test_below_floor_json_nulls_the_percentage():
    data = json.loads(render_json("o/r", "t", cov(), COUNTS, ()))
    assert data["authorship_percentage"] is None
    assert data["reason"] == "insufficient signal coverage"


def test_above_floor_json_omits_the_null():
    data = json.loads(render_json("o/r", "t", cov(attributed=5), COUNTS, ()))
    assert "authorship_percentage" not in data
    assert data["coverage"]["sufficient"] is True


def test_below_floor_hides_exposure_table():
    """Exposure counts are meaningless when the signal is too thin to trust."""
    md = render_markdown("o/r", "t", cov(attributed=1), COUNTS, (exposure(),))
    assert "Regulated-path exposure" not in md


def test_above_floor_shows_exposure_table():
    md = render_markdown("o/r", "t", cov(attributed=5), COUNTS, (exposure(),))
    assert "Regulated-path exposure" in md
    assert "payments" in md


def test_above_floor_with_no_exposure_says_so():
    md = render_markdown("o/r", "t", cov(attributed=5), COUNTS, ())
    assert "No AI-attributed change reached a classified path." in md


def test_remediation_arithmetic():
    md = render_markdown("o/r", "t", cov(considered=10, attributed=1), COUNTS, ())
    assert "2 more" in md


def test_zero_commits_is_insufficient_not_clean():
    md = render_markdown("o/r", "t", cov(considered=0, attributed=0), COUNTS, ())
    assert "INSUFFICIENT SIGNAL" in md
    assert "No commits were eligible" in md


def test_gaps_are_reported_separately():
    md = render_markdown("o/r", "t", cov(attributed=5), COUNTS, (), gaps=3)
    assert "Data gaps" in md
    assert "not as reviewed or unreviewed" in md


def test_no_gaps_section_when_none():
    assert "Data gaps" not in render_markdown("o/r", "t", cov(attributed=5), COUNTS, ())


def test_self_reported_caveat_always_present():
    for c in (cov(attributed=1), cov(attributed=9)):
        assert "self-reported" in render_markdown("o/r", "t", c, COUNTS, ())


def test_unattributed_distinction_stated():
    md = render_markdown("o/r", "t", cov(), COUNTS, ())
    assert "`unattributed` is not `human_attributed`" in md


def test_output_is_pure_ascii():
    md = render_markdown("o/r", "t", cov(attributed=5), COUNTS, (exposure(),), gaps=2)
    assert all(ord(ch) < 128 for ch in md)


@pytest.mark.parametrize(
    "sev,review,expected",
    [
        ("critical", "unreviewed", 1),
        ("critical", "reviewed", 0),
        ("critical", "undetermined", 0),
        ("critical", "gap", 0),
        ("high", "unreviewed", 0),
    ],
)
def test_critical_unreviewed_filter(sev, review, expected):
    assert len(critical_unreviewed((exposure(sev, review),))) == expected


def test_count_attributions_covers_all_classes():
    from authorship.classify import Attribution, Classification

    results = {
        "a": Classification(Attribution.AI),
        "b": Classification(Attribution.UNATTRIBUTED),
        "c": Classification(Attribution.UNATTRIBUTED),
    }
    counts = count_attributions(results)
    assert counts["ai_attributed"] == 1
    assert counts["unattributed"] == 2
    assert counts["human_attributed"] == 0
    assert set(counts) == {a.value for a in Attribution}
