"""Glob semantics, especially the root-level case fnmatch gets wrong."""

from __future__ import annotations

import pytest

from authorship.config import PathClass
from authorship.paths import PathMatcher, match_glob

CLASSES = (
    PathClass("keys", "critical", ("**/secrets/**", "**/.env*")),
    PathClass("auth", "critical", ("**/auth/**",)),
    PathClass("infra", "medium", ("**/terraform/**", "**/Dockerfile*")),
    PathClass("tests", "low", ("**/tests/**", "**/test_*.py")),
)


@pytest.mark.parametrize(
    "path,pattern,expected",
    [
        # the failure that motivated the translator: no leading directory
        ("terraform/main.tf", "**/terraform/**", True),
        ("Dockerfile", "**/Dockerfile*", True),
        (".github/workflows/ci.yml", "**/.github/workflows/**", True),
        # nested still works
        ("src/terraform/main.tf", "**/terraform/**", True),
        ("a/b/c/terraform/x.tf", "**/terraform/**", True),
        # * must not cross a separator
        ("src/auth/login.py", "src/*/login.py", True),
        ("src/a/b/login.py", "src/*/login.py", False),
        # ? matches one non-separator character
        ("ab.py", "a?.py", True),
        ("a/b.py", "a?b.py", False),
        # non-matches stay non-matches
        ("readme.md", "**/terraform/**", False),
        ("terraforming/x.py", "**/terraform/**", False),
    ],
)
def test_match_glob(path, pattern, expected):
    assert match_glob(path, pattern) is expected


def test_first_match_wins():
    """A test file under an auth path takes the earlier-declared class."""
    pm = PathMatcher(CLASSES)
    assert pm.classify("auth/tests/test_login.py").name == "auth"


def test_declared_order_is_load_bearing():
    reordered = PathMatcher((CLASSES[3], CLASSES[1]))
    assert reordered.classify("auth/tests/test_login.py").name == "tests"


def test_unmatched_path_is_none_not_low_risk():
    assert PathMatcher(CLASSES).classify("README.md") is None


@pytest.mark.parametrize("raw", ["./src/auth/x.py", "/src/auth/x.py", "src\\auth\\x.py"])
def test_normalization(raw):
    assert PathMatcher(CLASSES).classify(raw).name == "auth"
