#!/usr/bin/env python3
"""litter: receipts that bind a check's result to the exact code it ran on, the concept delta of a
change, and a piggery team's mail telemetry. Standard library only.

  litter verify [--name N] [--kind test|runtime|analysis] [--input FILE]... [--artifact FILE]...
                [--unverified TEXT]... [--timeout S] [--cwd DIR] -- CMD ARGS...
  litter recheck RECEIPT [--head COMMIT]
  litter delta BASE[..HEAD] [--config FILE]
  litter stats TEAM
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

HOME = Path(os.environ.get("LITTER_HOME", Path.home() / ".litter"))
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|e2e|[^/]*-e2e)/|\.(test|spec)\.[^/]+$|_test\.[^/]+$")
DOC_PATH = re.compile(r"\.(md|mdx|rst|adoc)$|(^|/)docs/")


def git(root, *args, binary=False):
    ran = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if ran.returncode != 0:
        sys.exit(f"litter: git {' '.join(args)}: {ran.stderr.decode(errors='replace').strip()}")
    return ran.stdout if binary else ran.stdout.decode(errors="replace")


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


def cmd_verify(a):
    command = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not command:
        sys.exit("litter verify: give the check after --, e.g. litter verify -- pnpm test")
    cwd = os.path.abspath(a.cwd)
    inputs = [os.path.abspath(i) for i in a.input]
    before = snapshot(cwd, inputs)
    name = a.name or re.sub(r"[^A-Za-z0-9._-]+", "-", " ".join(command[:3])).strip("-")[:40] or "check"
    folder = HOME / "receipts" / Path(before["root"]).name
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    receipt_path = folder / f"{stamp}-{name}.json"
    log = folder / f"{stamp}-{name}.log"

    started = time.time()
    exit_code, error = run_check(command, cwd, log, a.timeout)
    after = snapshot(cwd, inputs)
    # an artifact (screenshot, trace) is copied next to the receipt, so a later run cannot change it
    artifacts, missing = [], []
    for i, path in enumerate(a.artifact):
        if not os.path.isfile(path):
            missing.append(path)
            continue
        kept = folder / f"{stamp}-{name}.artifacts" / f"{i}-{Path(path).name}"
        kept.parent.mkdir(exist_ok=True)
        shutil.copy2(path, kept)
        artifacts.append({"path": str(kept), "from": os.path.abspath(path), "sha256": file_digest(kept)})
    if missing and exit_code == 0 and not error:
        error = "it left no artifact " + ", ".join(missing)
    if after["digest"] != before["digest"]:
        verdict = "STALE"  # the code changed while the check ran: the result belongs to no one version
    elif error:
        verdict = "BLOCKED"
    else:
        verdict = "PASS" if exit_code == 0 else "FAIL"

    receipt = {
        "version": 1, "name": name, "kind": a.kind, "command": command, "cwd": cwd, "inputs": inputs,
        "root": before["root"], "head": before["head"], "digest": before["digest"], "clean": before["clean"],
        "started": datetime.datetime.fromtimestamp(started, datetime.timezone.utc).isoformat(),
        "seconds": round(time.time() - started, 1), "exit": exit_code, "error": error,
        "verdict": verdict, "log": str(log), "log_sha256": file_digest(log),
        "artifacts": artifacts, "unverified": a.unverified,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    tail = log.read_bytes().decode(errors="replace").splitlines()[-15:]
    print("\n".join(tail))
    detail = error or f"exit {exit_code}"
    print(f"--- {name} ({a.kind}): {detail}, {receipt['seconds']}s, head {before['head'][:12]}"
          f"{'' if before['clean'] else ' + uncommitted changes'}")
    print(f"{verdict} {receipt_path}")
    return 0 if verdict == "PASS" else 1


def cmd_recheck(a):
    try:
        r = json.loads(Path(a.receipt).read_text())
    except (OSError, ValueError) as e:
        sys.exit(f"litter recheck: cannot read {a.receipt}: {e}")
    problems = []
    if r.get("verdict") != "PASS":
        problems.append(f"the verdict is {r.get('verdict')}")
    if a.head:
        # the commit being accepted, wherever the receipt's worktree is now: only a clean run proves a commit
        want = git(os.getcwd(), "rev-parse", "--verify", a.head + "^{commit}").strip()
        if not r["clean"]:
            problems.append("the check ran with uncommitted changes, so it proves no commit: commit, then verify")
        elif r["head"] != want:
            problems.append(f"the check ran on {r['head'][:12]}, not on {want[:12]}")
        elif fingerprint(r["head"], b"", [], r.get("inputs", [])) != r["digest"]:
            problems.append("an input changed since the check ran")
    else:
        now = snapshot(r["root"], r.get("inputs", []))
        if now["head"] != r["head"]:
            problems.append(f"HEAD moved from {r['head'][:12]} to {now['head'][:12]}")
        elif now["digest"] != r["digest"]:
            problems.append("the working tree or an input changed since the check ran")
    if file_digest(r["log"]) != r.get("log_sha256"):
        problems.append("the log is missing or changed")
    for art in r.get("artifacts", []):
        if file_digest(art["path"]) != art["sha256"]:
            problems.append(f"the artifact {art['path']} is missing or changed")
    if problems:
        print(f"REFUSED {a.receipt}: " + "; ".join(problems))
        return 1
    state = "committed" if r["clean"] else "with uncommitted changes, bound by digest"
    print(f"OK {r['name']} PASS ({r.get('kind', 'test')}) on {r['head'][:12]} ({state}), run {r['started']}:"
          f" {' '.join(r['command'])}")
    for art in r.get("artifacts", []):
        print(f"  artifact {art['path']}")
    for gap in r.get("unverified", []):
        print(f"  unverified: {gap}")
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
    """(sign, text) of each line added or removed in span; a file's header (`--- a/x`) is not a line."""
    hunk = False
    for line in git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", span, "--",
                    *specs).splitlines():
        if line.startswith("diff --git "):
            hunk = False
        elif line.startswith("@@"):
            hunk = True
        elif hunk and line[:1] in "+-":
            yield line[0], line[1:]


