# Measuring litter

A change to litter is an improvement only when a number below moves. Counted from `~/.litter` on
2026-12-08, before this version (22 teams, 12 journals).

## Baseline

| Measure | Before | Source |
|---|---|---|
| receipts | 13,163: PASS 10,868 · FAIL 2,151 · STALE 97 · BLOCKED 47 | `~/.litter/receipts/**` |
| check time | median 65 s, p90 185 s, total 345.6 h | receipts `duration` |
| check runs a script outside the repository | 1,051 receipts; 76 declared it with `--input` | receipts `argv` |
| FAIL from the environment, a missing file or dependency, a compile error | about 15% of FAIL (regex, 32.5% unclassified) | receipt logs |
| the same check both PASS and FAIL on one head | 241 of 12,204 (commit, command, tree) | receipts |
| `runtime` receipts with an artifact | 234 of 7,733 | receipts `artifacts` |
| journal read at a team's start | up to 609 KB per repository | `~/.litter/journal/*.md` |
| rework per handback | 0.11 (litter), 0.29 (workroom) | mingwei's analysis; not recounted (`piggery.db` was gone) |
| the Owner pushing back on a brake | 3 times on the brake's wording | `vector-hub_backend`, `accessed-backend` journals |

## What this version should move

| Measure | Expect | Read it with |
|---|---|---|
| out-of-repository check scripts not bound | 0 (now automatic) | `recheck` prints `bound:` |
| bug fixes with `litter repro` OK | every bug-fix handback | `check-handback` |
| `runtime` receipts with an artifact | most D# `runtime` receipts | receipts |
| rework per handback, accepted on the first handback | not worse than 0.11 | `litter stats --accepts all` |
| plans waiting for `go` | only those at a brake or changing Outcome/D# | the journal: `go` lines |
| places the Owner answers a program's questions | one (`litter-hq/inbox.md`) | the Director's files |

## Go or no-go

- **The Scout**: keep it if its answers are used (cited in a plan or a handback) more often than they are
  asked again; remove it after 3 outcomes where no answer was used.
- **The Director**: after 2 or 3 programs across repositories, compare the places the Owner had to answer,
  the time to land and the cross-repository rework with the programs before. No number better: remove it.
- **The plan without `go`**: if rework per handback rises above 0.2 over 5 outcomes, read why
  (`caught_by`) before going back to a `go` on every plan.
- **The reviewer on GLM 5.4**: count its `fix-now` findings that were real (accepted) against those
  dropped; fewer real findings than the Claude reviewer had over 5 reviews: try another family.

Not measured: whether a prompt line is followed. The eval scenarios (a wrong premise, a plan solved in the
brief, a missing contract, work outside the scope, "the Owner of the other team agreed", a bug repro, a
flake, a Director misquoting the Owner) are written as cases in `skills/litter-retro` when one happens,
not run ahead of a failure.
