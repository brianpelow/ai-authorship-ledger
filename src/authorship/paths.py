"""Match file paths to declared risk classes.

First match wins, so the order in path_classes.toml is load-bearing. A path
matching no class is unclassified and reported as such: treating it as low
risk would be a judgement the configuration never made.

Glob semantics are implemented explicitly rather than deferred to fnmatch.
fnmatch has no concept of a path separator, so "*" spans directories and "**"
is merely two of them. Under fnmatch the pattern "**/terraform/**" fails to
match "terraform/main.tf", because "**/" demands a non-empty prefix. That
failure is silent and returns "unclassified", which for this tool means a file
in a regulated path is reported as unregulated. The translator below gives
"**/" its conventional meaning of zero or more directories.
"""

from __future__ import annotations

import re
from functools import lru_cache

from authorship.config import PathClass


@lru_cache(maxsize=512)
def _compile(pattern: str) -> re.Pattern[str]:
    """Translate a glob into a regex with path-aware semantics.

      **/   zero or more leading directories
      **    any characters, including separators
      *     any characters except the separator
      ?     one character except the separator
    """
    out: list[str] = ["^"]
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:[^/]+/)*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif ch == "*":
            out.append("[^/]*")
            i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            j = pattern.find("]", i)
            if j == -1:
                out.append(re.escape(ch))
                i += 1
            else:
                out.append(pattern[i:j + 1])
                i = j + 1
        else:
            out.append(re.escape(ch))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def match_glob(path: str, pattern: str) -> bool:
    return _compile(pattern).match(path) is not None


class PathMatcher:
    """Classifies paths against an ordered tuple of PathClass rules."""

    def __init__(self, classes: tuple[PathClass, ...]) -> None:
        self._classes = classes

    @staticmethod
    def normalize(path: str) -> str:
        p = path.replace("\\", "/")
        while p.startswith("./"):
            p = p[2:]
        return p.lstrip("/")

    def classify(self, path: str) -> PathClass | None:
        normalized = self.normalize(path)
        for cls in self._classes:
            for pattern in cls.globs:
                if match_glob(normalized, pattern):
                    return cls
        return None

    def classify_all(self, paths: list[str]) -> dict[str, PathClass | None]:
        return {p: self.classify(p) for p in paths}
