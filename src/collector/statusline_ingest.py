#!/usr/bin/env python3
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashboard.sessions import read_session_meta, read_session_name
from dashboard.state_machine import infer_status
from dashboard.store import get_agent, list_agents, upsert_agent
from dashboard.transcript import (
    extract_latest_user_task,
    parse_lines,
    transcript_has_pending_tool,
    workspace_slug_from_path,
)


def main() -> int:
    raw = sys.stdin.read()
    if not raw.strip():
        print("Dashboard: 0 active")
        return 0
    payload = json.loads(raw)
    agent_id = payload.get("session_id")
    if not agent_id:
        active = [a for a in list_agents() if a.get("status") in ("working", "reconnecting")]
        print(f"Dashboard: {len(active)} active")
        return 0

    model = payload.get("model") or {}
    ctx = payload.get("context_window") or {}
    slug = None
    path = None
    if payload.get("transcript_path"):
        path = Path(payload["transcript_path"])
        slug = workspace_slug_from_path(path)

    existing = get_agent(agent_id) or {}
    scanned = None
    if path and path.exists():
        lines = parse_lines(path)
        mtime = path.stat().st_mtime
        scanned = {
            "transcript_mtime": mtime,
            "pending_tool": transcript_has_pending_tool(
                lines, transcript_mtime=mtime, now=time.time()
            ),
            "lines": lines,
        }

    merged = dict(existing)
    if slug:
        merged["workspace_slug"] = slug
    meta = read_session_meta(agent_id, slug)
    status = infer_status(merged, scanned)

    fields = {
        "cwd": payload.get("cwd"),
        "model": model.get("display_name") or model.get("id"),
        "context_used_pct": ctx.get("used_percentage"),
        "status": status,
    }
    if payload.get("session_name"):
        fields["session_name"] = payload["session_name"]
    elif not existing.get("session_name"):
        name = read_session_name(agent_id, slug)
        if name:
            fields["session_name"] = name

    if path:
        fields["transcript_path"] = str(path)
        lines = parse_lines(path)
        task = extract_latest_user_task(lines)
        fields["current_instruction"] = task
        fields["task_preview"] = task[:200] + ("..." if len(task) > 200 else "")

    upsert_agent(agent_id, touch=False, **fields)

    active = [a for a in list_agents() if a.get("status") in ("working", "reconnecting")]
    print(f"Dashboard: {len(active)} active")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
