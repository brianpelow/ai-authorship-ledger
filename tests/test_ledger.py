"""Hash chain integrity: tampering must be detected and located."""

from __future__ import annotations

import json

import pytest

from authorship.ledger import (
    GENESIS,
    LedgerError,
    append,
    read,
    seal_config,
    verify,
)

CONFIG = {"signals.toml": "coverage_floor = 0.3\n"}
SUMMARY = {"commits": 4, "coverage": 0.0, "sufficient": False}


def ledger(tmp_path):
    return tmp_path / "ledger.jsonl"


def test_empty_ledger_verifies(tmp_path):
    r = verify(ledger(tmp_path))
    assert r.ok is True
    assert r.records == 0


def test_first_record_chains_to_genesis(tmp_path):
    rec = append(ledger(tmp_path), "o/r", CONFIG, SUMMARY)
    assert rec.sequence == 1
    assert rec.prev_hash == GENESIS


def test_chain_of_three_verifies(tmp_path):
    p = ledger(tmp_path)
    for _ in range(3):
        append(p, "o/r", CONFIG, SUMMARY)
    r = verify(p)
    assert r.ok is True
    assert r.records == 3


def test_each_record_chains_to_previous(tmp_path):
    p = ledger(tmp_path)
    append(p, "o/r", CONFIG, SUMMARY)
    append(p, "o/r", CONFIG, SUMMARY)
    entries = read(p)
    assert entries[1][0].prev_hash == entries[0][1]


def test_altered_summary_is_detected_and_located(tmp_path):
    p = ledger(tmp_path)
    for _ in range(3):
        append(p, "o/r", CONFIG, SUMMARY)
    lines = p.read_text(encoding="utf-8").splitlines()
    obj = json.loads(lines[1])
    obj["summary"]["coverage"] = 0.95
    lines[1] = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    r = verify(p)
    assert r.ok is False
    assert r.failed_at == 2


def test_altered_config_is_detected(tmp_path):
    """Rewriting the sealed rules must break the record."""
    p = ledger(tmp_path)
    append(p, "o/r", CONFIG, SUMMARY)
    lines = p.read_text(encoding="utf-8").splitlines()
    obj = json.loads(lines[0])
    obj["config"]["signals.toml"] = "coverage_floor = 0.0\n"
    lines[0] = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert verify(p).ok is False


def test_removed_middle_record_breaks_chain(tmp_path):
    p = ledger(tmp_path)
    for _ in range(3):
        append(p, "o/r", CONFIG, SUMMARY)
    lines = p.read_text(encoding="utf-8").splitlines()
    p.write_text(lines[0] + "\n" + lines[2] + "\n", encoding="utf-8")
    r = verify(p)
    assert r.ok is False


def test_rehashed_tamper_still_breaks_chain(tmp_path):
    """Recomputing the altered record's own hash does not repair the chain."""
    p = ledger(tmp_path)
    for _ in range(3):
        append(p, "o/r", CONFIG, SUMMARY)
    lines = p.read_text(encoding="utf-8").splitlines()
    obj = json.loads(lines[0])
    obj["summary"]["coverage"] = 0.99
    body = {k: v for k, v in obj.items() if k != "record_hash"}
    import hashlib
    payload = json.dumps(body, sort_keys=True, separators=(",", ":"))
    obj["record_hash"] = hashlib.sha256(payload.encode()).hexdigest()
    lines[0] = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    r = verify(p)
    assert r.ok is False
    assert r.failed_at == 2


def test_malformed_line_raises(tmp_path):
    p = ledger(tmp_path)
    append(p, "o/r", CONFIG, SUMMARY)
    p.write_text(p.read_text(encoding="utf-8") + "{not json\n", encoding="utf-8")
    with pytest.raises(LedgerError):
        read(p)


def test_verify_reports_malformed_without_raising(tmp_path):
    p = ledger(tmp_path)
    p.write_text("garbage\n", encoding="utf-8")
    r = verify(p)
    assert r.ok is False


def test_seal_config_reads_full_text(tmp_path):
    f = tmp_path / "signals.toml"
    f.write_text("coverage_floor = 0.3\n", encoding="utf-8")
    sealed = seal_config(f)
    assert sealed["signals.toml"] == "coverage_floor = 0.3\n"


def test_seal_missing_config_raises(tmp_path):
    with pytest.raises(LedgerError):
        seal_config(tmp_path / "nope.toml")


def test_record_is_self_describing(tmp_path):
    """A record must carry the rules, not a pointer to them."""
    p = ledger(tmp_path)
    append(p, "o/r", CONFIG, SUMMARY)
    rec, _ = read(p)[0]
    assert "coverage_floor" in rec.config["signals.toml"]
