#!/bin/sh
# Installs litter into piggery (v0.11 or later): the templates (litter, litter-director), the law, the forms
# (~/.litter/forms), the skills (~/.agents/skills), the `litter` command, and in ~/.piggery: the law's
# `prompts:` entries, each role's model in `roles:` (an entry you already have is kept), and pi-utils left
# out of pi workers. Safe to run again. A file it replaces is kept under ~/.litter/backups/; a config that
# `piggery check` refuses is put back as it was.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PIG="$HOME/.piggery"
BIN="${LITTER_BIN:-$HOME/.local/bin}"
SKILLS="${LITTER_SKILLS:-$HOME/.agents/skills}"
BACKUP="$HOME/.litter/backups/$(date +%Y%m%d-%H%M%S)"

command -v piggery >/dev/null || { echo "install: piggery is not on PATH" >&2; exit 1; }
[ -f "$PIG/config.yaml" ] || { echo "install: no $PIG/config.yaml; run 'piggery setup pi' first" >&2; exit 1; }
# v0.11 brought config.yaml `roles:` and the timers `working_for` and `every`; an older piggery refuses them.
piggery template --help 2>&1 | grep -Eq '^[[:space:]]+update ' || {
  echo "install: litter needs piggery v0.11 or later; run 'piggery update', then 'piggery setup --outdated'" >&2; exit 1; }

bash "$HERE/tools/selftest.sh" >/dev/null || { echo "install: tools/selftest.sh failed" >&2; exit 1; }
echo "ok   selftest"
bash "$HERE/tools/budget.sh" >/dev/null || { echo "install: tools/budget.sh failed" >&2; exit 1; }
echo "ok   budget"

# put <src> <dest>: copy, keeping a different <dest> in the backup folder first
put() {
  if [ -e "$2" ] && diff -rq "$1" "$2" >/dev/null 2>&1; then echo "same $2"; return; fi
  if [ -e "$2" ]; then mkdir -p "$BACKUP" && mv "$2" "$BACKUP/" && echo "kept $BACKUP/$(basename "$2")"; fi
  mkdir -p "$(dirname "$2")" && cp -R "$1" "$2" && echo "ok   $2"
}
put "$HERE/templates/litter" "$PIG/templates/litter"
put "$HERE/templates/litter-director" "$PIG/templates/litter-director"
put "$HERE/rules/litter-law.md" "$PIG/rules/litter-law.md"
put "$HERE/forms" "$HOME/.litter/forms"

mkdir -p "$BIN" && ln -sf "$HERE/tools/litter.py" "$BIN/litter" && echo "ok   $BIN/litter -> tools/litter.py"
command -v litter >/dev/null || echo "note: $BIN is not on your PATH; workers need 'litter' on theirs"

