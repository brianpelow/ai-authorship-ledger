# Contributing

## Principles

The scanning, classification, and scoring path is deterministic. The same
repository snapshot must always produce the same result. No LLM participates in
producing a finding.

Rules live in `config/`, not in code. A change to what the tool concludes should
be a change to a TOML file whenever that is possible.

A check that passes without exercising what it claims to verify is worse than a
missing check. Tests must be able to fail: assert structural contracts rather
than inspecting prose.

## Setup

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check src tests
```

## Requirements

- Pure ASCII in `src/`, `config/`, and generated output. CI enforces this.
- Tests make no network calls. Inject a fake client.
- Conventional commits.
- Document corrections as ADRs in `docs/adr/` rather than fixing silently.
