#!/bin/sh
# Installs litter into piggery (v0.11 or later): the template, the law, the `litter` command, and in
# ~/.piggery/config.yaml the law's `prompts:` entries and each role's model in `roles:` (an entry you
# already have is kept). Safe to run again. A file it replaces is kept under ~/.litter/backups/; a
# config that `piggery check` refuses is put back as it was.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PIG="$HOME/.piggery"
BIN="${LITTER_BIN:-$HOME/.local/bin}"
BACKUP="$HOME/.litter/backups/$(date +%Y%m%d-%H%M%S)"

command -v piggery >/dev/null || { echo "install: piggery is not on PATH" >&2; exit 1; }
[ -f "$PIG/config.yaml" ] || { echo "install: no $PIG/config.yaml; run 'piggery setup pi' first" >&2; exit 1; }
# v0.11 brought config.yaml `roles:` and the timers `working_for` and `every`; an older piggery refuses them.
piggery template --help 2>&1 | grep -Eq '^[[:space:]]+update ' || {
  echo "install: litter needs piggery v0.11 or later; run 'piggery update', then 'piggery setup --outdated'" >&2; exit 1; }

bash "$HERE/tools/selftest.sh" >/dev/null || { echo "install: tools/selftest.sh failed" >&2; exit 1; }
echo "ok   selftest"

# put <src> <dest>: copy, keeping a different <dest> in the backup folder first
put() {
  if [ -e "$2" ] && diff -rq "$1" "$2" >/dev/null 2>&1; then echo "same $2"; return; fi
  if [ -e "$2" ]; then mkdir -p "$BACKUP" && mv "$2" "$BACKUP/" && echo "kept $BACKUP/$(basename "$2")"; fi
  mkdir -p "$(dirname "$2")" && cp -R "$1" "$2" && echo "ok   $2"
}
put "$HERE/templates/litter" "$PIG/templates/litter"
put "$HERE/rules/litter-law.md" "$PIG/rules/litter-law.md"

mkdir -p "$BIN" && ln -sf "$HERE/tools/litter.py" "$BIN/litter" && echo "ok   $BIN/litter -> tools/litter.py"
command -v litter >/dev/null || echo "note: $BIN is not on your PATH; workers need 'litter' on theirs"

# The law and piggery's general policy reach every litter role through `prompts:`; each role's harness,
# model and thinking go in `roles:` as "litter/<role>", only where that key is missing, so a choice made
# there (or moved there by piggery's own upgrade) is kept.
python3 - "$PIG/config.yaml" "$BACKUP" <<'EOF'
import os, re, shutil, sys
path, backup = sys.argv[1], sys.argv[2]
text = orig = open(path).read()
ROLES = {
    "litter/lead": "{harness: pi, model: cliproxyapi/claude-sonnet-5-5, thinking: high}",
    "litter/peer": "{harness: pi, model: cliproxyapi/claude-sonnet-5-5, thinking: medium}",
    "litter/reviewer": "{harness: pi, model: cliproxyapi/claude-opus-5-5, thinking: medium}",
}

if "rules/litter-law.md" in text:
    print("same config.yaml prompts")
else:
    entries = ('  - file: rules/litter-law.md\n    roles: ["litter/*"]\n'
               '  - file: rules/general-policy.md\n    roles: ["litter/*"]\n')
    if re.search(r"^prompts:\s*\[\]\s*$", text, re.M):
        text = re.sub(r"^prompts:\s*\[\]\s*$", "prompts:\n" + entries.rstrip("\n"), text, count=1, flags=re.M)
    elif re.search(r"^prompts:\s*$", text, re.M):
        text = re.sub(r"^prompts:\s*\n", lambda m: m.group(0) + entries, text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\nprompts:\n" + entries
    print("ok   config.yaml prompts: litter-law + general-policy for litter/*")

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
    for k in ROLES:  # an entry of yours that covers the role (piggery: litter/<role>, litter/*, <role>, *) stays
        role = k.split("/")[1]
        cover = next((c for c in (k, "litter/*", role, "*") if has(c)), None)
        if cover is None:
            missing.append(k)
        elif cover != k:
            print(f'note: config.yaml roles: "{cover}" covers {k}, so it is kept; litter\'s default: "{k}": {ROLES[k]}')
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
  [ -d "$BACKUP" ] && echo "install: the template and law it replaced are in $BACKUP" >&2
  exit 1
fi
echo "ok   piggery check"
[ "$changed" = yes ] && echo "next: 'piggery restart' so the daemon reads the new prompts and roles entries (it stops running workers)"
echo "done: in your project's session, ask for 'a litter team' with the outcome you want"