# Skills are user-level: pi loads ~/.agents/skills in every session, piggery's workers included; a skill
# of a project is not loaded in its worktrees. A different file already at a skill's name is kept.
mkdir -p "$SKILLS"
for d in "$HERE"/skills/*/; do
  name=$(basename "$d"); dest="$SKILLS/$name"
  if [ -L "$dest" ] && [ "$(readlink "$dest")" = "${d%/}" ]; then echo "same $dest"; continue; fi
  if [ -e "$dest" ] || [ -L "$dest" ]; then mkdir -p "$BACKUP" && mv "$dest" "$BACKUP/" && echo "kept $BACKUP/$name"; fi
  ln -s "${d%/}" "$dest" && echo "ok   $dest -> skills/$name"
done

# pi-utils moves a command still running after 30s to the background and tells the agent to end its turn
# (pi --mode rpc counts as a UI, so piggery's workers get it too): the worker would end its turn with a
# check still running. Workers leave the package out; your own pi sessions keep it.
if grep -q 'pi-utils' "$HOME/.pi/agent/settings.json" 2>/dev/null && [ -f "$PIG/harness/pi.json" ]; then
  python3 - "$PIG/harness/pi.json" "$BACKUP" <<'EOF'
import json, os, shutil, sys
path, backup = sys.argv[1], sys.argv[2]
profile = json.load(open(path))
if "pi-utils" in profile.get("blacklist", []):
    print("same harness/pi.json blacklist")
else:
    os.makedirs(backup, exist_ok=True)
    shutil.copy2(path, os.path.join(backup, "pi.json"))
    profile["blacklist"] = profile.get("blacklist", []) + ["pi-utils"]
    open(path, "w").write(json.dumps(profile, indent=2) + "\n")
    print(f"ok   harness/pi.json blacklist: pi-utils (old one kept in {backup})")
EOF
fi

# The law reaches every litter and litter-director role, piggery's general policy every litter role,
# through `prompts:`; each role's harness, model and thinking go in `roles:` as "<template>/<role>", only
# where that key is missing, so a choice made there (or moved there by piggery's own upgrade) is kept.
# The reviewer runs on another model family than the writers (GLM 5.4, served by Mistral; it has no
# `medium` thinking level, and piggery refuses a worker whose harness runs another level). The Scout only
# reads and cites, so it runs on a small fast model (Haiku).
python3 - "$PIG/config.yaml" "$BACKUP" <<'EOF'
import os, re, shutil, sys
path, backup = sys.argv[1], sys.argv[2]
text = orig = open(path).read()
ROLES = {
    "litter/lead": "{harness: pi, model: cliproxyapi/claude-sonnet-5-5, thinking: high}",
    "litter/peer": "{harness: pi, model: cliproxyapi/claude-sonnet-5-5, thinking: medium}",
    "litter/reviewer": "{harness: pi, model: cliproxyapi/mistral-glm-5.4, thinking: high}",
    "litter/scout": "{harness: pi, model: cliproxyapi/claude-haiku-5-5, thinking: medium}",
    "litter-director/scout": "{harness: pi, model: cliproxyapi/claude-haiku-5-5, thinking: medium}",
}

law = re.search(r"^(\s*)- file: rules/litter-law\.md\s*\n\s*roles:\s*\[([^\]]*)\]", text, re.M)
if law and "litter-director/*" in law.group(2):
    print("same config.yaml prompts")
elif law:  # an install from before the Director: the law reaches its roles too
    start, end = law.span(2)
    text = text[:start] + law.group(2).rstrip() + ', "litter-director/*"' + text[end:]
    print("ok   config.yaml prompts: litter-law also for litter-director/*")
else:
    entries = ('  - file: rules/litter-law.md\n    roles: ["litter/*", "litter-director/*"]\n'
               '  - file: rules/general-policy.md\n    roles: ["litter/*"]\n')
    if re.search(r"^prompts:\s*\[\]\s*$", text, re.M):
        text = re.sub(r"^prompts:\s*\[\]\s*$", "prompts:\n" + entries.rstrip("\n"), text, count=1, flags=re.M)
    elif re.search(r"^prompts:\s*$", text, re.M):
        text = re.sub(r"^prompts:\s*\n", lambda m: m.group(0) + entries, text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\nprompts:\n" + entries
    print("ok   config.yaml prompts: litter-law for litter/* and litter-director/*, general-policy for litter/*")

head = re.search(r"^roles:[ \t]*([^#\n]*).*\n?", text, re.M)
if head and head.group(1).strip() not in ("", "{}"):
    print("note: config.yaml roles: is on one line; add by hand the entries it lacks of:")
    for k, v in ROLES.items():
        print(f'  "{k}": {v}')
else:
    rest = text[head.end():] if head else ""
    end = re.search(r"^[^\s#]", rest, re.M)
    block = rest[:end.start()] if end else rest
    has = lambda k: re.search(r"^\s+[\"']?" + re.escape(k) + r"[\"']?\s*:", block, re.M)
    missing = []
    for k in ROLES:  # an entry of yours that covers the role (piggery: <template>/<role>, <template>/*, <role>, *) stays
        template, role = k.split("/")
        cover = next((c for c in (k, f"{template}/*", role, "*") if has(c)), None)
        if cover is None:
            missing.append(k)
        elif cover != k:
            print(f'note: config.yaml roles: "{cover}" covers {k}, so it is kept; litter\'s default: "{k}": {ROLES[k]}')
        elif k == "litter/reviewer" and re.search(r"^\s+[\"']?litter/reviewer[\"']?\s*:.*claude", block, re.M):
            print(f'note: config.yaml roles: "{k}" runs Claude, the writers\' family; litter now suggests {ROLES[k]}')
    first = re.search(r"^([ \t]+)[^\s#]", block, re.M)
    pad = first.group(1) if first else "  "
    lines = "".join(f'{pad}"{k}": {ROLES[k]}\n' for k in missing)
    if not missing:
        print("same config.yaml roles")
    else:
        if head:  # `roles: {}` becomes a block; a bare `roles:` line keeps its comment
            line = head.group(0) if not head.group(1).strip() else "roles:\n"
            text = text[:head.start()] + line.rstrip("\n") + "\n" + lines + rest
        else:
            text = text.rstrip("\n") + "\nroles:\n" + lines
        print("ok   config.yaml roles: " + ", ".join(missing))

if text != orig:
    os.makedirs(backup, exist_ok=True)
    shutil.copy2(path, os.path.join(backup, "config.yaml"))
    open(path + ".litter-new", "w").write(text)
    os.replace(path + ".litter-new", path)
    print(f"     old config.yaml kept in {backup}")
EOF
changed=no; [ -f "$BACKUP/config.yaml" ] && changed=yes

if ! piggery check; then
  [ "$changed" = yes ] && cp "$BACKUP/config.yaml" "$PIG/config.yaml" && echo "install: piggery check refused; config.yaml put back" >&2
  [ -d "$BACKUP" ] && echo "install: the files it replaced are in $BACKUP" >&2
  exit 1
fi
echo "ok   piggery check"
python3 "$HERE/tools/litter.py" doctor >/dev/null 2>&1 || echo "note: 'litter doctor' reports a problem; run it to see"
# piggery reads config.yaml at each spawn and session start, a template at each team found (docs/guide.md)
echo "next: new teams and spawns get this now; a running team keeps its template, a running worker its"
echo "      prompts until 'piggery reload <worker>'"
echo "done: in your project's session, ask for 'a litter team' with the outcome you want;"
echo "      for work across repositories: litter director init, then 'found a litter-director team' there"
