#!/usr/bin/env python3
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashboard.sessions import read_session_name
from dashboard.state_machine import HOOK_STATUS
from dashboard.store import append_event, instruction_started_now, upsert_agent
from dashboard.transcript import extract_latest_user_task, parse_lines, workspace_slug_from_path


def _workspace_slug_from_payload(payload: dict, path: Path | None) -> str | None:
    if path:
        return workspace_slug_from_path(path)
    roots = payload.get("workspace_roots") or []
    if roots:
        return Path(roots[0]).name
    return None


def main() -> int:
    event_name = sys.argv[1] if len(sys.argv) > 1 else "unknown"
    raw = sys.stdin.read()
    if not raw.strip():
        return 0
    payload = json.loads(raw)
    agent_id = payload.get("conversation_id") or payload.get("session_id")
    if not agent_id:
        return 0

    transcript_path = payload.get("transcript_path")
    path = Path(transcript_path) if transcript_path else None
    fields = {}
    slug = _workspace_slug_from_payload(payload, path)

    if payload.get("session_name"):
        fields["session_name"] = payload["session_name"]
    else:
        name = read_session_name(agent_id, slug)
        if name:
            fields["session_name"] = name

    if path:
        fields["transcript_path"] = str(path)
        fields["workspace_slug"] = slug
        lines = parse_lines(path)
        task = extract_latest_user_task(lines)
        fields["current_instruction"] = task
        fields["task_preview"] = task[:200] + ("..." if len(task) > 200 else "")

    if payload.get("cwd"):
        fields["cwd"] = payload["cwd"]
    if payload.get("model"):
        fields["model"] = payload["model"]

    if event_name in HOOK_STATUS:
        fields["status"] = HOOK_STATUS[event_name]

    if event_name == "beforeSubmitPrompt":
        fields["instruction_started_at"] = instruction_started_now()

    if event_name == "stop":
        fields["last_stop_status"] = payload.get("status", "completed")

    upsert_agent(agent_id, **fields)
    append_event(agent_id, event_name, {"status": payload.get("status")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
