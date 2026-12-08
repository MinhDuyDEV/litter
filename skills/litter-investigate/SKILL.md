---
name: litter-investigate
description: "For a litter Lead or Peer before naming the cause of a bug, a regression, a flake or a slowdown, or before proposing its fix. Reproduce first with a FAIL receipt, hold two hypotheses, read the code path, separate observed from inferred, and say confirmed only after toggling the cause."
---

# litter-investigate: no cause without the code path

Born from: the journals mention "flake" about 620 times and 241 check-and-commit pairs both passed and
failed; fixes named a cause from a symptom, then a second fix followed. Adapted from poteto-kit's
`investigate` (MIT).

## Rules

1. **Reproduce first**, the way a user meets it: `litter verify -- <check>` with a FAIL receipt on the
   commit you start from, failing on an assertion of the behaviour, not on setup (a missing module, file
   or service). Cannot reproduce: say "not reproduced" and list what you tried; that is a result.
2. **Two hypotheses at least**, from different layers (data, timing, config, environment, a recent
   change). For each: what you would see if it were true, and what would refute it. One hypothesis means
   you are anchored.
3. **Read the code path**, not the grep hit: the function, its callers and callees, from the symptom back
   to where the wrong value first appears; cite `path:line`. Run `git log -p -L <start>,<end>:<file>` on
   the lines you suspect: many bugs are one commit.
4. **Observed or inferred**: label each statement `OBSERVED` (a run, a log, the code text) or `INFERRED`.
5. **The cheapest experiment that separates the hypotheses**: a log line, a flag, a bisect, a code path
   disabled in a scratch copy or a throwaway branch. A Scout can read; only a run can show.
6. **"Confirmed" or "root cause" only after a toggle**: change the suspected cause and the symptom
   changes; put it back and the symptom returns, with receipts for both. Otherwise write "most likely
   cause (inferred)".
7. **Fix where it starts** (law 10): never a retry, a sleep, a swallowed error or a special case for the
   failing input. The fix's PASS and the reproduction's FAIL go through `litter repro <fail> <pass>`.
8. **A flake is a bug** with a cause in timing, data or the environment. Record each run's receipt
   (`litter verify --again "flake count"`: an identical PASS is otherwise reused); count passes and fails
   on the same head; look at what differs between them (order, time, a shared
   resource, the stack's state) before a fix.
9. **Stuck after two rounds**: name the measurement that would separate the hypotheses and get it, or ask.

## Write-up (in the handback, or to the Lead as kind `ask` before building on it)

```
Investigation: <expected vs actual, where the user sees it>
Reproduction: REPRODUCED | NOT REPRODUCED | BLOCKED — <FAIL receipt>
H1 <cause>: SUPPORTED | REFUTED | UNTESTED — <path:line, output>
H2 <cause>: …
Cause: <statement> (OBSERVED | INFERRED) at <path:line>[, introduced in <commit>]
Confirmation: <what was toggled, symptom before and after, receipts> | none: inferred
Unknown: …
Fix: <smallest change>; `litter repro` OK
```
