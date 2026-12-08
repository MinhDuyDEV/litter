#!/usr/bin/env python3
"""litter: receipts that bind a check's result to the exact code it ran on, and the checks around them:
the delta of a change, a handback against git, a bug's reproduction, a push, a worktree's removal, the
acceptance log and the machine's setup. Standard library only.

  litter verify [--name N] [--kind test|runtime|analysis] [--input FILE]... [--artifact FILE]...
                [--unverified TEXT]... [--timeout S] [--cwd DIR] [--with DIR]... [--pre CMD]
                [--fails-at COMMIT] [--again WHY] (--gate quick|full --base COMMIT | -- CMD ARGS...)
  litter recheck RECEIPT [--head COMMIT] [--with-head COMMIT]...
  litter repro FAIL_RECEIPT PASS_RECEIPT
  litter delta BASE[..HEAD] [--config FILE] [--protected]
  litter check-handback FILE [--card FILE]
  litter accept (--handback FILE | --lane L --round N) --decision ACCEPT|REWORK|BLOCKED --caught-by C
                [--preventable-by lint|type|test|structure] [--label X]... [--repo R]
  litter push --granted "OWNER'S WORDS" [--cwd DIR] [--remote R] [--branch B] [--receipt R]... [--allow RE]...
  litter wt-check DIR --target BRANCH
  litter stats TEAM | litter stats --accepts [REPO]
  litter doctor [--cwd DIR]
  litter director init [DIR] | litter director check
"""

import argparse
import collections
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOME = Path(os.environ.get("LITTER_HOME", Path.home() / ".litter"))
KIT = Path(__file__).resolve().parents[1]  # the litter checkout this file lives in (install.sh links to it)
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|e2e|[^/]*-e2e)/|\.(test|spec)\.[^/]+$|_test\.[^/]+$")
DOC_PATH = re.compile(r"\.(md|mdx|rst|adoc)$|(^|/)docs/")
# a line that asserts something, and a line that turns a test off or narrows a run to one test
ASSERTION = re.compile(r"\b(assert\w*|expect\w*|should\w*|require\.\w+)\s*[(.!]|\bassert\s|\bt\.(Error|Fatal|Fail)\w*\(")
SKIP = re.compile(r"\b(it|test|describe|context|suite)\.(skip|only|todo|fixme)\b|\bx(it|test|describe)\s*\(|"
                  r"\bf(it|describe)\s*\(|\bt\.Skip\w*\(|@Disabled\b|@Ignore\b|pytest\.mark\.(skip|xfail)|\bxfail\b")
# a FAIL that comes from setting up rather than from the behaviour under test
SETUP_FAILURE = re.compile(r"command not found|Cannot find module|ModuleNotFoundError|No module named|"
                           r"error TS\d{4}|SyntaxError|ECONNREFUSED|EADDRINUSE|cannot find package|"
                           r"compil(e|ation) (error|failed)|failed to compile|no such file or directory|"
                           r"executable file not found|error getting credentials|Cannot connect to the Docker daemon", re.I)
# a line that turns a lint rule or the type checker off instead of fixing what it found
SUPPRESS = re.compile(r"eslint-disable|@ts-(ignore|expect-error|nocheck)\b|biome-ignore|#\s*type:\s*ignore|#\s*noqa\b|"
                      r"pylint:\s*disable|//\s*nolint\b|@SuppressWarnings|#!?\[allow\(|\bas any\b|"
                      r"\b(istanbul|c8|v8) ignore\b|NOSONAR|rubocop:disable")
