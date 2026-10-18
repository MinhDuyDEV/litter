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
recheck() { python3 "$L" recheck "$1" >/dev/null; }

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

base=$(git rev-parse HEAD)
printf '{"concepts": [{"name": "model", "paths": ["**/*.prisma"], "line": "^model \\\\w+"}]}\n' > .litter.json
printf 'model A {}\nmodel B {}\n' > schema.prisma && git rm -q f.txt
git add . && git commit -qm change
out=$(python3 "$L" delta "$base")
grep -Eq 'model +\+2 +-0 ' <<<"$out" || fail "delta must count two new models: $out"
grep -Eq 'files +\+2 +-1 ' <<<"$out" || fail "delta must count two added files and one deleted: $out"
ok "delta counts concepts and files added and removed"

echo "selftest: all promises hold"
