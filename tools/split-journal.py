#!/usr/bin/env python3
"""Moves each ~/.litter/journal/<repo>.md into ~/.litter/repos/<repo>/: the standing grants to grants.md,
the Owner's standing rules to notes.md, the known backlog to known.md, the roadmap to roadmap.md, and each
dated section to journal/<YYYY-MM>.md. Every line of the old file lands in exactly one new file (the
`# title` line excepted), which the run checks before it moves the old files to ~/.litter/backups/.

  python3 tools/split-journal.py            # print what would go where
  python3 tools/split-journal.py --apply    # do it
"""

import argparse
import datetime
import os
import re
import shutil
import sys
from pathlib import Path

HOME = Path(os.environ.get("LITTER_HOME", Path.home() / ".litter"))
DATED = re.compile(r"^## (\d{4}-\d{2})-\d{2}\b")
PARALLEL = re.compile(r"^parallel-rules-(.+)\.md$")


def target(heading):
    """The file a `## ` section goes to, by its heading."""
    m = DATED.match(heading)
    if m:
        return f"journal/{m.group(1)}.md"
    h = heading.lower()
    if "standing grants" in h:
        return "grants.md"
    if re.search(r"để sau|known|backlog", h):
        return "known.md"
    if re.search(r"lộ trình|roadmap", h):
        return "roadmap.md"
    return "notes.md"


def split(lines):
    """{relative file: [lines]} and how many title lines were dropped."""
    out, current, dropped = {}, None, 0
    for line in lines:
        if line.startswith("## "):
            current = target(line)
        if current is None:  # before the first section: the title goes, anything else is a note
            if line.startswith("# ") or not line.strip():
                dropped += 1
                continue
            out.setdefault("notes.md", []).append(line)
            continue
        out.setdefault(current, []).append(line)
    return out, dropped


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    src, repos = HOME / "journal", HOME / "repos"
    files = sorted(f for f in src.glob("*.md") if f.name != "README.md")
    if not files:
        sys.exit(f"split-journal: nothing to move in {src}")
    plan = {}
    for f in files:
        lines = f.read_text().splitlines()
        m = PARALLEL.match(f.name)
        if m:  # the parallel-run rules of one repository are standing rules: they join its notes
            plan.setdefault(m.group(1), {}).setdefault("notes.md", []).extend([""] + lines)
            print(f"{f.name}: {len(lines)} lines -> {m.group(1)}/notes.md")
            continue
        parts, dropped = split(lines)
        if sum(map(len, parts.values())) + dropped != len(lines):
            sys.exit(f"split-journal: {f.name}: lines lost in the split; nothing written")
        for rel, chunk in parts.items():
            plan.setdefault(f.stem, {}).setdefault(rel, []).extend(chunk)
        print(f"{f.name}: {len(lines)} lines -> " + ", ".join(f"{rel} {len(c)}" for rel, c in sorted(parts.items())))
    for repo, parts in plan.items():
        notes = len(parts.get("notes.md", []))
        if notes > 150:
            print(f"note: {repo}/notes.md would have {notes} lines (cap 150): the Supervisor trims it, or moves "
                  f"rules that hold for everyone to the repository's AGENTS.md")
        clash = [rel for rel in parts if (repos / repo / rel).exists()]
        if clash:
            sys.exit(f"split-journal: {repos / repo} already has {', '.join(clash)}; nothing written")
    if not a.apply:
        print("dry run: nothing written (--apply to move)")
        return 0
    for repo, parts in plan.items():
        for rel, chunk in parts.items():
            dest = repos / repo / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("\n".join(chunk).strip("\n") + "\n")
        for d in ("cards", "handbacks", "scouts"):
            (repos / repo / d).mkdir(exist_ok=True)
        decisions = repos / repo / "decisions.md"
        if not decisions.exists():
            decisions.write_text("# Decisions (date · what · why · who · what would reopen it; a change of mind is"
                                 " a new line naming the old)\n")
    moved = sum(len("\n".join(c).strip("\n").splitlines()) for parts in plan.values() for c in parts.values())
    print(f"wrote {moved} lines into {repos}")
    backup = HOME / "backups" / (datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-journal")
    backup.mkdir(parents=True)
    for f in sorted(src.iterdir()):
        if f.name != "README.md":
            shutil.move(str(f), backup / f.name)
    (src / "README.md").write_text(f"The journals moved to {repos}/<repo>/ on {datetime.date.today()};"
                                   f" the old files are in {backup}.\n")
    print(f"old files kept in {backup}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
