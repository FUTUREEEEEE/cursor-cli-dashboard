#!/usr/bin/env bash
set -euo pipefail

REPO="/Data/XiaqiangTang/code/cursor-agent-dashboard"
PYTHON="${PYTHON:-python3}"
HOOK="$PYTHON $REPO/src/collector/hook_ingest.py"
HOOKS_FILE="$HOME/.cursor/hooks.json"
BACKUP="$HOME/.cursor/hooks.json.bak.$(date +%Y%m%d%H%M%S)"

cp "$HOOKS_FILE" "$BACKUP"
echo "Backed up hooks to $BACKUP"

NOTIFY_CMD=$(python3 -c "
import json, pathlib
p = pathlib.Path('$HOOKS_FILE')
data = json.loads(p.read_text())
for h in data.get('hooks', {}).get('stop', []):
    if 'cursor-notify' in h.get('command', ''):
        print(h['command'])
        break
")

if [ -z "$NOTIFY_CMD" ]; then
  NOTIFY_CMD="/home/XiaqiangTang/.local/bin/node /Data/XiaqiangTang/code/cursor-notify/src/cli.js hook"
fi

python3 << PY
import json
from pathlib import Path

hooks_file = Path("$HOOKS_FILE")
data = json.loads(hooks_file.read_text())
hooks = data.setdefault("hooks", {})

def add(event, cmd):
    entries = hooks.setdefault(event, [])
    if any(cmd in e.get("command", "") for e in entries):
        return
    entries.append({"command": cmd, "timeout": 10})

hook = "$HOOK"
add("sessionStart", f"{hook} sessionStart")
add("sessionEnd", f"{hook} sessionEnd")
add("preToolUse", f"{hook} preToolUse")
add("postToolUse", f"{hook} postToolUse")
add("afterAgentThought", f"{hook} afterAgentThought")
add("beforeSubmitPrompt", f"{hook} beforeSubmitPrompt")

stop_entries = hooks.setdefault("stop", [])
stop_entries = [e for e in stop_entries if "hook_ingest" not in e.get("command", "")]
notify = "$NOTIFY_CMD"
dashboard_stop = {"command": f"{hook} stop", "timeout": 10}
notify_entry = next((e for e in stop_entries if "cursor-notify" in e.get("command", "")), None)
if notify_entry is None:
    stop_entries = [{"command": notify, "timeout": 10}, dashboard_stop]
else:
    stop_entries = [e for e in stop_entries if "cursor-notify" not in e.get("command", "")]
    stop_entries = [{"command": notify, "timeout": 10}] + [e for e in stop_entries if "hook_ingest" not in e.get("command", "")] + [dashboard_stop]
hooks["stop"] = stop_entries

hooks_file.write_text(json.dumps(data, indent=2) + "\n")
print("Updated", hooks_file)
PY

chmod +x "$REPO/src/collector/hook_ingest.py"
chmod +x "$REPO/src/collector/statusline_ingest.py"
echo "Done. Restart Cursor CLI sessions to pick up hooks."
