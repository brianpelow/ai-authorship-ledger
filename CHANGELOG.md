# Changelog

All notable changes to this project are documented here.

## 2026-12-30

### Fixed
- **Only the first trailer of a commit was read.** A commit signed off by a person and co-authored by an agent was counted as human. Earlier ledger records understate AI-attributed commits for that reason.
- `--offline` with `--fail-on critical-unreviewed` passed without checking anything. It is now an error.
- Review state uses the merged pull request, and an approval by the pull request's own author never counts.

### Security
- GitHub Actions are pinned to commit hashes, and workflows run with read-only tokens unless a job needs more.
- The dependency lock file is committed, checked in CI and refreshed.

## [Unreleased]

### Changed

- "Closing the gap" recommends naming the exact model in the trailer
  (`Assisted-by: Claude (claude-opus-5-5)`) and records that this portfolio
  adopted the practice on December 13, 2026. The August finding is dated.

### Added

- A test that the shipped `config/signals.toml` classifies the portfolio's
  trailer as AI-attributed.

## [0.1.0] - 2026-08-17

### Added

- Four-class commit attribution: `ai_attributed`, `human_attributed`,
  `unattributed`, `automated`. Absence of a signal is never treated as evidence
  of human authorship (ADR 0001).
- Declarative configuration in `config/signals.toml` and
  `config/path_classes.toml`. Loading fails loud on any malformed input rather
  than substituting defaults.
- `git log --numstat` parsing with explicit handling for binary files, renames
  in both forms, and merge commits.
- Path risk classification with path-aware glob semantics. `fnmatch` has no
  separator concept and silently failed to match root-level paths.
- Distinct-human review resolution for AI-attributed commits. Self-approval is
  not review; a missing PR association is `undetermined`, not `unreviewed`; a
  failed lookup records a gap and never an all-clear.
- Append-only hash-chained ledger sealing the full text of the configuration
  that produced each record.
- `scan`, `verify` commands. Gating is opt-in via `--fail-on`.
- First run: 44 repositories, 2,884 commits, 0.00% attribution coverage.
