#!/usr/bin/env bash
# Proves each promise of litter.py bites, in a throwaway repository and a throwaway LITTER_HOME.
set -euo pipefail
L="$(cd "$(dirname "$0")" && pwd)/litter.py"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
export LITTER_HOME="$T/home"

fail() { echo "selftest FAIL: $*" >&2; exit 1; }
ok() { echo "ok - $*"; }
verify() { python3 "$L" verify "$@" 2>&1 | tail -1; }          # prints "<VERDICT> <receipt>"
recheck() { python3 "$L" recheck "$@" >/dev/null; }

git init -q "$T/repo" && cd "$T/repo"
git config user.email selftest@litter && git config user.name selftest
printf '.env\n' > .gitignore && echo one > f.txt && echo KEY=1 > .env
git add . && git commit -qm init

set -- $(verify --name pass --input .env -- true)
[ "$1" = PASS ] && recheck "$2" || fail "a passing check on an unchanged tree"
pass=$2
ok "PASS, and its receipt holds while nothing changes"

echo two >> f.txt
recheck "$pass" && fail "a tracked edit after the check"
git checkout -q f.txt && recheck "$pass" || fail "the receipt after the edit is undone"
ok "a tracked edit invalidates the receipt"

echo new > untracked.txt
recheck "$pass" && fail "a new untracked file after the check"
rm untracked.txt
ok "a new untracked file invalidates it"

echo KEY=2 > .env
recheck "$pass" && fail "a changed --input file after the check"
echo KEY=1 > .env
ok "a changed ignored input invalidates it"

set -- $(verify --name fail -- false)
[ "$1" = FAIL ] && ! recheck "$2" || fail "a failing check must give a FAIL receipt that recheck refuses"
ok "FAIL is never accepted"

set -- $(verify --name stale -- sh -c 'echo three >> f.txt')
[ "$1" = STALE ] || fail "a check that changes the tree while it runs must be STALE, got $1"
git checkout -q f.txt
ok "a tree changed during the run is STALE"

set -- $(verify --name missing -- no-such-command-litter)
[ "$1" = BLOCKED ] || fail "a command that cannot start must be BLOCKED, got $1"
ok "a check that cannot run is BLOCKED"

echo two >> f.txt
set -- $(verify --name dirty -- true)
recheck "$2" --head HEAD && fail "a receipt from uncommitted changes must not prove a commit"
git checkout -q f.txt
first=$(git rev-parse HEAD)
set -- $(verify --name clean --input .env -- true); clean=$2
git commit -q --allow-empty -m moved
recheck "$clean" --head HEAD && fail "a receipt for another commit"
recheck "$clean" --head "$first" || fail "a clean receipt must prove its commit after HEAD moves on"
echo KEY=2 > .env
recheck "$clean" --head "$first" && fail "a changed --input file under --head"
echo KEY=1 > .env
ok "--head accepts only a clean run on that very commit"

set -- $(verify --name shot --artifact "$T/shot.png" -- sh -c "echo frame > '$T/shot.png'")
[ "$1" = PASS ] || fail "a check that leaves its artifact must PASS, got $1"
echo next-run > "$T/shot.png"
recheck "$2" || fail "a later run overwriting the artifact must not change the receipt"
echo forged > "$LITTER_HOME"/receipts/repo/*-shot.artifacts/0-shot.png
recheck "$2" && fail "an edited kept artifact"
rm "$T/shot.png"
set -- $(verify --name noshot --artifact "$T/shot.png" -- true)
[ "$1" = BLOCKED ] || fail "a check that leaves no artifact it promised must be BLOCKED, got $1"
ok "an artifact is kept with its receipt and bound to it; a missing one is BLOCKED"

printf -- '-- TEMPORARY: drop after the backfill\n' > old.sql && git add old.sql && git commit -qm temporary
base=$(git rev-parse HEAD)
printf '{"concepts": [{"name": "model", "paths": ["**/*.prisma"], "line": "^model \\\\w+"}]}\n' > .litter.json
printf 'model A {}\nmodel B {}\n' > schema.prisma && git rm -q f.txt old.sql
printf '// TEMPORARY: until the client moves\n' > shim.js
git add . && git commit -qm change
out=$(python3 "$L" delta "$base")
grep -Eq 'model +\+2 +-0 ' <<<"$out" || fail "delta must count two new models: $out"
grep -Eq 'files +\+3 +-2 ' <<<"$out" || fail "delta must count three added files and two deleted: $out"
grep -Eq 'TEMPORARY: markers +\+1 +-1 ' <<<"$out" || fail "delta must count one marker added and one removed: $out"
ok "delta counts concepts, files and TEMPORARY: markers added and removed"

