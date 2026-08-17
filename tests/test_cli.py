"""CLI behaviour: exit codes, offline mode, and artifact production."""

from __future__ import annotations

import json
import subprocess

import pytest

from authorship.cli import main


@pytest.fixture
def fake_repo(tmp_path):
    """A real git repo with two commits, one carrying an agent trailer."""
    r = tmp_path / "repo"
    (r / "payments").mkdir(parents=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=r, capture_output=True)
    subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=r, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Dev"], cwd=r, capture_output=True)

    (r / "README.md").write_text("# x\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=r, capture_output=True)
    subprocess.run(["git", "commit", "-m", "chore: init"], cwd=r, capture_output=True)

    (r / "payments" / "ledger.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=r, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "feat: ledger\n\nCo-authored-by: Claude <noreply@anthropic.com>"],
        cwd=r, capture_output=True,
    )
    return r


def run(args):
    return main(args)


def test_scan_writes_both_artifacts(fake_repo, tmp_path):
    out = tmp_path / "out"
    code = run(["scan", str(fake_repo), "--offline", "--out", str(out),
                "--ledger", str(tmp_path / "l.jsonl")])
    assert code == 0
    assert (out / "AUTHORSHIP.md").exists()
    assert (out / "authorship.json").exists()


def test_scan_appends_ledger_record(fake_repo, tmp_path):
    led = tmp_path / "l.jsonl"
    run(["scan", str(fake_repo), "--offline", "--out", str(tmp_path / "o"), "--ledger", str(led)])
    lines = [x for x in led.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert "signals.toml" in rec["config"]
    assert "coverage_floor" in rec["config"]["signals.toml"]


def test_scan_exit_zero_by_default_despite_exposure(fake_repo, tmp_path):
    """Reporting is the default job; gating is opt-in."""
    assert run(["scan", str(fake_repo), "--offline", "--out", str(tmp_path / "o"),
                "--ledger", str(tmp_path / "l.jsonl")]) == 0


def test_offline_never_calls_github(fake_repo, tmp_path, monkeypatch):
    import authorship.cli as cli

    def boom(*a, **k):
        raise AssertionError("network client constructed in offline mode")

    monkeypatch.setattr(cli, "GitHubClient", boom)
    assert run(["scan", str(fake_repo), "--offline", "--out", str(tmp_path / "o"),
                "--ledger", str(tmp_path / "l.jsonl")]) == 0


def test_verify_passes_then_fails_after_tamper(fake_repo, tmp_path):
    led = tmp_path / "l.jsonl"
    run(["scan", str(fake_repo), "--offline", "--out", str(tmp_path / "o"), "--ledger", str(led)])
    assert run(["verify", "--ledger", str(led)]) == 0

    text = led.read_text(encoding="utf-8")
    led.write_text(text.replace('"considered":2', '"considered":99'), encoding="utf-8")
    assert run(["verify", "--ledger", str(led)]) == 1


def test_verify_empty_ledger_passes(tmp_path):
    assert run(["verify", "--ledger", str(tmp_path / "nothing.jsonl")]) == 0


def test_missing_config_exits_two(fake_repo, tmp_path):
    assert run(["scan", str(fake_repo), "--offline", "--config-root", str(tmp_path),
                "--out", str(tmp_path / "o"), "--ledger", str(tmp_path / "l.jsonl")]) == 2


def test_not_a_repo_exits_two(tmp_path):
    assert run(["scan", str(tmp_path), "--offline", "--out", str(tmp_path / "o"),
                "--ledger", str(tmp_path / "l.jsonl")]) == 2


def test_artifacts_are_pure_ascii(fake_repo, tmp_path):
    out = tmp_path / "out"
    run(["scan", str(fake_repo), "--offline", "--out", str(out),
         "--ledger", str(tmp_path / "l.jsonl")])
    for name in ("AUTHORSHIP.md", "authorship.json"):
        text = (out / name).read_text(encoding="ascii")
        assert all(ord(c) < 128 for c in text)
