---
name: litter-measure
description: "For any litter role about to report a number as evidence: a speed-up, a latency, a load result, a size, a cost. Seven questions before you trust it, how to measure A against B, and the only four words a verdict may use."
---

# litter-measure: a number with its conditions

Born from: law 11 gave numbers one sentence while `~/.litter` holds `bench/`, `load-bm/` and `load-f2/`
runs whose conditions live only in a log. (How often a number was wrong has not been counted; when a
retro finds one, add it here.)

## Seven questions before you trust a number

1. **Why not twice as good, or half?** If you cannot say what limits it, you do not know what you measured.
2. **Is it set up like production?** Build mode, data size, cache warm or cold, the same flags.
3. **Is it physically possible?** Against the bandwidth, the disk, the CPU, the round trip. A result past
   the limit measures something else (a cache, an error, skipped work).
4. **Were errors counted out?** An error is fast. Count failed requests and wrong outputs separately.
5. **Does it repeat?** At least five runs of each side, alternating A B A B, after a warm-up; report the
   median and the spread. A difference inside the spread is no difference.
6. **Does it matter?** Against what a user notices or the budget the card names.
7. **Did the work happen?** Check the output is right and complete, not empty or short-circuited.

## How

- The same workload, measured the same way, on a machine you checked was idle (`uptime`, nothing else
  heavy running; another team's stack counts).
- Bind it: `litter verify --kind analysis --name bench-<what> --artifact <results file> -- <bench command>`,
  one receipt per side, each on its commit. `--unverified` names what the run did not cover (another
  machine, a bigger dataset).
- Keep the raw numbers in the artifact, not only the summary.

## Verdict

Only one of: **faster**, **slower**, **no measurable difference**, **inconclusive** (and why), with the
median, the spread, the number of runs and the receipts. Never "about the same", "should be faster" or a
single run.
