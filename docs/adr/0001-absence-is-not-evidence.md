# ADR 0001: Absence of a signal is not evidence of human authorship

**Status:** Accepted
**Date:** 2026-08-17

## Context

A tool that reports what share of a codebase was written by a model has to
decide what to do with a commit that says nothing. Most commits say nothing.

The tempting design is two buckets: AI-attributed, and everything else called
human. It produces a clean percentage and it is wrong. Author identity appears
on every commit by construction; it records who ran `git commit`, not how the
code was produced. Under a two-bucket model, a repository with no attribution
practice at all reports that 100% of its code was written by people. The number
is highest precisely where the evidence is weakest.

## Decision

Four classes. `unattributed` is its own bucket and is never folded into
`human_attributed`.

`human_attributed` requires an explicit signal: a trailer naming a non-agent, or
a sign-off. A bare authored commit is `unattributed`.

`automated` commits and merge commits leave the coverage denominator entirely.
Neither is AI-authored nor human-authored in the sense being measured.

Below a configured coverage floor, no authorship percentage is emitted in any
output format. The report states observed coverage, what could not be observed,
and how many additional attributed commits would answer the question.
`authorship_percentage` is structurally `null` in JSON, not a small number.

## Consequences

The first full run covered 44 repositories and 2,884 commits. 2,486 were
automated. Of the 398 remaining, **zero carried any attribution signal**, so
every repository reported `INSUFFICIENT SIGNAL` and no percentage was printed
anywhere.

That is a worse-looking result than a two-bucket model would have produced, and
it is the correct one. The portfolio cannot demonstrate how its code was
written. Reporting "100% human-authored" from the same data would have been a
confident answer to a question the evidence does not reach.

The denominator decision was load-bearing. 86% of commit volume in this
portfolio is machine-generated: nightly agents, dependency bots, release
tooling. Counting those as unattributed would have buried the 398 commits that
actually matter under robot traffic and made every repository look unmeasurable
for the wrong reason.

## Alternatives rejected

**Infer human authorship from a known-human author list.** Requires maintaining
a roster, breaks on contractors and new hires, and still cannot distinguish a
human who typed the code from a human who accepted a completion. It converts an
unknown into an assumption and hides the conversion.

**Emit the percentage with a confidence interval.** A reader takes the number
and drops the interval. Refusal is the only presentation that survives being
quoted out of context.

**Treat merge commits as human.** A merge is a button press. Including them
would have inflated human attribution by the exact commits containing no
original work.

## Limits this decision does not address

The tool measures signal coverage, not truth. A developer who does not record
assistance produces an `unattributed` commit; so does one who has none to
record. Distinguishing a non-adopter from someone concealing model use is
outside what commit metadata can support, and no configuration of this tool
should be read as claiming otherwise.