# ignored directories of installed dependencies: a run at another commit borrows them instead of installing
DEPENDENCY_DIRS = {"node_modules", ".venv", "venv"}
SECRETS = [  # what a push refuses in the lines it sends
    ("private key", re.compile(r"-----BEGIN (RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY")),
    ("AWS access key", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{60,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe live key", re.compile(r"\b[rs]k_live_[0-9A-Za-z]{20,}")),
    ("API key", re.compile(r"\bsk-(proj-|ant-)?[A-Za-z0-9_\-]{32,}")),
    ("assigned secret", re.compile(r"(?i)(secret|passw(or)?d|api[_-]?key|access[_-]?token|private[_-]?key)"
                                   r"[\"']?\s*[:=]\s*[\"'][^\"'\s]{12,}[\"']")),
]
BRAKES = {"P1": "data, migration, schema", "P2": "auth, secrets", "P3": "public contract",
          "P4": "money, paid quota", "P5": "push, deploy, publish", "P6": "messages outside the team",
          "P7": "what green means", "P8": "host-wide install or config"}
REBUILDABLE = ["node_modules/", "dist/", "build/", ".next/", ".nuxt/", ".turbo/", ".nx/", "coverage/", ".cache/",
               "target/", "__pycache__/", ".venv/", "venv/", ".pytest_cache/", "*.pyc", "*.tsbuildinfo", ".DS_Store"]
CAUGHT_BY = ["none", "gate", "lead-diff", "review", "supervisor", "director", "owner", "escaped"]
PREVENTABLE_BY = ["lint", "type", "test", "structure"]
AFTER_DAYS = 14  # how long after an acceptance a revert or a fix commit still counts against it
LABELS = ["LOOP", "STALL", "REWORK", "COLLISION", "GAP", "PROXY", "AUTHORITY_LEAK", "GHOST_CAPABILITY",
          "CEREMONY", "FLAKE", "ENV"]
TESTED_PIGGERY = ["v0.14.0"]
STATUSES = ["completed", "partial", "not_done", "reopen", "dependency", "blocked"]


def git(root, *args, binary=False):
    ran = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if ran.returncode != 0:
        sys.exit(f"litter: git {' '.join(args)}: {ran.stderr.decode(errors='replace').strip()}")
    return ran.stdout if binary else ran.stdout.decode(errors="replace")


def git_code(root, *args):
    """The exit code of a git command whose answer is its code (is-ancestor, show of a missing file)."""
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True).returncode


def config_at(root, rev):
    """.litter.json as committed at rev ({} when there is none): what a candidate cannot loosen."""
    ran = subprocess.run(["git", "-C", str(root), "show", f"{rev}:.litter.json"], capture_output=True)
    if ran.returncode != 0:
        return {}
    try:
        return json.loads(ran.stdout)
    except ValueError as e:
        sys.exit(f"litter: {rev}:.litter.json: {e}")


def load_receipt(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        sys.exit(f"litter: cannot read the receipt {path}: {e}")


def file_digest(path):
    p = Path(path)
    if p.is_symlink():
        return "link:" + os.readlink(p)
    if p.is_dir():
        return "dir"  # a nested repository that ls-files lists as one entry
    if not p.exists():
        return "missing"
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(head, diff, untracked, inputs):
    """One digest for HEAD, the diff on top of it, the untracked files [(path, digest)] and the inputs."""
    h = hashlib.sha256()
    h.update(head.encode() + b"\0" + hashlib.sha256(diff).digest())
    for p, d in untracked:
        h.update(p + b"\0" + d.encode() + b"\0")
    for i in inputs:
        h.update(i.encode() + b"\0" + file_digest(i).encode() + b"\0")
    return h.hexdigest()


def snapshot(cwd, inputs):
    """What the candidate is: HEAD, every change to tracked files, every untracked file that git does not
    ignore, and the named input files (ignored configuration a check reads)."""
    root = git(cwd, "rev-parse", "--show-toplevel").strip()
    head = git(root, "rev-parse", "--verify", "HEAD").strip()
    diff = git(root, "diff", "HEAD", "--binary", "--no-ext-diff", "--no-textconv", "--no-color", binary=True)
    listed = git(root, "ls-files", "-z", "--others", "--exclude-standard", binary=True).split(b"\0")
    untracked = [(p, file_digest(os.path.join(root, os.fsdecode(p)))) for p in sorted(p for p in listed if p)]
    return {"root": root, "head": head, "digest": fingerprint(head, diff, untracked, inputs),
            "clean": not diff and not untracked}


def outside_scripts(command, cwd, root):
    """Files under the home directory but outside the repository that the command names, inside a shell's
    -c string too: a check's own script kept elsewhere is part of what its receipt proves."""
    home, root = os.path.realpath(Path.home()), os.path.realpath(root)
    words = []
    for word in command:
        words.append(word)
        if " " in word:
            try:
                words.extend(shlex.split(word))
            except ValueError:
                pass
    found = []
    for word in words:
        word = word.split("=", 1)[1] if word.startswith("-") and "=" in word else word
        if "/" not in word and not word.startswith("~"):
            continue
        path = os.path.realpath(os.path.join(cwd, os.path.expanduser(word)))
        inside = lambda d: path == d or path.startswith(d + os.sep)
        if os.path.isfile(path) and inside(home) and not inside(root) and path not in found:
            found.append(path)
    return found


def run_check(command, cwd, log, timeout):
    """Runs the check without a shell, its own process group, output to the log. Returns (exit, error)."""
    with open(log, "wb") as out:
        try:
            proc = subprocess.Popen(command, cwd=cwd, stdout=out, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            return None, f"could not start {command[0]}: {e.strerror}"
        try:
            return proc.wait(timeout=timeout), None
        except subprocess.TimeoutExpired:
            error = f"timed out after {timeout}s"
        except KeyboardInterrupt:
            error = "interrupted"
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
                proc.wait(timeout=5)
                break
            except (ProcessLookupError, subprocess.TimeoutExpired):
                continue
        return None, error


def run_at_base(root, cwd, base, command, inputs, log, timeout):
    """The check on base with this tree's added and changed test files copied in, in a scratch worktree that
    borrows the installed dependencies: a test that proves a change fails without it (law 10)."""
    tmp = Path(tempfile.mkdtemp(prefix="litter-fails-at-"))
    wt = tmp / "base"
    git(root, "worktree", "add", "--detach", "--quiet", str(wt), base)
    try:
        changed = git(root, "diff", "--name-only", "--no-renames", "--diff-filter=AM", base, "--").splitlines()
        changed += git(root, "ls-files", "--others", "--exclude-standard").splitlines()
        copied = sorted(p for p in set(changed) if TEST_PATH.search(p))
        for p in copied + [os.path.relpath(i, root) for i in inputs if i.startswith(root + os.sep)]:
            if os.path.isfile(os.path.join(root, p)):
                (wt / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(os.path.join(root, p), wt / p)
        linked = []
        for entry in git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory").split("\0"):
            e = entry.rstrip("/")
            if e and Path(e).name in DEPENDENCY_DIRS and not os.path.lexists(wt / e):
                (wt / e).parent.mkdir(parents=True, exist_ok=True)
                os.symlink(os.path.join(root, e), wt / e)
                linked.append(e)
        exit_code, error = run_check(command, wt / os.path.relpath(cwd, root), log, timeout)
    finally:
        subprocess.run(["git", "-C", root, "worktree", "remove", "--force", str(wt)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)
    setup = next((line.strip()[:160] for line in Path(log).read_text(errors="replace").splitlines()
                  if SETUP_FAILURE.search(line)), None)
    outcome = "blocked" if error else "passes" if exit_code == 0 else "setup" if setup else "behaviour"
    return {"base": base, "copied": copied, "linked": linked, "exit": exit_code, "error": error,
            "outcome": outcome, "line": setup, "log": str(log), "log_sha256": file_digest(log)}


def identical_pass(folder, want, artifacts, fails_at):
    """A PASS receipt of the very same check on the very same code that still holds, if one exists."""
    for f in sorted(folder.glob("*.json"), reverse=True):
        text = f.read_text(errors="replace")
        if want["digest"] not in text:
            continue
        try:
            r = json.loads(text)
        except ValueError:
            continue
        same = ({k: r.get(k) for k in want} == want and r.get("verdict") == "PASS" and not r.get("pre")
                and [x["from"] for x in r.get("artifacts", [])] == artifacts
                and (r.get("fails_at") or {}).get("base") == fails_at)
        if same and not receipt_problems(r):
            return f, r
    return None, None


def cmd_verify(a):
    command = a.command[1:] if a.command[:1] == ["--"] else a.command
    cwd = os.path.abspath(a.cwd)
    root = git(cwd, "rev-parse", "--show-toplevel").strip()
    gate = None
    if a.gate:
        if command:
            sys.exit("litter verify: give --gate or a command after --, not both")
        if not a.base:
            sys.exit("litter verify: --gate needs --base <commit>: the gate is read as committed there, so a "
                     "candidate cannot narrow it")
        base = git(root, "rev-parse", "--verify", a.base + "^{commit}").strip()
        line = config_at(root, base).get("gate", {}).get(a.gate)
        if not line:
            sys.exit(f"litter verify: {base[:12]}:.litter.json has no gate.{a.gate}")
        command, gate = shlex.split(line), {"name": a.gate, "base": base, "line": line}
    if not command:
        sys.exit("litter verify: give the check after --, e.g. litter verify -- pnpm test")
    named = [os.path.abspath(i) for i in a.input]
    found = [p for p in outside_scripts(command, cwd, root) if p not in named]
    inputs = named + found
    others = [os.path.abspath(w) for w in a.with_repo]
    before = snapshot(cwd, inputs)
    before_with = [snapshot(w, []) for w in others]
    name = a.name or (f"gate-{a.gate}" if gate else
                      re.sub(r"[^A-Za-z0-9._-]+", "-", " ".join(command[:3])).strip("-")[:40] or "check")
    # filed by the repository, not by the worktree: a lane's worktree has whatever name its maker chose
    repo = main_root(before["root"])
    folder = HOME / "receipts" / Path(repo).name
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stem, n = f"{stamp}-{name}", 1
    while (folder / f"{stem}.json").exists():  # the same check twice in one second keeps both receipts
        n += 1
        stem = f"{stamp}-{name}-{n}"
    receipt_path, log = folder / f"{stem}.json", folder / f"{stem}.log"
    fails_at = git(root, "rev-parse", "--verify", a.fails_at + "^{commit}").strip() if a.fails_at else None

    # the same check on the same code again proves nothing new (law 8); a journey's or a doctored check's
    # world lies outside the digest, so those always run
    if a.kind != "runtime" and not a.pre and not a.again:
        want = {"command": command, "cwd": cwd, "kind": a.kind, "digest": before["digest"], "inputs": inputs,
                "gate": gate, "with": before_with}
        old_path, old = identical_pass(folder, want, [os.path.abspath(x) for x in a.artifact], fails_at)
        if old:
            print(f"--- reused: this check passed on this exact code at {old['started']};"
                  f" `--again <why>` runs it anew")
            print(f"PASS {old_path}")
            return 0

    started = time.time()
    exit_code, error, pre = None, None, None
    if a.pre:  # a doctor for the environment: when it fails, the check proves nothing either way
        pre_command, pre_log = shlex.split(a.pre), folder / f"{stem}.pre.log"
        pre_exit, pre_error = run_check(pre_command, cwd, pre_log, a.timeout)
        pre = {"command": pre_command, "exit": pre_exit, "error": pre_error, "log": str(pre_log),
               "log_sha256": file_digest(pre_log)}
        if pre_error or pre_exit != 0:
            error = f"the precondition failed ({pre_error or f'exit {pre_exit}'}), so the check did not run: {a.pre}"
            log.write_bytes(b"")
    if not error:
        exit_code, error = run_check(command, cwd, log, a.timeout)
    after = snapshot(cwd, inputs)
    after_with = [snapshot(w, []) for w in others]
    # an artifact (screenshot, trace) is copied next to the receipt, so a later run cannot change it
    artifacts, missing = [], []
    for i, path in enumerate(a.artifact):
        if not os.path.isfile(path):
            missing.append(path)
            continue
        kept = folder / f"{stem}.artifacts" / f"{i}-{Path(path).name}"
        kept.parent.mkdir(exist_ok=True)
        shutil.copy2(path, kept)
        artifacts.append({"path": str(kept), "from": os.path.abspath(path), "sha256": file_digest(kept)})
    if missing and exit_code == 0 and not error:
        error = "it left no artifact " + ", ".join(missing)
    moved = [b["root"] for b, c in zip(before_with, after_with) if b["digest"] != c["digest"]]
    if after["digest"] != before["digest"] or moved:
        verdict = "STALE"  # the code changed while the check ran: the result belongs to no one version
    elif error:
        verdict = "BLOCKED"
    else:
        verdict = "PASS" if exit_code == 0 else "FAIL"
    base_run = None
    if fails_at and verdict == "PASS":
        base_run = run_at_base(root, cwd, fails_at, command, inputs, folder / f"{stem}.fails-at.log", a.timeout)
        if base_run["outcome"] == "passes":
            verdict = "FAIL"
            error = f"it passes on {fails_at[:12]} too, without the change, so it does not prove the change (law 10)"
        elif base_run["outcome"] == "blocked":
            verdict = "BLOCKED"
            error = f"it could not run on {fails_at[:12]}: {base_run['error']}"

    receipt = {
        "version": 1, "name": name, "kind": a.kind, "command": command, "cwd": cwd, "inputs": inputs,
        "root": before["root"], "repo": repo, "head": before["head"], "digest": before["digest"],
        "clean": before["clean"],
        "started": datetime.datetime.fromtimestamp(started, datetime.timezone.utc).isoformat(),
        "seconds": round(time.time() - started, 1), "exit": exit_code, "error": error,
        "verdict": verdict, "log": str(log), "log_sha256": file_digest(log),
        "artifacts": artifacts, "unverified": a.unverified, "found_inputs": found, "gate": gate, "pre": pre,
        "with": before_with, "fails_at": base_run, "again": a.again,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    tail = log.read_bytes().decode(errors="replace").splitlines()[-15:]
    print("\n".join(tail))
    for p in found:
        print(f"--- reads {p} (outside the repository: bound to the receipt as an input)")
    for w in before_with:
        print(f"--- with {w['root']} @ {w['head'][:12]}{'' if w['clean'] else ' + uncommitted changes'}")
    if base_run:
        print(f"--- on {fails_at[:12]} without the change: {fails_at_text(base_run)}")
    detail = error or f"exit {exit_code}"
    print(f"--- {name} ({a.kind}{', gate ' + a.gate if gate else ''}): {detail}, {receipt['seconds']}s, head "
          f"{before['head'][:12]}{'' if before['clean'] else ' + uncommitted changes'}")
    print(f"{verdict} {receipt_path}")
    return 0 if verdict == "PASS" else 1


def receipt_problems(r, want=None, with_heads=()):
    """Why a receipt proves nothing now. want: the full sha it must have run on, clean; without it, the
    worktree must still be as it was. with_heads: commits another repository it ran with must be at."""
    problems = []
    if r.get("verdict") != "PASS":
        problems.append(f"the verdict is {r.get('verdict')}")
    if want:
        # the commit being accepted, wherever the receipt's worktree is now: only a clean run proves a commit
        if not r["clean"]:
            problems.append("the check ran with uncommitted changes, so it proves no commit: commit, then verify")
        elif r["head"] != want:
            problems.append(f"the check ran on {r['head'][:12]}, not on {want[:12]}")
        elif fingerprint(r["head"], b"", [], r.get("inputs", [])) != r["digest"]:
            problems.append("an input changed since the check ran")
        problems += [f"it ran with uncommitted changes in {w['root']}" for w in r.get("with", []) if not w["clean"]]
    else:
        now = snapshot(r["root"], r.get("inputs", []))
        if now["head"] != r["head"]:
            problems.append(f"HEAD moved from {r['head'][:12]} to {now['head'][:12]}")
        elif now["digest"] != r["digest"]:
            problems.append("the working tree or an input changed since the check ran")
        for w in r.get("with", []):
            if snapshot(w["root"], [])["digest"] != w["digest"]:
                problems.append(f"{w['root']} changed since the check ran")
    for commit in with_heads:
        hit = [w for w in r.get("with", [])
               if git_code(w["root"], "rev-parse", "--verify", "--quiet", commit + "^{commit}") == 0
               and git(w["root"], "rev-parse", commit + "^{commit}").strip() == w["head"]]
        if not hit:
            problems.append(f"it did not run with {commit} in any --with repository")
    if file_digest(r["log"]) != r.get("log_sha256"):
        problems.append("the log is missing or changed")
    if r.get("pre") and file_digest(r["pre"]["log"]) != r["pre"].get("log_sha256"):
        problems.append("the precondition's log is missing or changed")
    if r.get("fails_at") and file_digest(r["fails_at"]["log"]) != r["fails_at"].get("log_sha256"):
        problems.append("the log of the run without the change is missing or changed")
    for art in r.get("artifacts", []):
        if file_digest(art["path"]) != art["sha256"]:
            problems.append(f"the artifact {art['path']} is missing or changed")
    return problems


def fails_at_text(run):
    what = {"behaviour": "FAILs on the behaviour", "passes": "PASSes (proves nothing about the change)",
            "blocked": f"could not run ({run['error']})",
            "setup": f"FAILs on setup, not on an assertion: {run['line']}"}[run["outcome"]]
    return f"{what}; tests copied in: {', '.join(run['copied']) or 'none'}"


def cmd_recheck(a):
    r = load_receipt(a.receipt)
    want = git(os.getcwd(), "rev-parse", "--verify", a.head + "^{commit}").strip() if a.head else None
    problems = receipt_problems(r, want, a.with_head)
    if problems:
        print(f"REFUSED {a.receipt}: " + "; ".join(problems))
        return 1
    state = "committed" if r["clean"] else "with uncommitted changes, bound by digest"
    gate = f", gate {r['gate']['name']} as committed at {r['gate']['base'][:12]}" if r.get("gate") else ""
    print(f"OK {r['name']} PASS ({r.get('kind', 'test')}{gate}) on {r['head'][:12]} ({state}), run {r['started']}:"
          f" {' '.join(r['command'])}")
    for w in r.get("with", []):
        print(f"  with {w['root']} @ {w['head'][:12]}")
    if r.get("fails_at"):
        print(f"  on {r['fails_at']['base'][:12]} without the change: {fails_at_text(r['fails_at'])}")
    for art in r.get("artifacts", []):
        print(f"  artifact {art['path']}")
    for gap in r.get("unverified", []):
        print(f"  unverified: {gap}")
    return 0


def cmd_repro(a):
    """A bug's reproduction: the same check FAILs on a commit and PASSes on a later one, the check itself
    unchanged between them, and the FAIL is the behaviour's, not the setup's."""
    bad, good = load_receipt(a.fail), load_receipt(a.passed)
    problems = []
    if bad.get("verdict") != "FAIL":
        problems.append(f"the first receipt is {bad.get('verdict')}, not FAIL")
    if good.get("verdict") != "PASS":
        problems.append(f"the second receipt is {good.get('verdict')}, not PASS")
    for which, r in (("FAIL", bad), ("PASS", good)):
        if not r.get("clean"):
            problems.append(f"the {which} ran with uncommitted changes")
        if file_digest(r["log"]) != r.get("log_sha256"):
            problems.append(f"the {which} log is missing or changed")
    if bad.get("command") != good.get("command"):
        problems.append("the two receipts ran different commands")
    # a lane's worktree goes once it merges; its repository's main checkout stays and holds the same commits
    root = next((p for p in (good["root"], good.get("repo")) if p and os.path.isdir(p)), None)
    if root is None:
        problems.append(f"neither {good['root']} nor its repository exists any more")
    elif bad["head"] == good["head"]:
        problems.append("both ran on the same commit")
    elif git_code(root, "merge-base", "--is-ancestor", bad["head"], good["head"]) != 0:
        problems.append(f"{bad['head'][:12]} is not an ancestor of {good['head'][:12]}")
    else:
        touched = [line.split("\t", 1)[1] for line in
                   git(root, "diff", "--name-status", "--no-renames", f"{bad['head']}..{good['head']}").splitlines()
                   if line[:1] in "MD" and TEST_PATH.search(line.split("\t", 1)[1])]
        if touched:
            problems.append("the check's own files changed between the two runs: " + ", ".join(touched))
    for line in Path(bad["log"]).read_text(errors="replace").splitlines() if Path(bad["log"]).exists() else []:
        if SETUP_FAILURE.search(line):
            problems.append(f"the FAIL looks like setup, not the behaviour: {line.strip()[:160]}")
            break
    if problems:
        print("REFUSED repro: " + "; ".join(problems))
        return 1
    print(f"OK repro: {bad['name']} FAILs on {bad['head'][:12]} and PASSes on {good['head'][:12]},"
          f" same command, the check unchanged between them")
    return 0


def load_concepts(root, path):
    config = Path(path) if path else Path(root) / ".litter.json"
    if not config.exists():
        return [], None
    try:
        concepts = json.loads(config.read_text()).get("concepts", [])
    except ValueError as e:
        sys.exit(f"litter delta: {config}: {e}")
    return concepts, config


def changed_lines(root, span, *specs):
    """(path, sign, text) of each line added or removed in span; a file's header (`--- a/x`) is not a line."""
    hunk, path = False, ""
    for line in git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", span, "--",
                    *specs).splitlines():
        if line.startswith("diff --git "):
            hunk, path = False, line.split(" b/", 1)[-1]
        elif line.startswith("@@"):
            hunk = True
        elif hunk and line[:1] in "+-":
            yield path, line[0], line[1:]


def suppressions_added(root, span):
    """[(path, line)] for each line span adds that turns a lint rule or the type checker off (docs aside)."""
    return [(path, text.strip()[:100]) for path, sign, text in changed_lines(root, span)
            if sign == "+" and not DOC_PATH.search(path) and SUPPRESS.search(text)]


def protected_touched(root, span, base):
    """[(brake, path)] for each changed path the .litter.json committed at base protects."""
    touched = []
    for code, globs in sorted(config_at(root, base).get("protected", {}).items()):
        specs = [f":(glob){g}" for g in globs]
        for path in git(root, "diff", "--name-only", "--no-renames", span, "--", *specs).splitlines():
            touched.append((code, path))
    return touched


def cmd_delta(a):
    root = git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
    span = a.range if ".." in a.range else f"{a.range}..HEAD"
    commits = len(git(root, "rev-list", span).split())

    files, deleted_tests = {"A": 0, "D": 0}, []
    for line in git(root, "diff", "--name-status", "--no-renames", span).splitlines():
        if line[:1] in files:
            files[line[:1]] += 1
        if line[:1] == "D" and TEST_PATH.search(line.split("\t", 1)[1]):
            deleted_tests.append(line.split("\t", 1)[1])
    lines = {"docs": [0, 0], "tests": [0, 0], "code": [0, 0]}
    for line in git(root, "diff", "--numstat", "--no-renames", span).splitlines():
        added, removed, path = line.split("\t", 2)
        if added == "-":
            continue  # binary
        bucket = "docs" if DOC_PATH.search(path) else "tests" if TEST_PATH.search(path) else "code"
        lines[bucket][0] += int(added)
        lines[bucket][1] += int(removed)

    print(f"litter delta {span} ({commits} commits)")
    print(f"  {'files':<22} +{files['A']:<6} -{files['D']:<6} net {files['A'] - files['D']:+d}")
    for bucket, (added, removed) in lines.items():
        print(f"  {bucket + ' lines':<22} +{added:<6} -{removed:<6} net {added - removed:+d}")
    temporary, asserts, suppress, skips = {"+": 0, "-": 0}, {"+": 0, "-": 0}, {"+": 0, "-": 0}, []
    for path, sign, text in changed_lines(root, span):
        temporary[sign] += "TEMPORARY:" in text
        suppress[sign] += bool(not DOC_PATH.search(path) and SUPPRESS.search(text))
        if TEST_PATH.search(path):
            asserts[sign] += bool(ASSERTION.search(text))
            if sign == "+" and SKIP.search(text):
                skips.append(f"{path}: {text.strip()[:100]}")
    for label, counts in (("TEMPORARY: markers", temporary), ("test assertions", asserts),
                          ("check suppressions", suppress)):
        added, removed = counts["+"], counts["-"]
        print(f"  {label:<22} +{added:<6} -{removed:<6} net {added - removed:+d}")
    # a suppression is a check turned off where it fired: the reason belongs to the handback (law 10)
    for path, line in suppressions_added(root, span)[:10]:
        print(f"    + {path}: {line}")
    # what weakens a check without failing it: a skip or an only added, a test file deleted (law 10)
    print(f"  {'skips/only added':<22} {len(skips)}")
    for s in skips[:10]:
        print(f"    {s}")
    print(f"  {'test files deleted':<22} {len(deleted_tests)}")
    for p in deleted_tests[:10]:
        print(f"    {p}")
    if a.protected:
        base = span.split("..", 1)[0]
        if not config_at(root, base).get("protected"):
            print(f"  protected: none declared in {base}:.litter.json")
        else:
            touched = protected_touched(root, span, base)
            print(f"  protected paths touched, as declared at {base}: {len(touched)}")
            for code, path in touched:
                print(f"    {code} ({BRAKES.get(code, '?')}): {path}")

    concepts, config = load_concepts(root, a.config)
    if config is None:
        print("  concepts: none counted (no .litter.json at the repository root; see the litter README)")
        return 0
    print(f"  concepts ({config}):")
    for c in concepts:
        specs = [f":(glob){p}" for p in c.get("paths", ["**"])]
        added = removed = 0
        if c.get("file"):
            for line in git(root, "diff", "--name-status", "--no-renames", span, "--", *specs).splitlines():
                added += line[:1] == "A"
                removed += line[:1] == "D"
        else:
            pattern = re.compile(c["line"])
            for _, sign, text in changed_lines(root, span, *specs):
                if pattern.search(text):
                    added += sign == "+"
                    removed += sign == "-"
        print(f"    {c['name']:<20} +{added:<6} -{removed:<6} net {added - removed:+d}")
    return 0


def read_form(path):
    """A card or handback: (front matter dict, {section: [lines]})."""
    try:
        text = Path(path).read_text()
    except OSError as e:
        sys.exit(f"litter: cannot read {path}: {e}")
    front, body = {}, text
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            key, _, value = line.partition(":")
            if key.strip() and not key.startswith("#"):
                front[key.strip()] = value.split(" #", 1)[0].strip()
    sections, current = {}, None
    for line in body.splitlines():
        h = re.match(r"##\s+(.+?)\s*$", line)
        if h:
            current = h.group(1).split("(", 1)[0].strip().lower()
            sections[current] = []
        elif current is not None and line.strip() and not line.lstrip().startswith("<!--"):
            sections[current].append(line.rstrip())
    return front, sections


def card_criteria(path):
    """{D#: {proof, gate, commands}} from a card's `## Done check`: proof is `read` when the line says
    `proof: read`; gate or commands are what its receipt must have run, when the line names them."""
    _, sections = read_form(path)
    found = {}
    for line in sections.get("done check", []):
        m = re.match(r"-\s*(D\d+)\b(.*)", line.strip())
        if not m:
            continue
        # the check follows the last dash; what someone can observe, before it, may quote code too
        check = re.split(r"\s[—–]\s", m.group(2))[-1]
        gate = re.search(r"\bgate\s+([\w.-]+)", check)
        commands = []
        for span in re.findall(r"`([^`]+)`", check):
            try:
                argv = shlex.split(span)
            except ValueError:
                continue
            if argv[:2] == ["litter", "verify"]:  # the card may name the whole verify line
                argv = argv[argv.index("--") + 1:] if "--" in argv else []
            if argv:
                commands.append(argv)
        found[m.group(1)] = {"proof": "read" if re.search(r"proof:\s*read\b", line) else "receipt",
                             "gate": gate.group(1) if gate else None, "commands": commands}
    return found


def cmd_check_handback(a):
    """A Lead's handback against git and its receipts, before the Supervisor reads it."""
    front, sections = read_form(a.file)
    problems, warnings = [], []
    for key in ("lane", "round", "status", "base", "head", "cwd"):
        if not front.get(key):
            problems.append(f"the front matter has no {key}")
    if problems:
        print(f"FAIL {a.file}:\n  - " + "\n  - ".join(problems))
        return 1
    cwd, status = front["cwd"], front["status"]
    if status not in STATUSES:
        problems.append(f"status {status} is not one of {', '.join(STATUSES)}")
    if not os.path.isdir(cwd) or git_code(cwd, "rev-parse", "--git-dir") != 0:
        print(f"FAIL {a.file}:\n  - cwd {cwd} is not a git worktree")
        return 1
    head = git(cwd, "rev-parse", "--verify", front["head"] + "^{commit}").strip()
    base = git(cwd, "rev-parse", "--verify", front["base"] + "^{commit}").strip()
    if git(cwd, "rev-parse", "HEAD").strip() != head:
        problems.append(f"the worktree is not at head {head[:12]}")
    if git(cwd, "status", "--porcelain"):
        problems.append("the worktree has uncommitted or untracked files: commit them")
    if git_code(cwd, "merge-base", "--is-ancestor", base, head) != 0:
        problems.append(f"base {base[:12]} is not an ancestor of head {head[:12]}")

    criteria = {}
    for line in sections.get("done", []):
        m = re.match(r"-\s*(D\d+):\s*(met|not_met|not_checked)\b\s*(?:[—–-]+\s*(.*))?$", line.strip())
        if not m:
            problems.append(f"a Done line is not `- D<n>: met|not_met|not_checked — …`: {line.strip()[:80]}")
            continue
        d, state, evidence = m.group(1), m.group(2), (m.group(3) or "").strip()
        if d in criteria:
            problems.append(f"{d} is listed twice")
        criteria[d] = (state, evidence)
    if not criteria:
        problems.append("the Done section lists no criterion")
    expected = card_criteria(a.card) if a.card else None
    if expected is not None and set(expected) != set(criteria):
        problems.append(f"the card asks {', '.join(sorted(expected)) or 'nothing'}, the handback answers "
                        f"{', '.join(sorted(criteria)) or 'nothing'}")
    for d, (state, evidence) in sorted(criteria.items()):
        if state != "met":
            if not evidence:
                problems.append(f"{d} is {state} with no reason")
            continue
        kind, _, where = evidence.partition(":")
        kind, where = kind.strip(), where.strip().strip("`")
        if kind == "receipt":
            r = load_receipt(where) if os.path.isfile(where) else None
            why = receipt_problems(r, head) if r else ["no such receipt"]
            # a PASS of a lighter check is not the card's proof: fewer cases, a narrower filter, another script
            asks = (expected or {}).get(d)
            if r and asks:
                ran = shlex.join(r.get("command") or [])
                if asks["gate"] and (r.get("gate") or {}).get("name") != asks["gate"]:
                    why.append(f"it ran `{ran}`, the card asks gate {asks['gate']}")
                elif not asks["gate"] and asks["commands"] and r.get("command") not in asks["commands"]:
                    why.append(f"it ran `{ran}`, the card asks `{shlex.join(asks['commands'][-1])}`")
            if why:
                problems.append(f"{d}: receipt {where}: " + "; ".join(why))
        elif kind == "read":
            if expected is None:
                warnings.append(f"{d} is met by reading ({where}); give --card to check the card allows that")
            elif (expected.get(d) or {}).get("proof") != "read":
                problems.append(f"{d} is met by reading, but the card asks a receipt")
        else:
            problems.append(f"{d} is met with no `receipt: <path>` or `read: <path:line>`")
    if status == "completed" and any(s != "met" for s, _ in criteria.values()):
        problems.append("status is completed while a criterion is not met")

    changed = set(git(cwd, "diff", "--name-only", "--no-renames", f"{base}..{head}").splitlines())
    listed = [m.group(1) for m in (re.match(r"-\s*`?([^`\s]+)`?", l.strip()) for l in sections.get("changed", []))
              if m and m.group(1).lower() != "none"]
    unlisted = sorted(p for p in changed if not any(fnmatch.fnmatch(p, g) for g in listed))
    ghost = [g for g in listed if not any(fnmatch.fnmatch(p, g) for p in changed)]
    if unlisted:
        problems.append("Changed leaves out " + ", ".join(unlisted[:10]) + (" …" if len(unlisted) > 10 else ""))
    if ghost:
        problems.append("Changed names what the diff does not change: " + ", ".join(ghost[:10]))
    for need in ("verified", "untested", "failed", "unknown"):
        if need not in sections:
            problems.append(f"no `## {need.capitalize()}` list (write `none` when it is empty)")
    named = "\n".join(sections.get("suppressions", []))
    unexplained = sorted({p for p, _ in suppressions_added(cwd, f"{base}..{head}") if p not in named})
    if unexplained:
        problems.append("the diff adds a lint or type suppression that `## Suppressions` does not explain (path:line"
                        " — why its cause cannot be fixed now): " + ", ".join(unexplained[:10]))
    added_checks = "\n".join(sections.get("checks added", []))
    for code, path in protected_touched(cwd, f"{base}..{head}", base):
        if code == "P7" and path in added_checks:
            warnings.append(f"touches P7: {path}: named under Checks added; the Supervisor confirms it only adds"
                            " a check that passes at head")
        else:
            warnings.append(f"touches {code} ({BRAKES.get(code, '?')}): {path}: needs the Owner's grant")

    for w in warnings:
        print(f"WARN {w}")
    if problems:
        print(f"FAIL {a.file}:\n  - " + "\n  - ".join(problems))
        return 1
    print(f"READY_FOR_REVIEW {a.file} ({status}, {len(criteria)} criteria, head {head[:12]})")
    return 0


def repo_name(cwd):
    return Path(git(cwd, "rev-parse", "--show-toplevel").strip()).name


def main_root(cwd):
    """The main checkout of the repository cwd is in, which outlives a lane's worktree."""
    common = Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    return str(common.parent if common.name == ".git" else common)


def cmd_accept(a):
    front = read_form(a.handback)[0] if a.handback else {}
    lane, rnd = a.lane or front.get("lane"), a.round or front.get("round")
    if not lane or not rnd:
        sys.exit("litter accept: give --handback <file>, or --lane and --round")
    cwd = front.get("cwd") or os.getcwd()
    root = main_root(cwd) if os.path.isdir(cwd) and git_code(cwd, "rev-parse", "--git-dir") == 0 else None
    sha = lambda rev: git(cwd, "rev-parse", "--verify", rev + "^{commit}").strip() if rev and root else rev
    repo = a.repo or (Path(root).name if root else repo_name(os.getcwd()))
    row = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "repo": repo,
           "lane": lane, "round": int(rnd), "decision": a.decision, "caught_by": a.caught_by,
           "preventable_by": a.preventable_by, "receipt": a.receipt, "root": root,
           "base": sha(front.get("base")), "head": sha(a.head or front.get("head")), "labels": a.label, "note": a.note}
    path = HOME / "accepts" / f"{repo}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:  # one line per write: two teams of one repository only ever append
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"recorded {a.decision} {lane} r{rnd} caught_by={a.caught_by} in {path}")
    return 0


def secret_hits(lines, allow):
    hits = []
    for path, text in lines:
        if any(re.search(x, text) for x in allow):
            continue
        for what, pattern in SECRETS:
            if pattern.search(text):
                hits.append(f"{path}: {what}: {text.strip()[:60]}…")
                break
    return hits


def cmd_push(a):
    """The Owner's push chain in one command: nothing behind the remote, no secret in what goes, each
    receipt still true for the commit, then the push, then the remote names that commit."""
    if not a.granted.strip():
        sys.exit("litter push: --granted needs the Owner's words that allow this push (P5)")
    root = git(os.path.abspath(a.cwd), "rev-parse", "--show-toplevel").strip()
    head = git(root, "rev-parse", "HEAD").strip()
    branch = a.branch or git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    problems = []
    if branch == "HEAD":
        sys.exit("litter push: detached HEAD; give --branch")
    if git(root, "status", "--porcelain"):
        problems.append("the worktree has uncommitted or untracked files")
    # ls-remote fails when the remote cannot be reached; an empty answer is a branch it does not have yet
    if git(root, "ls-remote", a.remote, f"refs/heads/{branch}").strip():
        git(root, "fetch", "--quiet", a.remote, branch)
        if git_code(root, "merge-base", "--is-ancestor", "FETCH_HEAD", head) != 0:
            problems.append(f"{a.remote}/{branch} has commits HEAD lacks: merge it, run the gate again, then push")
    outgoing = git(root, "rev-list", head, "--not", f"--remotes={a.remote}").split()
    lines, path = [], ""
    # the commits the remote lacks, not their history: what the remote already has goes nowhere
    for line in git(root, "log", "-p", "--format=", "--no-color", "--no-ext-diff", head, "--not",
                    f"--remotes={a.remote}").splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            lines.append((path, line[1:]))
    hits = secret_hits(lines, a.allow)
    if hits:
        problems.append("what goes holds a secret: " + "; ".join(hits[:5]))
    for receipt in a.receipt:
        why = receipt_problems(load_receipt(receipt), head)
        if why:
            problems.append(f"receipt {receipt}: " + "; ".join(why))
    if problems:
        print("REFUSED push: " + "; ".join(problems))
        return 1
    pushed = subprocess.run(["git", "-C", root, "push", a.remote, f"HEAD:refs/heads/{branch}"],
                            capture_output=True, text=True)
    if pushed.returncode != 0:
        print(f"REFUSED push: git push failed: {pushed.stderr.strip()}")
        return 1
    remote = git(root, "ls-remote", a.remote, f"refs/heads/{branch}").split()
    if not remote or remote[0] != head:
        print(f"REFUSED push: {a.remote} names {remote[0][:12] if remote else 'nothing'} for {branch}, not {head[:12]}")
        return 1
    log = HOME / "pushes.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as f:
        f.write(json.dumps({"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                            "root": root, "remote": a.remote, "branch": branch, "head": head,
                            "commits": len(outgoing), "granted": a.granted, "receipts": a.receipt},
                           ensure_ascii=False) + "\n")
    print(f"OK pushed {head[:12]} to {a.remote} {branch} ({len(outgoing)} commits); ls-remote agrees")
    return 0


def cmd_wt_check(a):
    """Whether a worktree can go: `git worktree remove` deletes ignored files and still exits 0."""
    d = os.path.abspath(a.dir)
    problems = []
    status = git(d, "status", "--porcelain")
    if status:
        problems.append(f"{len(status.splitlines())} uncommitted or untracked paths: "
                        + ", ".join(l[3:] for l in status.splitlines()[:8]))
    rebuildable = REBUILDABLE + config_at(d, "HEAD").get("rebuildable_ignored", [])

    def rebuilt(entry):
        for p in rebuildable:
            if p.endswith("/") and ("/" + entry).find("/" + p) != -1:
                return True
            if fnmatch.fnmatch(entry.rstrip("/"), p) or fnmatch.fnmatch(Path(entry.rstrip("/")).name, p):
                return True
        return False
    ignored = git(d, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory").split("\0")
    kept = [e for e in ignored if e and not rebuilt(e)]
    if kept:
        problems.append("ignored files that removal would lose: " + ", ".join(kept[:10]))
    if git_code(d, "rev-parse", "--verify", "--quiet", a.target + "^{commit}") != 0:
        problems.append(f"no branch or commit {a.target}")
    elif git_code(d, "merge-base", "--is-ancestor", "HEAD", a.target) != 0:
        problems.append(f"HEAD has commits that {a.target} lacks")
    if problems:
        print(f"REFUSED wt-check {d}: " + "; ".join(problems))
        return 1
    print(f"OK wt-check {d}: clean, its commits are on {a.target}, nothing ignored but what rebuilds")
    return 0


def accept_stats(repo):
    folder = HOME / "accepts"
    files = sorted(folder.glob("*.jsonl")) if repo in (None, "all") else [folder / f"{repo}.jsonl"]
    rows = []
    for f in files:
        if f.exists():
            rows += [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
    if not rows:
        print(f"no acceptance recorded in {folder} (litter accept writes them)")
        return 0
    decisions = collections.Counter(r["decision"] for r in rows)
    lanes = collections.defaultdict(list)
    for r in rows:
        lanes[(r["repo"], r["lane"])].append(r)
    accepted = [rs for rs in lanes.values() if any(r["decision"] == "ACCEPT" for r in rs)]
    first = [rs for rs in accepted if all(r["decision"] == "ACCEPT" for r in rs)]
    print(f"acceptances: {len(rows)} handbacks over {len(lanes)} lanes ({', '.join(f.stem for f in files if f.exists())})")
    print("  " + " · ".join(f"{k} {v}" for k, v in decisions.most_common()))
    print(f"  rework per handback {decisions['REWORK'] / len(rows):.2f} · accepted on the first handback "
          f"{len(first)}/{len(accepted)}")
    caught = collections.Counter(r["caught_by"] for r in rows if r["caught_by"] != "none")
    if caught:
        print("  caught by: " + " · ".join(f"{k} {v}" for k, v in caught.most_common()))
    preventable = collections.Counter(r["preventable_by"] for r in rows if r.get("preventable_by"))
    if preventable:
        print("  a check could have caught it: " + " · ".join(f"{k} {v}" for k, v in preventable.most_common()))
    labels = collections.Counter(l for r in rows for l in r.get("labels") or [])
    if labels:
        print("  labels: " + " · ".join(f"{k} {v}" for k, v in labels.most_common()))
    after_acceptance([r for r in rows if r["decision"] == "ACCEPT"])
    return 0


def after_acceptance(rows):
    """What happened to accepted work later, in its repository's HEAD: reverted, or touched by a commit whose
    subject starts with `fix` (an upper bound: such a fix may mend something else in the same file)."""
    known = [r for r in rows if r.get("root") and r.get("base") and r.get("head")]
    if not known:
        print("  after acceptance: nothing to follow yet (litter accept --handback records base and head)")
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    landed, reverted, fixed, still_open, missing = 0, [], [], 0, 0
    for r in known:
        root = r["root"]
        if not os.path.isdir(root) or git_code(root, "merge-base", "--is-ancestor", r["head"], "HEAD") != 0:
            missing += 1
            continue
        landed += 1
        until = datetime.datetime.fromisoformat(r["at"]) + datetime.timedelta(days=AFTER_DAYS)
        still_open += until > now
        span, window = f"{r['base']}..{r['head']}", [f"--until={until.isoformat()}", f"{r['head']}..HEAD"]
        mine = set(git(root, "rev-list", span).split())
        later = git(root, "log", "--format=%b", *window)
        if mine & set(re.findall(r"This reverts commit ([0-9a-f]{40})", later)):
            reverted.append(r["lane"])
        files = git(root, "diff", "--name-only", "--no-renames", span).splitlines()[:1000]
        if files and any(re.match(r"fix\b", s, re.I) for s in
                         git(root, "log", "--format=%s", *window, "--", *files).splitlines()):
            fixed.append(r["lane"])
    print(f"  after acceptance ({AFTER_DAYS} days, {landed} accepted heads in their repository's HEAD"
          f"{f', {still_open} still inside the window' if still_open else ''}"
          f"{f', {missing} not there' if missing else ''}): reverted {len(reverted)}"
          f"{' (' + ', '.join(reverted) + ')' if reverted else ''} · touched by a later `fix` commit {len(fixed)}"
          f"{' (' + ', '.join(fixed) + ')' if fixed else ''}")


def cmd_stats(a):
    if a.accepts:
        return accept_stats(a.team)
    if not a.team:
        sys.exit("litter stats: give a team, or --accepts [REPO]")
    db = Path(os.environ.get("PIGGERY_DB", Path.home() / ".piggery" / "piggery.db"))
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        teams = con.execute(
            "select id, name, template_name, created_at, closed_at from teams where id = ? or name = ?"
            " order by created_at desc", (a.team, a.team)).fetchall()
    except sqlite3.Error as e:
        sys.exit(f"litter stats: cannot read {db} (piggery's own schema, it may have changed): {e}")
    if not teams:
        sys.exit(f"litter stats: no team named {a.team}")
    tid, name, template, created, closed = teams[0]
    if len(teams) > 1:
        print(f"(the latest of {len(teams)} teams named {name}; pass an id for another: "
              + ", ".join(t[0] for t in teams[1:4]) + ")")
    when = lambda ms: datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M") if ms else "open"
    print(f"team {name} [{template}] {tid}: {when(created)} -> {when(closed)}")

    print("members (handbacks they sent, reworks they got):")
    for role, harness, model, n, back, rework in con.execute(
            "select role, harness, model, count(*), sum(back), sum(rework) from ("
            " select coalesce(role, '-') role, coalesce(harness, '?') harness, coalesce(model, '?') model,"
            " (select count(*) from messages m where m.from_id = p.id and m.cc_of is null"
            "  and m.kind in ('handback', 'candidate')) back,"
            " (select count(*) from messages m where m.to_id = p.id and m.cc_of is null"
            "  and m.kind in ('rework', 'reject')) rework"
            " from participants p where team_id = ?) group by 1, 2, 3 order by 4 desc", (tid,)):
        print(f"  {n:>4}  {role:<12} {harness:<6} {model:<36} handback {back:<4} rework {rework}")

    kinds = dict(con.execute(
        "select coalesce(kind, '(none)'), count(*) from messages where team_id = ? and cc_of is null"
        " and from_id != 'engine' group by 1", (tid,)).fetchall())  # engine: piggery's notices and timers
    total = sum(kinds.values())
    print(f"mail: {total}")
    for kind, n in sorted(kinds.items(), key=lambda kv: -kv[1]):
        print(f"  {n:>4}  {kind}")

    handbacks = kinds.get("handback", 0) + kinds.get("candidate", 0)
    ratio = lambda n: f"{n / handbacks:.2f}" if handbacks else "-"
    print("per handback (lower is better): "
          f"rework {ratio(kinds.get('rework', 0) + kinds.get('reject', 0))} · review {ratio(kinds.get('review', 0))}")
    print(f"mail with no kind: {kinds.get('(none)', 0)}/{total} · acknowledgements: "
          f"{sum(kinds.get(k, 0) for k in ('ack', 'acked', 'received'))}")
    return 0


def same_tree(a, b):
    """Whether two files or directories hold the same bytes (an installed copy against the kit's)."""
    a, b = Path(a), Path(b)
    if a.is_file() and b.is_file():
        return file_digest(a) == file_digest(b)
    if not (a.is_dir() and b.is_dir()):
        return False
    rel = lambda d: sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file())
    return rel(a) == rel(b) and all(file_digest(a / p) == file_digest(b / p) for p in rel(a))


def cmd_doctor(a):
    """Read-only: what this machine needs for litter, each problem with its fix."""
    found = []
    say = lambda level, text: found.append((level, text))
    pig = Path.home() / ".piggery"
    if not shutil.which("piggery"):
        say("FAIL", "piggery is not on PATH: curl -fsSL https://raw.githubusercontent.com/sting8k/piggery/main/install.sh | sh")
    else:
        version = subprocess.run(["piggery", "--version"], capture_output=True, text=True).stdout.split()[-1:]
        version = version[0] if version else "?"
        say("ok" if version in TESTED_PIGGERY else "warn",
            f"piggery {version}" + ("" if version in TESTED_PIGGERY else
                                    f" (litter was tested with {', '.join(TESTED_PIGGERY)}: run tools/selftest.sh and one small outcome)"))
    for rel, dest in (("templates/litter", pig / "templates/litter"),
                      ("templates/litter-director", pig / "templates/litter-director"),
                      ("rules/litter-law.md", pig / "rules/litter-law.md"),
                      ("forms", HOME / "forms")):
        say("ok" if same_tree(KIT / rel, dest) else "FAIL",
            f"{dest} {'matches the kit' if same_tree(KIT / rel, dest) else 'differs from the kit or is missing: ./install.sh'}")
    config = (pig / "config.yaml").read_text() if (pig / "config.yaml").exists() else ""
    say("ok" if "rules/litter-law.md" in config else "FAIL",
        "config.yaml prompts: has litter-law" if "rules/litter-law.md" in config else
        "config.yaml prompts: lacks rules/litter-law.md: ./install.sh")
    for role in ("litter/lead", "litter/peer", "litter/reviewer", "litter/scout", "litter-director/scout"):
        has = re.search(r"[\"']?" + re.escape(role) + r"[\"']?\s*:", config)
        say("ok" if has else "warn", f"config.yaml roles: {role} " + ("set" if has else "unset (the founding session's model is used): ./install.sh"))
    settings = Path.home() / ".pi/agent/settings.json"
    if settings.exists() and "pi-utils" in settings.read_text():
        try:
            bl = json.loads((pig / "harness/pi.json").read_text()).get("blacklist", [])
        except (OSError, ValueError):
            bl = []
        say("ok" if "pi-utils" in bl else "FAIL",
            "pi workers leave pi-utils out" if "pi-utils" in bl else
            "pi-utils would move a worker's check over 30s to the background and end its turn: add \"pi-utils\" "
            "to blacklist in ~/.piggery/harness/pi.json (./install.sh does)")
    linked = shutil.which("litter")
    say("ok" if linked and Path(linked).resolve() == Path(__file__).resolve() else "FAIL",
        f"litter on PATH -> {Path(linked).resolve() if linked else 'nothing'}" +
        ("" if linked and Path(linked).resolve() == Path(__file__).resolve() else ": ./install.sh"))
    skills = Path.home() / ".agents/skills"
    for s in sorted(p.name for p in (KIT / "skills").iterdir() if p.is_dir()) if (KIT / "skills").is_dir() else []:
        ok = (skills / s).resolve() == (KIT / "skills" / s).resolve()
        say("ok" if ok else "warn", f"skill {s} " + ("linked" if ok else f"not linked in {skills}: ./install.sh"))
    director = HOME / "director"
    if director.exists():
        d = json.loads(director.read_text())
        ok = (Path(d["dir"]) / "AGENTS.md").exists()
        say("ok" if ok else "FAIL", f"Director at {d['dir']}" + ("" if ok else ": missing; litter director init"))
    else:
        say("note", "no Director on this machine (litter director init, when work spans repositories)")
    cwd = os.path.abspath(a.cwd)
    if git_code(cwd, "rev-parse", "--git-dir") == 0:
        conf = config_at(cwd, "HEAD")
        for key, why in (("gate", "verify --gate and the Supervisor's run need gate.quick and gate.full"),
                         ("protected", "delta --protected and check-handback name the brakes a change touches")):
            say("ok" if conf.get(key) else "warn",
                f"{repo_name(cwd)}: .litter.json {key} " + ("committed" if conf.get(key) else f"missing: {why}"))
    for level, text in found:
        print(f"{level:<4} {text}")
    return 1 if any(level == "FAIL" for level, _ in found) else 0


def cmd_director(a):
    """One Director per machine: init makes its directory; check refuses a second one."""
    path = HOME / "director"
    if a.action == "init":
        d = Path(os.path.expanduser(a.dir or "~/workspace/litter-hq")).resolve()
        if path.exists() and json.loads(path.read_text())["dir"] != str(d):
            sys.exit(f"litter director: this machine's Director is {json.loads(path.read_text())['dir']}; "
                     f"remove {path} first to move it")
        for src in sorted((KIT / "hq").rglob("*")):
            dest = d / src.relative_to(KIT / "hq")
            if src.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            elif not dest.exists():  # what the Director wrote is never overwritten
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                print(f"ok   {dest}")
        if not (d / ".git").exists():
            subprocess.run(["git", "-C", str(d), "init", "-q"], check=True)
            print(f"ok   git init {d} (local only, no remote)")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"dir": str(d), "team": d.name}) + "\n")
        print(f"ok   {path}: the Director's team is {d.name}\nnext: open a pi session in {d} and say "
              f"\"found a litter-director team\"")
        return 0
    if not path.exists():
        print("REFUSED director: no Director on this machine (litter director init)")
        return 1
    d = json.loads(path.read_text())
    problems = []
    if os.path.realpath(os.getcwd()) != os.path.realpath(d["dir"]):
        problems.append(f"this session is in {os.getcwd()}, not the Director's directory {d['dir']}")
    # --no-start: a daemon that is down has no team open, and a check must not start one
    ps = subprocess.run(["piggery", "ps", "--json", "--no-start"], capture_output=True, text=True) \
        if shutil.which("piggery") else subprocess.CompletedProcess([], 1, "", "")
    teams = json.loads(ps.stdout).get("teams", []) if ps.returncode == 0 and ps.stdout.strip() else []
    others = [t for t in teams if t.get("template") == "litter-director"
              and os.path.realpath(t.get("root", "")) != os.path.realpath(d["dir"])]
    if others:
        problems.append("another Director team is open: " + ", ".join(f"{t['name']} ({t['root']})" for t in others))
    if problems:
        print("REFUSED director: " + "; ".join(problems))
        return 1
    print(f"OK director: {d['dir']}, team {d['team']}, the only Director on this machine")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="litter", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="run a check and write a receipt bound to the code it ran on")
    v.add_argument("--name", help="the check's name in the receipt (default: from the command)")
    v.add_argument("--kind", choices=["test", "runtime", "analysis"], default="test",
                   help="what it proves: test (a suite), runtime (drives the journey on a running build), analysis")
    v.add_argument("--input", action="append", default=[], help="an ignored file the check reads (repeatable)")
    v.add_argument("--artifact", action="append", default=[],
                   help="a file the check leaves (screenshot, trace), kept with the receipt (repeatable)")
    v.add_argument("--unverified", action="append", default=[], help="scope the check did not reach (repeatable)")
    v.add_argument("--timeout", type=float, default=3600, help="seconds (default 3600)")
    v.add_argument("--cwd", default=".", help="where to run the check (default: here)")
    v.add_argument("--with", dest="with_repo", action="append", default=[],
                   help="another repository the check runs against: its HEAD and tree join the receipt (repeatable)")
    v.add_argument("--pre", help="a doctor command run first; when it fails the verdict is BLOCKED, not FAIL")
    v.add_argument("--gate", choices=["quick", "full"], help="run the repository's gate from .litter.json")
    v.add_argument("--base", help="with --gate: the commit whose .litter.json names the gate")
    v.add_argument("--fails-at", help="also run the check on this commit with the tree's added and changed test "
                   "files copied in; PASS needs it to fail there (law 10)")
    v.add_argument("--again", metavar="WHY", help="run even when an identical PASS still holds (a flake count, "
                   "a service outside the receipt that changed)")
    v.add_argument("command", nargs=argparse.REMAINDER, help="-- then the check, run without a shell")
    r = sub.add_parser("recheck", help="refuse a receipt that is not PASS or whose code has changed since")
    r.add_argument("receipt")
    r.add_argument("--head", help="the commit you accept: refuse unless the check ran on it with nothing uncommitted")
    r.add_argument("--with-head", action="append", default=[],
                   help="a commit a --with repository must have been at (repeatable)")
    rp = sub.add_parser("repro", help="a bug's FAIL receipt and its fix's PASS receipt: same check, unchanged")
    rp.add_argument("fail")
    rp.add_argument("passed")
    d = sub.add_parser("delta", help="files, lines, weakened tests and concepts between two commits")
    d.add_argument("range", help="BASE..HEAD, or BASE for BASE..HEAD")
    d.add_argument("--config", help="concept patterns (default: .litter.json at the repository root)")
    d.add_argument("--protected", action="store_true",
                   help="list changed paths that .litter.json, as committed at BASE, puts under a brake")
    h = sub.add_parser("check-handback", help="a handback file against git and its receipts")
    h.add_argument("file")
    h.add_argument("--card", help="the card it answers: its D# must be the handback's")
    ac = sub.add_parser("accept", help="append an acceptance decision to ~/.litter/accepts/<repo>.jsonl")
    ac.add_argument("--handback", help="the handback file: lane, round, base, head and the repository come from it")
    ac.add_argument("--lane")
    ac.add_argument("--round", type=int)
    ac.add_argument("--decision", required=True, choices=["ACCEPT", "REWORK", "BLOCKED"])
    ac.add_argument("--caught-by", required=True, choices=CAUGHT_BY,
                    help="who found what this decision is about (none on a clean accept)")
    ac.add_argument("--preventable-by", choices=PREVENTABLE_BY,
                    help="the deterministic check that could have caught what was found")
    ac.add_argument("--receipt")
    ac.add_argument("--head")
    ac.add_argument("--label", action="append", default=[], choices=LABELS)
    ac.add_argument("--note")
    ac.add_argument("--repo", help="default: the base name of this repository")
    pu = sub.add_parser("push", help="push only when nothing is behind, no secret goes and each receipt holds")
    pu.add_argument("--granted", required=True, help="the Owner's words that allow this push")
    pu.add_argument("--cwd", default=".")
    pu.add_argument("--remote", default="origin")
    pu.add_argument("--branch", help="default: the current branch")
    pu.add_argument("--receipt", action="append", default=[], help="must pass recheck --head HEAD (repeatable)")
    pu.add_argument("--allow", action="append", default=[], help="a regex for a line the Owner cleared (repeatable)")
    w = sub.add_parser("wt-check", help="whether a worktree can be removed without losing anything")
    w.add_argument("dir")
    w.add_argument("--target", required=True, help="the branch its commits must be on")
    s = sub.add_parser("stats", help="a piggery team's mail by kind, or the acceptance log (read-only)")
    s.add_argument("team", nargs="?", help="team name or id; with --accepts, a repository or all")
    s.add_argument("--accepts", action="store_true", help="read ~/.litter/accepts instead of piggery's database")
    doc = sub.add_parser("doctor", help="what this machine needs for litter (read-only)")
    doc.add_argument("--cwd", default=".")
    di = sub.add_parser("director", help="the machine's one Director: init its directory, or check it")
    di.add_argument("action", choices=["init", "check"])
    di.add_argument("dir", nargs="?", help="init: where (default ~/workspace/litter-hq)")
    a = p.parse_args(argv)
    return {"verify": cmd_verify, "recheck": cmd_recheck, "repro": cmd_repro, "delta": cmd_delta,
            "check-handback": cmd_check_handback, "accept": cmd_accept, "push": cmd_push,
            "wt-check": cmd_wt_check, "stats": cmd_stats, "doctor": cmd_doctor,
            "director": cmd_director}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
