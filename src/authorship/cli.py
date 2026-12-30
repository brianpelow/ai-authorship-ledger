"""Command line interface: scan, verify, report.

scan exits 0 by default even when it finds exposure. Gating is opt-in via
--fail-on, because this tool's first output on most repositories is
INSUFFICIENT SIGNAL, and a gate that fails on "cannot tell" teaches people to
bypass it. A false positive costs a gating control its authority, which is
worse than costing it coverage.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from authorship.classify import Attribution, coverage
from authorship.client import GitHubClient
from authorship.config import ConfigError, load_path_classes, load_signals
from authorship.gitlog import GitLogError, read_log
from authorship.ledger import LedgerError, append, seal_config, verify
from authorship.paths import PathMatcher
from authorship.report import (
    Exposure,
    count_attributions,
    critical_unreviewed,
    render_json,
    render_markdown,
)
from authorship.review import ReviewVerdict, resolve

DEFAULT_LEDGER = Path("authorship-ledger.jsonl")


def _configs(root: Path) -> tuple[Path, Path]:
    return root / "config" / "signals.toml", root / "config" / "path_classes.toml"


def _build_exposures(commits, results, matcher, client, owner, repo, signals, offline):
    exposures: list[Exposure] = []
    gaps = 0
    for c in commits:
        if results[c.sha].attribution is not Attribution.AI:
            continue
        classified: dict[str, list[str]] = {}
        for f in c.files:
            cls = matcher.classify(f.path)
            if cls is not None:
                classified.setdefault(f"{cls.name}|{cls.severity}", []).append(f.path)
        if not classified:
            continue

        if offline or client is None:
            verdict = ReviewVerdict.UNDETERMINED.value
        else:
            state = resolve(client, owner, repo, c.sha, c.author_name, signals)
            if state.verdict is ReviewVerdict.GAP:
                gaps += 1
            verdict = state.verdict.value

        for key, paths in classified.items():
            name, severity = key.split("|")
            exposures.append(
                Exposure(c.sha, name, severity, verdict, tuple(sorted(paths)))
            )
    return tuple(exposures), gaps


def cmd_scan(args) -> int:
    root = Path(args.repo).resolve()
    sig_path, cls_path = _configs(Path(args.config_root or "."))
    signals = load_signals(sig_path)
    matcher = PathMatcher(load_path_classes(cls_path))

    commits = read_log(root, max_count=args.max_count)
    cov, results = coverage(commits, signals)
    counts = count_attributions(results)

    client = None if args.offline else GitHubClient()
    exposures, gaps = _build_exposures(
        commits, results, matcher, client,
        args.owner or "unknown", root.name, signals, args.offline,
    )

    scanned_at = datetime.now(UTC).isoformat(timespec="seconds")
    repo_label = f"{args.owner}/{root.name}" if args.owner else root.name

    md = render_markdown(repo_label, scanned_at, cov, counts, exposures, gaps)
    js = render_json(repo_label, scanned_at, cov, counts, exposures, gaps)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "AUTHORSHIP.md").write_text(md, encoding="ascii", newline="\n")
    (out / "authorship.json").write_text(js, encoding="ascii", newline="\n")

    append(
        Path(args.ledger),
        repo_label,
        seal_config(sig_path, cls_path),
        {
            "considered": cov.considered,
            "attributed": cov.attributed,
            "sufficient": cov.sufficient,
            "counts": counts,
            "exposures": len(exposures),
            "review_gaps": gaps,
        },
        [{"sha": c.sha, "class": results[c.sha].attribution.value} for c in commits],
    )

    print(f"scanned {repo_label}: {len(commits)} commits, "
          f"coverage {cov.fraction:.1%} ({'sufficient' if cov.sufficient else 'INSUFFICIENT'})")
    print(f"  wrote {out / 'AUTHORSHIP.md'}")
    print(f"  ledger record appended to {args.ledger}")

    if args.fail_on == "critical-unreviewed" and args.offline:
        print("error: --fail-on critical-unreviewed needs review lookups, and --offline "
              "skips them; the gate cannot be evaluated", file=sys.stderr)
        return 2
    if args.fail_on == "critical-unreviewed":
        bad = critical_unreviewed(exposures)
        if bad:
            print(f"FAIL: {len(bad)} AI-attributed change(s) in a critical path "
                  f"without a distinct human reviewer")
            return 1
    return 0


def cmd_verify(args) -> int:
    result = verify(Path(args.ledger))
    if result.ok:
        print(f"ledger OK: {result.records} record(s), {result.reason}")
        return 0
    where = f" at record {result.failed_at}" if result.failed_at else ""
    print(f"LEDGER FAILED{where}: {result.reason}")
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="authorship",
        description="Deterministic provenance for AI-assisted code.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("scan", help="scan a repository and append a ledger record")
    s.add_argument("repo", nargs="?", default=".")
    s.add_argument("--owner", default=None, help="GitHub owner, for review lookup")
    s.add_argument("--out", default="out")
    s.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    s.add_argument("--config-root", default=None)
    s.add_argument("--max-count", type=int, default=None)
    s.add_argument("--offline", action="store_true", help="skip all review lookups")
    s.add_argument("--fail-on", choices=["none", "critical-unreviewed"], default="none")
    s.set_defaults(func=cmd_scan)

    v = sub.add_parser("verify", help="verify the ledger hash chain")
    v.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    v.set_defaults(func=cmd_verify)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, GitLogError, LedgerError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
