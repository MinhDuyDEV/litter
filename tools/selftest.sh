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

echo "selftest: all promises hold"
