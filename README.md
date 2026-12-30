# ai-authorship-ledger

Deterministic provenance for AI-assisted code.

Answers one question: **did model-written code reach a regulated path without a
distinct human reviewer?** That is the question a regulator asks about a
codebase in 2026, and most organizations cannot answer it about their own.

No LLM. Every conclusion derives from declared rules in `config/`, and every
scan seals those rules into a hash-chained record.

---

## The finding

Run against the 44 repositories of this portfolio in August 2026:

| Measure | Result |
|---------|--------|
| Repositories scanned | 44 |
| Total commits | 2,884 |
| Automated (bots, nightly agents, release tooling) | 2,486 |
| Human-eligible commits considered | 398 |
| Commits carrying any attribution signal | **0** |
| Portfolio-wide coverage | **0.00%** |
| Repositories meeting the 30% floor | **0 of 44** |

Every repository reports `INSUFFICIENT SIGNAL`. No authorship percentage is
printed for any of them.

Read that precisely. It is **not** a finding that no AI wrote this code. It is a
finding that **this portfolio cannot demonstrate the answer either way.** 398
commits were written by a person or with a model's help, and not one of them
records which.

The author of this tool built the corpus it indicts. That is the point: the
question is unanswerable for almost every codebase in existence right now,
including the ones written by people who care about the answer.

---

## Why no percentage below the floor

A figure computed from thin signal coverage is not a small number with a
caveat. It is a number about nothing.

If four percent of commits carry attribution and one of them names an agent,
"25% AI-authored" is arithmetic performed on noise. This tool refuses to print
it. Below the configured floor (default 30%) the report states observed
coverage, what could not be observed, and how many additional attributed
commits would make the question answerable.

## Four classes, not two

| Class | Meaning |
|-------|---------|
| `ai_attributed` | A declared trailer names a declared agent, or the author is one |
| `human_attributed` | An explicit trailer or sign-off, matching no agent and no bot |
| `unattributed` | No attribution signal at all |
| `automated` | Bot author or declared bot subject prefix |

`unattributed` is never folded into `human_attributed`. Author identity appears
on every commit by construction, so it carries no information about how the code
was produced. Treating a bare commit as human-authored would let any repository
with no attribution practice report that its code was written by people.

`automated` and merge commits are excluded from the coverage denominator. In
this portfolio that exclusion moved the denominator from 2,884 to 398: **86% of
commit volume is machine-generated.** Counting nightly agents as unattributed
would have buried the real measurement under robot traffic.

---

## Closing the gap

The fix is small, and stating it is part of the finding.

Record assistance as a trailer on every commit a model helped write, and name
the exact model, not just the tool:

```
Assisted-by: Claude (claude-opus-5-5)
```

The model identifier matters for the same reason it matters in a decision
record: "Claude" or "Copilot" names a product that changes underneath you, and a
replay or an audit needs the version that actually wrote the change.

To make it the default, use a commit template:

```bash
git config --local commit.template .gitmessage
printf '\n\nAssisted-by: \n' > .gitmessage
```

Or enforce it in a `commit-msg` hook, or adopt a tool that emits the trailer
automatically. Claude Code writes `Co-authored-by:` when configured to; GitHub
Copilot and Cursor can be wired similarly.

**This portfolio adopted it on December 13, 2026.** Every commit made with
model assistance since then carries `Assisted-by:` with the model version. A
test checks that the shipped `config/signals.toml` classifies that trailer as
AI-attributed, so the practice and the tool cannot drift apart. Rerun the scan
to see coverage from that date forward; the August figure above stands for the
history before it. The trailer keys and agent identities
this tool recognizes are declared in `config/signals.toml` and are meant to be
edited.

**One caveat, stated plainly.** Adopting trailers today fixes coverage from
today forward. The 398 commits written before then stay permanently unattributable:
the information was never recorded and cannot be reconstructed. Provenance is
not retroactive, which is the strongest argument for starting now.

---

## Usage

```bash
uv run authorship scan . --owner myorg
uv run authorship scan . --owner myorg --fail-on critical-unreviewed
uv run authorship verify
```

`scan` exits 0 by default even when it finds exposure. Gating is opt-in: a gate
that fails on "cannot tell" teaches engineers to bypass it, and a false positive
costs a gating control its authority faster than a missed finding costs it
coverage.

`--offline` skips all review lookups. It cannot be combined with `--fail-on
critical-unreviewed`: with no lookups there is nothing to gate on, so the scan
exits 2 instead of passing. Review state is resolved only for commits
already classified `ai_attributed`, so API cost is proportional to the finding
rather than to the corpus. This bounds the claim: the reported review rate is
the review rate **of AI-attributed commits**, not of the repository.

## Review verdicts

| Verdict | Meaning |
|---------|---------|
| `reviewed` | An APPROVED review by a login that is neither the author nor a declared agent or bot |
| `unreviewed` | A pull request exists; no qualifying approval |
| `undetermined` | No pull request association. Direct push, or outside the API window |
| `gap` | The lookup failed or rate-limited |

Self-approval is not review. `undetermined` is not `unreviewed`: the API
supplied no review fact, so none is asserted. A failed call records a gap and
can never become an all-clear.

## The ledger

Each scan appends a record chained by `prev_hash`. Records seal the **full text**
of the configuration that produced them, not a hash of it: a hash proves the
rules did not change but cannot say what they were, and a rule set nobody can
read does not satisfy a claim of reproducibility.

`verify` recomputes every digest and follows the chain, reporting which record
failed. Recomputing a tampered record's own hash does not repair the chain, as
the following record's `prev_hash` then points at a hash that no longer exists.

## Limits

- **Attribution signals are self-reported.** This tool measures their coverage
  and consistency, not the ground truth of authorship. A developer who does not
  record assistance produces an unattributed commit, and an honest one who does
  produces an attributed commit. It cannot distinguish a liar from a
  non-adopter.
- **Review state is only as good as the API's PR association**, which does not
  cover direct pushes or very old commits.
- **The path-class map is a judgement**, declared in `config/path_classes.toml`
  and meant to be argued with.

## License

Apache-2.0.
