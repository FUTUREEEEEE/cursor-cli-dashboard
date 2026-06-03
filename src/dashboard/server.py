import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from dashboard.sessions import build_name_index, read_session_name
from dashboard.state_machine import infer_status, normalize_status
from dashboard.store import (
    DEFAULT_WORKSPACE,
    DEFAULT_WORKSPACES,
    RECENT_DAYS,
    REPO_ROOT,
    STATE_PATH,
    apply_status,
    enrich_agent_for_api,
    filter_agents,
    get_agent,
    instruction_started_now,
    is_active,
    list_agents,
    mtime_to_iso,
)
from dashboard.transcript import scan_transcripts

WEB_DIR = REPO_ROOT / "web"
SCAN_INTERVAL_S = 10

app = FastAPI(title="Cursor Agent Dashboard")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

_last_state_mtime: float = 0.0


def refresh_from_transcripts() -> None:
    from dashboard.store import _lock, load_state, save_state

    build_name_index()
    scanned_list = scan_transcripts()
    with _lock:
        state = load_state()
        agents = state.setdefault("agents", {})
        for scanned in scanned_list:
            agent_id = scanned["session_id"]
            existing = agents.get(agent_id) or {}
            merged = {**existing, **{k: v for k, v in scanned.items() if k != "lines"}}
            status = normalize_status(infer_status(merged, scanned))

            instruction = scanned.get("current_instruction") or ""
            prev_instruction = existing.get("current_instruction") or ""
            instruction_started_at = existing.get("instruction_started_at")
            if instruction and instruction != prev_instruction:
                instruction_started_at = instruction_started_now()

            slug = scanned.get("workspace_slug")
            session_name = read_session_name(agent_id, slug)

            record = agents.setdefault(agent_id, {"session_id": agent_id})
            record.update(
                {
                    "session_id": agent_id,
                    "session_name": session_name,
                    "activity_at": mtime_to_iso(scanned["transcript_mtime"]),
                    "workspace_slug": slug,
                    "transcript_path": scanned.get("transcript_path"),
                    "current_instruction": instruction,
                    "task_preview": scanned.get("task_preview"),
                    "instruction_started_at": instruction_started_at,
                    "last_tool": scanned.get("last_tool"),
                    "last_reply": scanned.get("last_reply"),
                    "last_reply_preview": scanned.get("last_reply_preview"),
                }
            )
            apply_status(record, status)
        save_state(state)


@app.on_event("startup")
async def startup() -> None:
    refresh_from_transcripts()

    async def loop() -> None:
        while True:
            await asyncio.sleep(SCAN_INTERVAL_S)
            refresh_from_transcripts()

    asyncio.create_task(loop())


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/agents")
def api_agents(
    workspace: str | None = Query(default=None),
    recent_days: int = RECENT_DAYS,
    all_workspaces: bool = False,
) -> dict:
    if all_workspaces or workspace == "":
        ws = None
    elif workspace is not None:
        ws = tuple(s.strip() for s in workspace.split(",") if s.strip())
    else:
        ws = DEFAULT_WORKSPACES
    visible = filter_agents(list_agents(), workspace=ws, recent_days=recent_days)
    active = sum(1 for a in visible if a.get("is_active"))
    return {
        "agents": visible,
        "stats": {"active": active, "total": len(visible)},
        "filter": {
            "workspace": ws,
            "recent_days": recent_days,
            "all_workspaces": all_workspaces,
        },
    }


@app.get("/api/agents/{agent_id}")
def api_agent(agent_id: str) -> dict:
    agent = get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="agent not found")
    agent = dict(agent)
    agent["is_active"] = is_active(agent)
    return {"agent": enrich_agent_for_api(agent)}


@app.get("/api/events")
async def api_events() -> StreamingResponse:
    global _last_state_mtime

    async def stream():
        global _last_state_mtime
        if STATE_PATH.exists():
            _last_state_mtime = STATE_PATH.stat().st_mtime
        while True:
            await asyncio.sleep(1)
            if not STATE_PATH.exists():
                continue
            mtime = STATE_PATH.stat().st_mtime
            if mtime <= _last_state_mtime:
                continue
            _last_state_mtime = mtime
            payload = json.dumps({"type": "agents_updated"})
            yield f"data: {payload}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/web/{path:path}")
def web_assets(path: str) -> FileResponse:
    file_path = WEB_DIR / path
    if not file_path.exists():
        raise HTTPException(status_code=404)
    return FileResponse(file_path)