# a check's own script kept outside the repository (under the home directory) is bound like an --input
mkdir -p "$T/tools" && printf 'exit 0\n' > "$T/tools/check.sh"
set -- $(HOME="$T" python3 "$L" verify --name outside -- sh -c "sh $T/tools/check.sh" 2>&1 | tail -1)
[ "$1" = PASS ] && recheck "$2" || fail "a check reading a script outside the repository must PASS"
printf 'exit 0 # edited\n' > "$T/tools/check.sh"
recheck "$2" && fail "an edited script outside the repository after the check"
ok "a script outside the repository that the check names is bound to the receipt"

set -- $(verify --name pre-bad --pre false -- true)
[ "$1" = BLOCKED ] || fail "a failing --pre must make the verdict BLOCKED, got $1"
set -- $(verify --name pre-ok --pre true -- false)
[ "$1" = FAIL ] || fail "a passing --pre must leave the check's own verdict, got $1"
ok "a failing precondition is BLOCKED, never FAIL"

git init -q "$T/other" && git -C "$T/other" -c user.email=s@l -c user.name=s commit -q --allow-empty -m one
old=$(git -C "$T/other" rev-parse HEAD)
set -- $(verify --name with --with "$T/other" -- true); with=$2
recheck "$with" --head HEAD --with-head "$old" || fail "a receipt with another repository at the named commit"
git -C "$T/other" -c user.email=s@l -c user.name=s commit -q --allow-empty -m two
recheck "$with" && fail "the other repository moved after the check"
recheck "$with" --head HEAD --with-head "$(git -C "$T/other" rev-parse HEAD)" && fail "--with-head another commit"
set -- $(verify --name with-stale --with "$T/other" -- sh -c "echo x > '$T/other/f'")
[ "$1" = STALE ] || fail "the other repository changed during the run must be STALE, got $1"
rm "$T/other/f"
ok "--with binds another repository's HEAD and tree to the receipt"

printf '{"gate": {"quick": "false"}, "protected": {"P1": ["migrations/**"]}}\n' > .litter.json
mkdir -p tests migrations
printf 'expect(a).toBe(1)\nexpect(b).toBe(2)\n' > tests/a.test.js && printf 'x\n' > tests/gone.test.js
git add . && git commit -qm gate
gated=$(git rev-parse HEAD)
printf '{"gate": {"quick": "true"}, "protected": {}}\n' > .litter.json
printf 'it.skip("a")\nexpect(a).toBe(1)\n' > tests/a.test.js && git rm -q tests/gone.test.js
printf 'drop table x;\n' > migrations/1.sql
git add . && git commit -qm loosen
set -- $(verify --gate quick --base "$gated")
[ "$1" = FAIL ] || fail "--gate must run the gate as committed at --base, not the loosened one, got $1"
python3 "$L" verify --gate quick >/dev/null 2>&1 && fail "--gate without --base"
out=$(python3 "$L" delta "$gated" --protected)
grep -Eq 'test assertions +\+0 +-1 ' <<<"$out" || fail "delta must count assertions removed: $out"
grep -Eq 'skips/only added +1' <<<"$out" || fail "delta must list an added skip: $out"
grep -Eq 'test files deleted +1' <<<"$out" || fail "delta must list a deleted test file: $out"
grep -q 'P1 (data, migration, schema): migrations/1.sql' <<<"$out" || fail "delta --protected must read the brakes at base: $out"
ok "--gate and --protected read .litter.json at the base; delta shows weakened tests"

