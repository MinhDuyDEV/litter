---
lane: <lane, as in the card>
round: 1
status: completed     # completed | partial | not_done | reopen | dependency | blocked
base: <commit>
head: <commit handed back, committed, worktree clean>
branch: <lane branch>
cwd: <absolute path of the lane worktree>
---
<!-- litter check-handback <this file> --card <card> must pass before you send it -->

## Done
- D1: met — receipt: <absolute path of the receipt for head>
- D2: met — read: <path:line>          (only where the card says proof: read)
- D3: not_met — <the real output>
- D4: not_checked — <why>

## Changed
- <every path the diff base..head changes; a glob like src/feature/** may stand for many>

## Removed

## Reproduction (a bug: the FAIL receipt, the PASS receipt, and `litter repro` said OK)

## Verified

## Untested

## Failed

## Unknown

## Known

## Temporary (path:line — TEMPORARY: what removes it)

## Suppressions (path:line — why its cause cannot be fixed now; check-handback fails on one the diff adds and this leaves out)

## Checks added (path — the lint rule, type or test, what it catches; it passes at head, so P7 needs no grant)

## Reopen / Dependency / Blocked (the layer, the evidence, the simpler route)
