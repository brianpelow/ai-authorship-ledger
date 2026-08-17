# Security Policy

## Reporting

Open a security advisory through GitHub's private vulnerability reporting on
this repository. Do not open a public issue for a suspected vulnerability.

## Scope

This tool reads git history and, optionally, the public GitHub API. It does not
write to any repository it scans and requires no write scope.

`GITHUB_TOKEN` is read from the environment when present and used only to raise
the API rate limit. It is never written to any output artifact or ledger record.

## What the ledger contains

Ledger records seal commit SHAs, authorship classifications, coverage figures,
and the full text of the configuration files. They do not contain commit
message bodies, diffs, file contents, or author email addresses.