printf '#!/bin/sh\ngrep -q fixed app.txt\n' > tests/check.sh && echo broken > app.txt
printf '#!/bin/sh\ngrep -q fixed app.txt || { echo "Error: Cannot find module x"; exit 1; }\n' > tests/setup.sh
# the line a runtime check printed when docker could not pull its images (2026-12-08)
printf '#!/bin/sh\ngrep -q fixed app.txt || { echo "error getting credentials - err: exec: \\"docker-credential-osxkeychain\\": executable file not found in \\$PATH"; exit 1; }\n' > tests/stack.sh
git add . && git commit -qm repro
set -- $(verify --name bug -- sh tests/check.sh); bug=$2
[ "$1" = FAIL ] || fail "the reproduction must FAIL first, got $1"
set -- $(verify --name setup -- sh tests/setup.sh); setup=$2
set -- $(verify --name stack -- sh tests/stack.sh); stack=$2
echo fixed > app.txt && git commit -qam fix
set -- $(verify --name bug -- sh tests/check.sh); fixed=$2
python3 "$L" repro "$bug" "$fixed" >/dev/null || fail "a FAIL then a PASS of the same unchanged check"
set -- $(verify --name setup -- sh tests/setup.sh)
python3 "$L" repro "$setup" "$2" >/dev/null && fail "a FAIL from setup"
set -- $(verify --name stack -- sh tests/stack.sh)
python3 "$L" repro "$stack" "$2" >/dev/null && fail "a FAIL from a stack that never came up"
printf '#!/bin/sh\ntrue\n' > tests/check.sh && git commit -qam weaken
set -- $(verify --name bug -- sh tests/check.sh)
python3 "$L" repro "$bug" "$2" >/dev/null && fail "a PASS reached by changing the check"
ok "repro takes a FAIL then a PASS of the same unchanged check, never a setup failure"

base=$(git rev-parse HEAD~1); head=$(git rev-parse HEAD)
set -- $(verify --name done -- true); done_receipt=$2
printf -- '---\nlane: L1\nround: 1\nstatus: completed\nbase: %s\nhead: %s\ncwd: %s\n---\n## Done\n- D1: met — receipt: %s\n## Changed\n- tests/check.sh\n## Verified\nD1\n## Untested\nnone\n## Failed\nnone\n## Unknown\nnone\n' \
  "$base" "$head" "$T/repo" "$done_receipt" > "$T/handback.md"
python3 "$L" check-handback "$T/handback.md" >/dev/null || fail "a handback that matches git and its receipt"
printf -- '## Done check\n- D1 it works — `true`\n- D2 the doc says so — proof: read\n' > "$T/card.md"
python3 "$L" check-handback "$T/handback.md" --card "$T/card.md" >/dev/null && fail "a handback that leaves out the card's D2"
printf -- '## Done check\n- D1 `app.txt` reads fixed — `litter verify --name done -- true` (test)\n' > "$T/card.md"
python3 "$L" check-handback "$T/handback.md" --card "$T/card.md" >/dev/null || fail "a receipt of the card's own command"
printf -- '## Done check\n- D1 it works — `sh tests/check.sh` (test)\n' > "$T/card.md"
python3 "$L" check-handback "$T/handback.md" --card "$T/card.md" >/dev/null && fail "a receipt of another command than the card's"
printf -- '## Done check\n- D1 it works — gate full\n' > "$T/card.md"
python3 "$L" check-handback "$T/handback.md" --card "$T/card.md" >/dev/null && fail "a receipt that is not the card's gate"
sed 's#^- tests/check.sh#- app.txt#' "$T/handback.md" > "$T/h2.md"
python3 "$L" check-handback "$T/h2.md" >/dev/null && fail "a Changed list that is not the diff"
sed 's#^- D1: met — receipt: .*#- D1: not_met — still red#' "$T/handback.md" > "$T/h3.md"
python3 "$L" check-handback "$T/h3.md" >/dev/null && fail "completed with a criterion not met"
sed '/^## Unknown/,$d' "$T/handback.md" > "$T/h4.md"
python3 "$L" check-handback "$T/h4.md" >/dev/null && fail "a handback without the four lists"
ok "check-handback holds a handback to git, its receipts and its card, each receipt to the card's command"

python3 "$L" accept --lane L1 --round 1 --decision REWORK --caught-by gate --label FLAKE >/dev/null
python3 "$L" accept --lane L1 --round 2 --decision ACCEPT --caught-by none >/dev/null
out=$(python3 "$L" stats --accepts repo)
grep -q 'rework per handback 0.50 · accepted on the first handback 0/1' <<<"$out" || fail "stats --accepts: $out"
ok "accept appends decisions that stats --accepts counts"

