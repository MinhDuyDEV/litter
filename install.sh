#!/bin/sh
# Installs litter into piggery: the template, the law, the `litter` command, and the law's entries in
# ~/.piggery/config.yaml. Safe to run again. A file it replaces is kept under ~/.litter/backups/; a
# config that `piggery check` refuses is put back as it was.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PIG="$HOME/.piggery"
BIN="${LITTER_BIN:-$HOME/.local/bin}"
BACKUP="$HOME/.litter/backups/$(date +%Y%m%d-%H%M%S)"

command -v piggery >/dev/null || { echo "install: piggery is not on PATH" >&2; exit 1; }
[ -f "$PIG/config.yaml" ] || { echo "install: no $PIG/config.yaml; run 'piggery setup pi' first" >&2; exit 1; }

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

# The law and piggery's general policy reach every litter role through `prompts:`.
added=$(python3 - "$PIG/config.yaml" "$BACKUP" <<'EOF'
import os, re, shutil, sys
path, backup = sys.argv[1], sys.argv[2]
text = open(path).read()
if "rules/litter-law.md" in text:
    print("no"); sys.exit()
entries = ('  - file: rules/litter-law.md\n    roles: ["litter/*"]\n'
           '  - file: rules/general-policy.md\n    roles: ["litter/*"]\n')
if re.search(r"^prompts:\s*\[\]\s*$", text, re.M):
    text = re.sub(r"^prompts:\s*\[\]\s*$", "prompts:\n" + entries.rstrip("\n"), text, count=1, flags=re.M)
elif re.search(r"^prompts:\s*$", text, re.M):
    text = re.sub(r"^prompts:\s*\n", lambda m: m.group(0) + entries, text, count=1, flags=re.M)
else:
    text = text.rstrip("\n") + "\nprompts:\n" + entries
os.makedirs(backup, exist_ok=True)
shutil.copy2(path, os.path.join(backup, "config.yaml"))
open(path, "w").write(text)
print("yes")
EOF
)
if [ "$added" = yes ]; then echo "ok   config.yaml prompts: litter-law + general-policy for litter/* (old copy in $BACKUP)"
else echo "same config.yaml prompts"; fi

if ! piggery check; then
  [ "$added" = yes ] && cp "$BACKUP/config.yaml" "$PIG/config.yaml" && echo "install: piggery check refused; config.yaml put back" >&2
  exit 1
fi
echo "ok   piggery check"
[ "$added" = yes ] && echo "next: 'piggery restart' so the daemon reads the new prompts entries (it stops running workers)"
echo "done: in your project's session, ask for 'a litter team' with the outcome you want"
