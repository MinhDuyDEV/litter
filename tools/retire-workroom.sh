#!/bin/sh
# Moves a machine from workroom to litter: unlinks the mattpocock skills that feed the spec -> tickets ->
# frontier pipeline, takes workroom's templates and rule out of piggery, then installs litter.
# Safe to run again. Everything it takes out is kept under ~/.litter/backups/<time>-retire-workroom/.
# What it keeps, and why: docs/MIGRATE.md.
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
P="$HOME/.piggery"
SKILLS="$HOME/.agents/skills"

# The skills unlinked from ~/.agents/skills, by why. Edit here; the clone they point into is not touched.
DROP_PIPELINE="to-spec to-tickets implement-spec implement wayfinder triage setup-matt-pocock-skills ask-matt"
DROP_ADDS_WORK="retro code-review domain-modeling grill-with-docs improve-codebase-architecture"
DROP_OUTSIDE_PIGGERY="chief-of-staff claude-handoff"
DROP_UNUSED="loop-me setup-ts-deep-modules writing-beats writing-fragments writing-shape"

command -v piggery >/dev/null || { echo "retire: piggery is not on PATH" >&2; exit 1; }
[ -f "$P/config.yaml" ] || { echo "retire: no $P/config.yaml; run 'piggery setup pi' first" >&2; exit 1; }
# install.sh at the end needs piggery v0.11: refuse before anything is taken out.
piggery template --help 2>&1 | grep -Eq '^[[:space:]]+update ' || {
  echo "retire: litter needs piggery v0.11 or later; run 'piggery update', then 'piggery setup --outdated'" >&2; exit 1; }

# The restart at the end stops running workers: refuse while any team is open.
open=$(piggery ps --json --no-start 2>/dev/null \
  | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["teams"]))' 2>/dev/null || echo 0)
if [ "$open" != 0 ]; then
  echo "retire: $open team(s) open; close them first (piggery ps, then piggery --admin team down <id>)" >&2
  exit 1
fi

BK="$HOME/.litter/backups/$(date +%Y%m%d-%H%M%S)-retire-workroom"
mkdir -p "$BK"
echo "backup: $BK"

n=0
if [ -d "$SKILLS" ]; then
  for s in $DROP_PIPELINE $DROP_ADDS_WORK $DROP_OUTSIDE_PIGGERY $DROP_UNUSED; do
    if [ -L "$SKILLS/$s" ]; then
      printf '%s\t%s\n' "$s" "$(readlink "$SKILLS/$s")" >> "$BK/skills-links.tsv"
      rm "$SKILLS/$s"
      n=$((n + 1))
    elif [ -e "$SKILLS/$s" ]; then
      echo "skip $SKILLS/$s: not a symlink, left as it is"
    fi
  done
fi
echo "ok   unlinked $n skills (restore: see docs/MIGRATE.md)"

cp "$P/config.yaml" "$BK/config.yaml"
for t in workroom wr-review; do
  [ -d "$P/templates/$t" ] && mv "$P/templates/$t" "$BK/" && echo "ok   template $t -> backup"
done
# studio's cards point into workroom's procedures; its procedures/ and tools/ stay for the imp-* taskforces
[ -f "$P/templates/studio/manifest.yaml" ] && mv "$P/templates/studio/manifest.yaml" "$BK/studio-manifest.yaml" \
  && echo "ok   template studio (manifest only) -> backup"
[ -f "$P/rules/workroom-skills.md" ] && mv "$P/rules/workroom-skills.md" "$BK/" && echo "ok   rule workroom-skills.md -> backup"

python3 - "$P/config.yaml" <<'EOF'
import re, sys
path = sys.argv[1]
text = open(path).read()
new = re.sub(r'  - file: rules/workroom-skills\.md\n    roles: \[[^\]]*\]\n', '', text)
new = re.sub(r',?\s*"(workroom|studio)/\*"', '', new)
new = re.sub(r'\[\s*,\s*', '[', new)
if new != text:
    open(path, "w").write(new)
    print("ok   config.yaml prompts: workroom and studio entries out")
else:
    print("same config.yaml prompts")
EOF

sh "$HERE/install.sh"

if piggery ps --no-start >/dev/null 2>&1; then
  piggery restart
else
  echo "daemon not running: it reads the new config at its next start"
fi
