"""Parse `git log --numstat` into structured records.

Parsing only: no classification, no network, no judgement. The parser's single
responsibility is to turn git's output into records without losing or inventing
information, which is why three of git's representations get explicit handling
rather than a permissive fallback.

Binary files report "-" for added and deleted. Coercing that to 0 would make a
repository with heavy binary churn look untouched, so binary entries carry None
counts and a flag.

Renames appear as "old.py => new.py" or "dir/{a => b}/f.py". The new path is
what subsequent path-class matching must see; the old path no longer exists.

Merge commits carry no numstat under default options. They are retained with
is_merge set rather than dropped, so that commit totals stay reconcilable, and
excluded downstream from the coverage denominator.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# Sentinels chosen to be improbable in commit text.
_REC = "\x1e"
_FLD = "\x1f"

# Trailers are joined with this instead of a newline: the header must stay on one
# line, or every trailer after the first is read as part of the file list and lost.
_TRL = "\x1d"

_FORMAT = (
    _REC + "%H" + _FLD + "%an" + _FLD + "%ae" + _FLD + "%cn" + _FLD + "%ce"
    + _FLD + "%aI" + _FLD + "%P" + _FLD + "%s" + _FLD + "%(trailers:only,unfold,separator=%x1d)"
)

_RENAME_BRACE = re.compile(r"^(.*)\{(.*) => (.*)\}(.*)$")


class GitLogError(Exception):
    """git could not be run, or its output could not be parsed."""


@dataclass(frozen=True)
class FileChange:
    path: str
    added: int | None
    deleted: int | None
    is_binary: bool = False
    renamed_from: str | None = None


@dataclass(frozen=True)
class CommitRecord:
    sha: str
    author_name: str
    author_email: str
    committer_name: str
    committer_email: str
    authored_at: str
    subject: str
    trailers: str
    is_merge: bool
    files: tuple[FileChange, ...] = field(default_factory=tuple)

    @property
    def total_added(self) -> int:
        return sum(f.added or 0 for f in self.files)

    @property
    def total_deleted(self) -> int:
        return sum(f.deleted or 0 for f in self.files)


def _tidy(path: str) -> str:
    """Collapse the separator artifacts left by git's brace rename syntax."""
    while "//" in path:
        path = path.replace("//", "/")
    return path.strip("/") if path.startswith("/") else path


def resolve_rename(raw: str) -> tuple[str, str | None]:
    """Return (new_path, old_path_or_None) for a numstat path field."""
    m = _RENAME_BRACE.match(raw)
    if m:
        prefix, old_mid, new_mid, suffix = m.groups()
        return _tidy(prefix + new_mid + suffix), _tidy(prefix + old_mid + suffix)
    if " => " in raw:
        old, new = raw.split(" => ", 1)
        return new.strip(), old.strip()
    return raw, None


def _parse_numstat_line(line: str) -> FileChange | None:
    parts = line.split("\t")
    if len(parts) < 3:
        return None
    added_raw, deleted_raw, path_raw = parts[0], parts[1], "\t".join(parts[2:])
    new_path, old_path = resolve_rename(path_raw)
    if added_raw == "-" or deleted_raw == "-":
        return FileChange(new_path, None, None, is_binary=True, renamed_from=old_path)
    try:
        return FileChange(new_path, int(added_raw), int(deleted_raw), renamed_from=old_path)
    except ValueError as exc:
        raise GitLogError(f"unparseable numstat line: {line!r}") from exc


def parse_log(output: str) -> tuple[CommitRecord, ...]:
    """Parse the raw output of git log with _FORMAT and --numstat."""
    records: list[CommitRecord] = []
    for chunk in output.split(_REC):
        if not chunk.strip():
            continue
        header, _, body = chunk.partition("\n")
        fields = header.split(_FLD)
        if len(fields) < 9:
            raise GitLogError(f"expected 9 header fields, got {len(fields)}: {header[:80]!r}")
        sha, an, ae, cn, ce, aiso, parents, subject, trailers = fields[:9]

        files: list[FileChange] = []
        for line in body.splitlines():
            if not line.strip():
                continue
            fc = _parse_numstat_line(line)
            if fc is not None:
                files.append(fc)

        records.append(
            CommitRecord(
                sha=sha.strip(),
                author_name=an,
                author_email=ae,
                committer_name=cn,
                committer_email=ce,
                authored_at=aiso,
                subject=subject,
                trailers=trailers.replace(_TRL, "\n").strip(),
                is_merge=len(parents.split()) > 1,
                files=tuple(files),
            )
        )
    return tuple(records)


def read_log(repo: Path, max_count: int | None = None) -> tuple[CommitRecord, ...]:
    """Run git log in repo and parse the result. No network access."""
    if not (repo / ".git").exists():
        raise GitLogError(f"not a git repository: {repo}")
    cmd = ["git", "log", "--numstat", f"--format={_FORMAT}", "--no-color"]
    if max_count is not None:
        cmd.append(f"--max-count={max_count}")
    proc = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True)
    if proc.returncode != 0:
        raise GitLogError(f"git log failed in {repo}: {proc.stderr.strip()[:200]}")
    return parse_log(proc.stdout)
