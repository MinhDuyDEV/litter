---
name: litter-retro
description: "For a litter Supervisor or Director when the Owner asks for a retro, or when the Owner corrects the same thing a second time. Turns one failure seen twice into one change, on the highest rung that works (structure, a check, a skill, a prompt line), with a case where it must fire and one where it must not."
---

# litter-retro: one failure, one change

Born from: the Owner pushed back on the same brake three times (the accessed-backend and vector-hub_backend
journals, November 2026), and
the known lists reached K230 without a retro that changed anything. Adapted from poteto-kit's correction
ladder and `review-comment-to-rule` (MIT); the friction labels come from alliance-work (ideas only).

## Read first

- `litter stats --accepts <repo>` (or `all`): rework per handback, accepted on the first handback,
  `caught_by`, what a check could have caught, labels, and what was reverted or fixed after acceptance.
- The journal with `rg` for the labels (`LOOP`, `STALL`, `REWORK`, `COLLISION`, `GAP`, `PROXY`,
  `AUTHORITY_LEAK`, `GHOST_CAPABILITY`, `CEREMONY`, `FLAKE`, `ENV`), `decisions.md`, the handbacks.

## One failure

Pick one that happened at least twice, with its evidence (mail `#N`, `litter accept` rows, receipts).
Write it down: what happened, what should have, who caught it (`caught_by`) and when, what it cost.

## The highest rung that works

1. **Make it impossible**: the repository's structure, a form field, `.litter.json`.
2. **A check**: `litter` (selftest first: a case that fails before the change), a test, a hook.
3. **A line in a skill** a role loads when the situation arises.
4. **A line in a prompt**: only when nothing above works. Remove one first: `tools/budget.sh` holds each
   prompt under its word ceiling, and a ceiling only goes down. Run `python3 tools/eval.py run` before and
   after: a change that does not raise the pass rate is taken out again.
5. **A reviewer**: the most expensive rung; only where a question can change a decision.

Before you change anything, write one case where the change must fire and one where it must not. Look for
a rule or gate to remove (its `caught_by` count is zero, or a cheaper one catches the same) before one to
add.

## Then

- Litter's own prompts and checks are a brake (P7): propose the change to the Owner with the failure, the
  rung, the two cases and the expected effect on `stats`; make it only on the Owner's word.
- Record it in the kit's `docs/promoted.md`: date, failure, rung, change, the two cases.
- After the next outcomes, compare `litter stats --accepts`: no change in the number is not an
  improvement. Once a month: keep, simplify or remove each promoted rule.
