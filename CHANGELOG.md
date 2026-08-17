# Changelog

All notable changes to this project are documented here.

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
