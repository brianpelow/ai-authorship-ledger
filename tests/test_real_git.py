"""Parsing against a real repository, where the output format is git's and not a fixture's."""

import subprocess

import pytest

from authorship.cli import main
from authorship.gitlog import read_log


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Ana")
    _git(tmp_path, "config", "user.email", "ana@example.com")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "commit", "-q", "-m",
         "feat: add a\n\nSigned-off-by: Ana <ana@example.com>\n"
         "Co-authored-by: Claude <noreply@anthropic.com>")
    return tmp_path


def test_every_trailer_is_read_not_only_the_first(repo):
    commit = read_log(repo)[0]
    assert commit.trailers.splitlines() == [
        "Signed-off-by: Ana <ana@example.com>",
        "Co-authored-by: Claude <noreply@anthropic.com>",
    ]
    assert [f.path for f in commit.files] == ["a.py"]


def test_offline_gate_is_an_error_not_a_pass(repo, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    code = main(["scan", str(repo), "--offline", "--fail-on", "critical-unreviewed",
                 "--config-root", str(root), "--out", "o", "--ledger", "l.jsonl"])
    assert code == 2
    assert "cannot be evaluated" in capsys.readouterr().err