def cmd_delta(a):
    root = git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
    span = a.range if ".." in a.range else f"{a.range}..HEAD"
    commits = len(git(root, "rev-list", span).split())

    files = {"A": 0, "D": 0}
    for line in git(root, "diff", "--name-status", "--no-renames", span).splitlines():
        if line[:1] in files:
            files[line[:1]] += 1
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
    temporary = {"+": 0, "-": 0}
    for sign, text in changed_lines(root, span):
        temporary[sign] += "TEMPORARY:" in text
    added, removed = temporary["+"], temporary["-"]
    print(f"  {'TEMPORARY: markers':<22} +{added:<6} -{removed:<6} net {added - removed:+d}")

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
            for sign, text in changed_lines(root, span, *specs):
                if pattern.search(text):
                    added += sign == "+"
                    removed += sign == "-"
        print(f"    {c['name']:<20} +{added:<6} -{removed:<6} net {added - removed:+d}")
    return 0


def cmd_stats(a):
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
    v.add_argument("command", nargs=argparse.REMAINDER, help="-- then the check, run without a shell")
    r = sub.add_parser("recheck", help="refuse a receipt that is not PASS or whose code has changed since")
    r.add_argument("receipt")
    r.add_argument("--head", help="the commit you accept: refuse unless the check ran on it with nothing uncommitted")
    d = sub.add_parser("delta", help="files, lines and concepts added and removed between two commits")
    d.add_argument("range", help="BASE..HEAD, or BASE for BASE..HEAD")
    d.add_argument("--config", help="concept patterns (default: .litter.json at the repository root)")
    s = sub.add_parser("stats", help="a piggery team's members and mail by kind (read-only)")
    s.add_argument("team", help="team name or id")
    a = p.parse_args(argv)
    return {"verify": cmd_verify, "recheck": cmd_recheck, "delta": cmd_delta, "stats": cmd_stats}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
