"""Parser fidelity: the three git representations that silently corrupt counts."""

from __future__ import annotations

import pytest

from authorship.gitlog import (
    GitLogError,
    parse_log,
    resolve_rename,
)

_REC = "\x1e"
_FLD = "\x1f"


def commit(sha="a" * 40, an="Dev", ae="dev@example.com", cn=None, ce=None,
           at="2026-08-17T10:00:00+00:00", parents="p1", subject="feat: x",
           trailers="", numstat=""):
    head = _FLD.join([sha, an, ae, cn or an, ce or ae, at, parents, subject, trailers])
    return _REC + head + "\n" + numstat


def test_plain_commit_counts():
    recs = parse_log(commit(numstat="10\t2\tsrc/main.py\n"))
    assert len(recs) == 1
    assert recs[0].files[0].added == 10
    assert recs[0].files[0].deleted == 2
    assert recs[0].total_added == 10


def test_binary_file_is_not_coerced_to_zero():
    """A binary file has unknown line counts, not zero line counts."""
    recs = parse_log(commit(numstat="-\t-\tassets/logo.png\n"))
    fc = recs[0].files[0]
    assert fc.is_binary is True
    assert fc.added is None
    assert fc.deleted is None


def test_binary_excluded_from_totals_without_error():
    recs = parse_log(commit(numstat="-\t-\ta.png\n5\t1\tb.py\n"))
    assert recs[0].total_added == 5
    assert len(recs[0].files) == 2


def test_merge_commit_flagged_and_retained():
    recs = parse_log(commit(parents="p1 p2", subject="Merge branch", numstat=""))
    assert recs[0].is_merge is True
    assert recs[0].files == ()


def test_single_parent_is_not_merge():
    assert parse_log(commit(parents="p1"))[0].is_merge is False


def test_root_commit_is_not_merge():
    assert parse_log(commit(parents=""))[0].is_merge is False


@pytest.mark.parametrize(
    "raw,expected_new,expected_old",
    [
        ("src/auth/login.py", "src/auth/login.py", None),
        ("old.py => new.py", "new.py", "old.py"),
        ("src/{auth => authn}/login.py", "src/authn/login.py", "src/auth/login.py"),
        ("{ => src}/main.py", "src/main.py", "main.py"),
        ("src/{a/b => c/d}/f.py", "src/c/d/f.py", "src/a/b/f.py"),
        ("{src => }/main.py", "main.py", "src/main.py"),
    ],
)
def test_rename_resolves_to_new_path(raw, expected_new, expected_old):
    assert resolve_rename(raw) == (expected_new, expected_old)


def test_rename_recorded_in_filechange():
    recs = parse_log(commit(numstat="3\t3\tsrc/{a => b}/f.py\n"))
    fc = recs[0].files[0]
    assert fc.path == "src/b/f.py"
    assert fc.renamed_from == "src/a/f.py"


def test_trailers_preserved_verbatim():
    tr = "Co-authored-by: Claude <noreply@anthropic.com>"
    assert parse_log(commit(trailers=tr))[0].trailers == tr


def test_tab_in_path_survives():
    recs = parse_log(commit(numstat="1\t1\tweird\tname.py\n"))
    assert recs[0].files[0].path == "weird\tname.py"


def test_short_header_raises():
    with pytest.raises(GitLogError):
        parse_log(_REC + "onlyonefield\n")


def test_unparseable_counts_raise():
    with pytest.raises(GitLogError):
        parse_log(commit(numstat="x\ty\tsrc/main.py\n"))


def test_multiple_commits_parsed():
    out = commit(sha="1" * 40, numstat="1\t0\ta.py\n") + commit(
        sha="2" * 40, numstat="2\t0\tb.py\n"
    )
    recs = parse_log(out)
    assert len(recs) == 2
    assert [r.sha[0] for r in recs] == ["1", "2"]
