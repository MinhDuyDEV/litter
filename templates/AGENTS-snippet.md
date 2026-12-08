<!-- Paste into a product repository's AGENTS.md and fill in; delete a line that does not apply.
     A project rule wins where it is stricter than the litter law. -->
## litter

- Lanes: at most <n> at once; <a resource> runs one at a time (<how: a lock file, a queue>).
- Journey drivers live in `<e2e/journeys/>`; each has a doctor command for `litter verify --pre`
  (`skills/litter-journeys`).
- The dev stack on this machine (<ports>) is owned by team `<team>`; others ask it, never restart,
  migrate or reset it.
- Checks: `<unit command>` per lane; `<full gate>` once per batch, on the integrated head.
- Also a brake here (litter law 3): <a path or an action this repository protects>.