git init -q --bare "$T/remote.git" && git remote add origin "$T/remote.git"
branch=$(git rev-parse --abbrev-ref HEAD)
python3 "$L" push --granted "" >/dev/null 2>&1 && fail "a push without the Owner's words"
python3 "$L" push --granted "Owner: push it" --receipt "$done_receipt" >/dev/null || fail "a clean push with a receipt for HEAD"
[ "$(git ls-remote origin "refs/heads/$branch" | cut -f1)" = "$(git rev-parse HEAD)" ] || fail "the remote must name HEAD"
printf 'aws = AKIA%s\n' ABCDEFGHIJKLMNOQ > cleared.txt && git add cleared.txt && git commit -qm cleared
python3 "$L" push --granted "Owner: push it" --allow 'AKIA' >/dev/null || fail "a push of a line the Owner cleared"
echo clean > clean.txt && git add clean.txt && git commit -qm clean
python3 "$L" push --granted "Owner: push it" >/dev/null || fail "a push refused for a line the remote already has"
printf 'aws = AKIA%s\n' ABCDEFGHIJKLMNOP > key.txt && git add key.txt && git commit -qm key
python3 "$L" push --granted "Owner: push it" >/dev/null && fail "a push that sends an AWS key"
git reset -q --hard HEAD~1
git clone -q "$T/remote.git" "$T/clone" && git -C "$T/clone" -c user.email=s@l -c user.name=s commit -q --allow-empty -m ahead
git -C "$T/clone" push -q origin HEAD
python3 "$L" push --granted "Owner: push it" >/dev/null && fail "a push while the remote has commits HEAD lacks"
ok "push refuses no grant, a secret and a remote ahead, and reads only what goes; it checks the remote names HEAD"

printf 'node_modules/\n' >> .gitignore && git commit -qam ignore
git worktree add -q "$T/wt" -b wt-branch
mkdir -p "$T/wt/node_modules" && echo x > "$T/wt/node_modules/m.js" && echo KEY=1 > "$T/wt/.env"
python3 "$L" wt-check "$T/wt" --target "$branch" >/dev/null && fail "a worktree with an ignored .env"
rm "$T/wt/.env"
python3 "$L" wt-check "$T/wt" --target "$branch" >/dev/null || fail "a clean worktree whose commits are on the target"
git -C "$T/wt" commit -q --allow-empty -m local
python3 "$L" wt-check "$T/wt" --target "$branch" >/dev/null && fail "a worktree with a commit the target lacks"
ok "wt-check refuses a worktree that would lose ignored files or commits"

git init -q "$T/r2" && cd "$T/r2"
git config user.email selftest@litter && git config user.name selftest
printf 'node_modules/\n' > .gitignore && mkdir -p node_modules tests && echo dep > node_modules/dep.js
echo old > app.txt && git add . && git commit -qm init
b2=$(git rev-parse HEAD)
echo new > app.txt && printf 'x = 1  # type: ignore\n' > lib.py
printf '#!/bin/sh\ntest -f node_modules/dep.js && grep -q new app.txt\n' > tests/new.sh
printf '#!/bin/sh\ntest -f node_modules/dep.js && grep -q . app.txt\n' > tests/old.sh
git add . && git commit -qm feature
h2=$(git rev-parse HEAD)
set -- $(verify --name new --fails-at "$b2" -- sh tests/new.sh)
[ "$1" = PASS ] || fail "a new test that fails without the change must PASS --fails-at, got $1"
python3 "$L" recheck "$2" | grep -q 'FAILs on the behaviour; tests copied in: tests/new.sh' || fail "recheck must show the run without the change"
set -- $(verify --name old --fails-at "$b2" -- sh tests/old.sh)
[ "$1" = FAIL ] || fail "a test that passes without the change (its dependencies borrowed) must FAIL --fails-at, got $1"
ok "--fails-at: a test proves a change only when it fails without it"

set -- $(verify --name plain -- sh tests/new.sh); first=$2
out=$(python3 "$L" verify --name plain -- sh tests/new.sh)
grep -q '^--- reused' <<<"$out" && [ "$(tail -1 <<<"$out")" = "PASS $first" ] || fail "an identical PASS must be reused: $out"
set -- $(verify --name plain --again 'flake count' -- sh tests/new.sh)
[ "$2" != "$first" ] || fail "--again must run the check anew"
set -- $(verify --name plain --kind runtime -- sh tests/new.sh); r1=$2
set -- $(verify --name plain --kind runtime -- sh tests/new.sh)
[ "$2" != "$r1" ] || fail "a runtime check must always run"
ok "an identical PASS that still holds is reused; --again and runtime checks run anew"

