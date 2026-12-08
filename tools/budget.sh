#!/usr/bin/env bash
# The prompts stay small: every instruction added makes the others less likely to be followed. Each file has
# a word ceiling that only ever goes down (lower it here when a file shrinks); the five files litter had
# before the Director and the Scout share a ceiling of 4,104 words, what they held on 2026-12-08.
set -euo pipefail
cd "$(dirname "$0")/.."
fail() { echo "budget FAIL: $*" >&2; exit 1; }
words() { wc -w < "$1" | tr -d ' '; }

ceiling() {  # file, ceiling
  local n; n=$(words "$1")
  [ "$n" -le "$2" ] || fail "$1 has $n words, its ceiling is $2: remove before you add"
}
ceiling rules/litter-law.md 1014
ceiling templates/litter/prompts/supervisor.md 1500
ceiling templates/litter/prompts/lead.md 1000
ceiling templates/litter/prompts/peer.md 320
ceiling templates/litter/prompts/reviewer.md 285
ceiling templates/litter/prompts/scout.md 310
ceiling templates/litter-director/prompts/director.md 710
total=0
for f in rules/litter-law.md templates/litter/prompts/{supervisor,lead,peer,reviewer}.md; do
  total=$((total + $(words "$f")))
done
[ "$total" -le 4104 ] || fail "law + supervisor + lead + peer + reviewer = $total words, over 4104"

cmp -s templates/litter/prompts/scout.md templates/litter-director/prompts/scout.md ||
  fail "templates/litter-director/prompts/scout.md must be a copy of templates/litter/prompts/scout.md"

# a role is never told about a tool it lacks: peer, reviewer and scout have no `agent` tool
for f in templates/litter/prompts/{peer,reviewer,scout}.md; do
  ! grep -q '{tool:agent}' "$f" || fail "$f names {tool:agent}, which that role does not have"
done

for d in skills/*/; do
  s="$d/SKILL.md"; name=$(basename "$d")
  [ -f "$s" ] || fail "$d has no SKILL.md"
  ceiling "$s" 600
  grep -q "^name: $name\$" "$s" || fail "$s: name must be $name"
  desc=$(sed -n 's/^description: //p' "$s")
  [ -n "$desc" ] && [ "${#desc}" -le 1024 ] || fail "$s: description missing or over 1024 characters"
done
echo "budget: law+roles $total/4104 words; every prompt and skill under its ceiling"
