# litter: rules for changing this kit

- A change to litter's prompts, law or checks is brake P7 (it changes what green means): the Owner's word
  first, with the failure it answers (`skills/litter-retro`).
- `bash tools/selftest.sh` and `bash tools/budget.sh` pass before a commit. A new promise of `litter.py`
  gets a selftest case that fails without it.
- A prompt's word ceiling in `tools/budget.sh` only goes down: remove before you add. A rule a check can
  enforce goes into `litter.py`, not a prompt.
- A change to the law, a prompt or a skill: `python3 tools/eval.py run` before and after; keep it only if
  the pass rate rises (or a new scenario for its failure passes without losing another).
- `templates/litter-director/prompts/scout.md` is a copy of `templates/litter/prompts/scout.md`.
- `tools/litter.py` uses the Python standard library only.
- Commit here; never push without the Owner's word. `./install.sh` changes `~/.piggery` (P8).
- What a number in the docs rests on goes beside it (`docs/measure.md`).