out=$(python3 "$L" delta "$b2")
grep -Eq 'check suppressions +\+1 +-0 ' <<<"$out" && grep -q '+ lib.py: x = 1' <<<"$out" || fail "delta must show the suppression: $out"
printf -- '---\nlane: L2\nround: 1\nstatus: completed\nbase: %s\nhead: %s\ncwd: %s\n---\n## Done\n- D1: met — receipt: %s\n## Changed\n- app.txt\n- lib.py\n- tests/*\n## Verified\nD1\n## Untested\nnone\n## Failed\nnone\n## Unknown\nnone\n' \
  "$b2" "$h2" "$T/r2" "$first" > "$T/hb2.md"
python3 "$L" check-handback "$T/hb2.md" >/dev/null && fail "a suppression the handback does not explain"
printf '## Suppressions\n- lib.py:1 — the stub has no types yet\n' >> "$T/hb2.md"
python3 "$L" check-handback "$T/hb2.md" >/dev/null || fail "a suppression the handback explains"
ok "a lint or type suppression shows in delta and needs its reason in the handback"

python3 "$L" accept --handback "$T/hb2.md" --decision REWORK --caught-by review --preventable-by lint >/dev/null
python3 "$L" accept --handback "$T/hb2.md" --round 2 --decision ACCEPT --caught-by none >/dev/null
out=$(python3 "$L" stats --accepts r2)
grep -q 'a check could have caught it: lint 1' <<<"$out" || fail "stats must count what a check could have caught: $out"
grep -q 'reverted 0 · touched by a later `fix` commit 0' <<<"$out" || fail "nothing happened after the acceptance yet: $out"
git revert --no-edit HEAD >/dev/null && echo fixed > app.txt && git commit -qam 'fix: the app text'
out=$(python3 "$L" stats --accepts r2)
grep -q 'reverted 1 (L2) · touched by a later `fix` commit 1 (L2)' <<<"$out" || fail "stats must follow a revert and a later fix: $out"
ok "accept --handback records base and head; stats follows reverts and later fixes"

git worktree add -q "$T/r2wt" -b bugfix
(cd "$T/r2wt" && mkdir -p tests && echo broken > bug.txt && printf '#!/bin/sh\ngrep -q fixed bug.txt\n' > tests/bug.sh && git add . && git commit -qm 'test: the bug')
set -- $(verify --cwd "$T/r2wt" --name bug2 -- sh tests/bug.sh); f2=$2
(cd "$T/r2wt" && echo fixed > bug.txt && git commit -qam 'fix: the bug')
set -- $(verify --cwd "$T/r2wt" --name bug2 -- sh tests/bug.sh); p2=$2
[ "$(dirname "$p2")" = "$LITTER_HOME/receipts/r2" ] || fail "a worktree's receipt must be filed under its repository, got $p2"
git worktree remove --force "$T/r2wt"
python3 "$L" repro "$f2" "$p2" >/dev/null || fail "repro once the lane's worktree is gone: $(python3 "$L" repro "$f2" "$p2")"
ok "a lane's receipts are filed under its repository; repro reads the main checkout once the worktree is gone"
cd "$T/repo"

# PATH without piggery: the check must not depend on, or start, a daemon on the machine running selftest
nopig() { PATH=/usr/bin:/bin "$@"; }
nopig python3 "$L" director init "$T/hq" >/dev/null || fail "director init"
[ -f "$T/hq/AGENTS.md" ] && [ -d "$T/hq/.git" ] && [ -f "$LITTER_HOME/director" ] || fail "init must lay out the desk and name it"
echo mine >> "$T/hq/notes.md"
nopig python3 "$L" director init "$T/hq" >/dev/null && grep -q mine "$T/hq/notes.md" || fail "init again must keep what the Director wrote"
nopig python3 "$L" director init "$T/hq2" >/dev/null 2>&1 && fail "a second Director on one machine"
(cd "$T/repo" && nopig python3 "$L" director check >/dev/null) && fail "director check outside the Director's directory"
(cd "$T/hq" && nopig python3 "$L" director check >/dev/null) || fail "director check in its directory"
ok "one Director per machine: init lays out its desk, check refuses another place"

echo "selftest: all promises hold"
