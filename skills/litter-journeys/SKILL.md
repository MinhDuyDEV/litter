---
name: litter-journeys
description: "For a litter Lead or Peer whose card has a runtime D# (a user journey) with no check in the repository that drives it, or whose journey check broke or flakes. How to write the journey driver in the repository, check the stack first, refuse instead of falling back, and leave artifacts the receipt keeps."
---

# litter-journeys: a journey check that travels with the code

Born from: 1,051 receipts ran a script kept outside the repository (under `~/.litter/tools/`), so the
check did not travel with the commit and the next outcome could not reuse it; only 234 of 7,733 `runtime`
receipts kept an artifact; about one FAIL in five came from the environment, not the code (a stack down, a
wrong port, a missing seed). `litter verify` now binds an outside script as an input, but the fix is to
keep the driver in the repository.

## Where it lives

- In the repository, beside its other tests: `e2e/journeys/<journey>.<ext>` or wherever the repository's
  `AGENTS.md` says. It is committed with the code it drives; never under `~/.litter`.
- One driver per journey from the card (at most about five user steps). The next outcome reuses it.

## What it does

1. **Doctor first**, as its own command passed to `--pre`: each port answers, each service is healthy,
   the seed data and the user it logs in as exist, the build is the commit under test. A failing doctor
   makes the receipt BLOCKED, which says "the environment", not FAIL, which says "the code".
2. **Refuse, never fall back.** When the expected stack, port or account is not there, exit through the
   doctor. Never point at a shared dev stack, `:3000` or a production URL because it happened to answer.
   A shared stack belongs to its owning team (the Supervisor's prompt says how to ask it).
3. **Each step asserts what a user sees**: text, URL, a state the user can observe, by role or test id;
   never a class name or an implementation detail.
4. **Leave artifacts**: a screenshot or trace at the end and at a failed step, written to a known path.
5. **Exit 0 only when every step held.** No retry inside the driver to hide a slow step: a wait is for a
   condition (an element, a response), never a sleep.

## How it runs

```bash
litter verify --kind runtime --name <journey> --pre "<doctor command>" \
  --artifact <screenshot path> --unverified "<what it does not reach: another browser, mobile>" \
  -- <driver command>
```

When the journey crosses repositories (a web journey on a new API), add `--with <the other repository>`
so the receipt names both heads.

## When it breaks

- The product changed on purpose (the card says so): change the driver in the same lane and name it in
  the handback; the reviewer checks the assertions still bite (undo the change, see it fail).
- The product did not change: the driver is right until shown wrong (law 10). Use `litter-investigate`.
- It passes and fails on one head: that is a bug with a cause (timing, data, environment), not noise.
  Record each run's receipt, label the acceptance `FLAKE`, and investigate before a third run.
