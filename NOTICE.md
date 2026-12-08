# Notices

| Part | Source | How it is used |
|---|---|---|
| `templates/litter/manifest.yaml`, `templates/litter/prompts/*.md` | piggery `manifests/slp.yaml`, `manifests/prompts/slp/*.md`, github.com/sting8k/piggery (v0.11.2) | text adapted: the brake, receipts, finding labels and the reviewer added; MIT notice below |
| `rules/litter-law.md` | vhlam.com: "Bàn về multi-agent orchestration và mô hình SLP", "10 Anti Pattern kinh điển khi làm việc với Coding Agent" | ideas only, own wording |
| `tools/litter.py` receipts, `recheck`, `--kind`, `--artifact`, `--unverified`, `recheck --head`; laws 8, 9 (claims have a scope, retries need a reason), the thin end-to-end journey first, the retro's failure and non-trigger case | alliance-work v0.1.18 (github.com/haohao3k/alliance-work): candidate-bound verification reports and acceptance, engineering laws, operating contract, learn-from-failure | ideas only, own code and wording; the repository has no license |
| the Supervisor running the done check again, a bug's FAIL receipt before its PASS, a look at the worktree before the first `go`, a scope thrown away to settle an Unknown, a retro change a check enforces | pstack by Lauren Tan (github.com/cursor/plugins/tree/main/pstack) | ideas only, own wording; pstack is MIT |
| finding labels, "a skill only for a failure seen twice", four evidence lists, the `decision-needed` shape, handback rework triggers | seatwork (github.com/sting9k/seatwork), as vendored in alliance-work | ideas only, own wording; the repository has no license |
| `skills/litter-investigate`, the correction ladder in `skills/litter-retro`, the measuring questions in `skills/litter-measure`, a mock counts only outside the production boundary (law 11) | poteto-kit (github.com/epistex-dev/poteto-kit): `investigate`, `review-comment-to-rule`, verification guides | text adapted; MIT, Copyright (c) 2026 poteto-kit contributors |
| `litter repro` (a FAIL for the right reason before the PASS), `caught_by` on each acceptance, rework escalation by finding | epistex (github.com/linhlban150612/epistex): `fail-on-base`, evals | ideas only, own code and wording; the repository has no license |
| the Director and the Scout, the brake list, a check that lives in the repository, the program file, no gate-to-gate mail but the Director's | mingwei (github.com/MinhDuyDEV/mingwei), the Owner's own design | ideas only, own wording |
| a rule an agent keeps turned into a deterministic check (suppressions in `delta` and `check-handback`, `verify --fails-at`, P7 open to an added check, `accept --preventable-by`), evals for the prompts (`tools/eval.py`), revert rate as the measure of trust | Lauren Tan (poteto): "All Code Is Slop (Except Mine)", AI Engineer, and the note at x.com/poteto/status/2130046873268334977 | ideas only, own code and wording |
| one deciding seat per scope, a question upward refused when a field is missing | paseo-team-orchestration (github.com/Minnyat/paseo-team-orchestration) | ideas only, own wording; MIT |
| the claim kept apart from the run in a handback | paseo-slp-plugin (github.com/duongvm57/paseo-slp-plugin) | ideas only, own wording; MIT |

## piggery: MIT License

Copyright (c) 2026 sting8k

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial
portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT
LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO
EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
USE OR OTHER DEALINGS IN THE SOFTWARE.
