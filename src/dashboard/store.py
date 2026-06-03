import fcntl
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_lock = threading.RLock()

STATE_PATH = Path.home() / ".cursor-agent-dashboard" / "state.json"
PROJECTS_ROOT = Path.home() / ".cursor/projects"
REPO_ROOT = Path("/Data/XiaqiangTang/code/cursor-agent-dashboard")

DASHBOARD_STATUSES = ("working", "reconnecting", "stopped")

ACTIVE_STATUSES = {"working", "reconnecting"}

DEFAULT_WORKSPACE = os.environ.get("DASHBOARD_WORKSPACE", "Data")
DEFAULT_WORKSPACES = tuple(
    s.strip()
    for s in os.environ.get("DASHBOARD_WORKSPACES", "Data,home-XiaqiangTang").split(",")
    if s.strip()
)
RECENT_DAYS = int(os.environ.get("DASHBOARD_RECENT_DAYS", "14"))
ACTIVE_RECENT_S = int(os.environ.get("DASHBOARD_ACTIVE_WINDOW_S", "300"))
STATUS_STALE_S = int(os.environ.get("DASHBOARD_STATUS_STALE_S", "90"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _empty_state() -> dict:
    return {"version": 1, "agents": {}}


def load_state() -> dict:
    with _lock:
        if not STATE_PATH.exists():
            return _empty_state()
        with STATE_PATH.open("r", encoding="utf-8", errors="surrogateescape") as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)
            raw = f.read()
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        if not raw.strip():
            return _empty_state()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            try:
                data, _idx = json.JSONDecoder().raw_decode(raw)
                save_state(data)
            except json.JSONDecodeError:
                return _empty_state()
        if "agents" not in data:
            data["agents"] = {}
        return data


def save_state(state: dict) -> None:
    with _lock:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_PATH.with_name(STATE_PATH.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        tmp.replace(STATE_PATH)


def _parse_ts(ts: str | None) -> float | None:
    if not ts:
        return None
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return dt.timestamp()


def status_is_stale(record: dict, within_s: int = STATUS_STALE_S) -> bool:
    ts = _parse_ts(record.get("status_updated_at"))
    if ts is None:
        return True
    return time.time() - ts > within_s


def upsert_agent(agent_id: str, *, touch: bool = True, **fields: Any) -> dict:
    state = load_state()
    agents = state.setdefault("agents", {})
    record = agents.setdefault(agent_id, {"session_id": agent_id})
    record["session_id"] = agent_id
    if touch:
        record["updated_at"] = _now_iso()
        record["activity_at"] = _now_iso()
    status = fields.pop("status", None)
    for key, value in fields.items():
        if value is not None:
            record[key] = value
    if status is not None:
        apply_status(record, status)
    save_state(state)
    return record


def mtime_to_iso(mtime: float) -> str:
    return datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()


def is_visible(agent: dict, workspace: str | tuple[str, ...] | None, recent_days: int) -> bool:
    if workspace:
        allowed = (workspace,) if isinstance(workspace, str) else workspace
        if agent.get("workspace_slug") not in allowed:
            return False
    activity_ts = _parse_ts(agent.get("activity_at"))
    if activity_ts is None:
        return False
    return time.time() - activity_ts <= recent_days * 86400


def is_active(agent: dict) -> bool:
    return agent.get("status") in ACTIVE_STATUSES


def _interaction_ts(agent: dict) -> float:
    for key in ("activity_at", "updated_at"):
        ts = _parse_ts(agent.get(key))
        if ts is not None:
            return ts
    return 0.0


def filter_agents(
    agents: list[dict],
    workspace: str | tuple[str, ...] | None = None,
    recent_days: int = RECENT_DAYS,
) -> list[dict]:
    if workspace is None:
        workspace = DEFAULT_WORKSPACES
    visible = [a for a in agents if is_visible(a, workspace, recent_days)]
    for a in visible:
        a["is_active"] = is_active(a)
        enrich_agent_for_api(a)
    visible.sort(key=_interaction_ts, reverse=True)
    return visible


def append_event(agent_id: str, event_type: str, detail: dict | None = None) -> None:
    state = load_state()
    agents = state.setdefault("agents", {})
    record = agents.setdefault(agent_id, {"session_id": agent_id, "events": []})
    events = record.setdefault("events", [])
    events.append({"ts": _now_iso(), "type": event_type, "detail": detail or {}})
    record["events"] = events[-10:]
    record["updated_at"] = _now_iso()
    record["activity_at"] = _now_iso()
    save_state(state)


def list_agents() -> list[dict]:
    state = load_state()
    agents = list(state.get("agents", {}).values())
    agents.sort(key=_interaction_ts, reverse=True)
    return agents


def get_agent(agent_id: str) -> dict | None:
    return load_state().get("agents", {}).get(agent_id)


def instruction_started_now() -> str:
    return _now_iso()


def enrich_agent_for_api(agent: dict) -> dict:
    out = dict(agent)
    if out.get("is_active") and out.get("instruction_started_at"):
        started = _parse_ts(out["instruction_started_at"])
        if started is not None:
            out["instruction_elapsed_s"] = int(time.time() - started)
    started = _parse_ts(out.get("status_updated_at"))
    if started is not None:
        out["status_elapsed_s"] = int(time.time() - started)
    return out


def apply_status(record: dict, status: str) -> None:
    status = normalize_status(status)
    prev = normalize_status(record.get("status") or "")
    record["status"] = status
    if prev != status or not record.get("status_updated_at"):
        record["status_updated_at"] = _now_iso()


def normalize_status(status: str) -> str:
    if status in DASHBOARD_STATUSES:
        return status
    if status == "reconnecting":
        return "reconnecting"
    working = {
        "transfer",
        "loading",
        "waiting-for-user",
        "waiting-for-confirmation",
        "shell-running",
        "planning",
        "generating",
        "queued",
        "reviewing",
        "thinking",
        "coding",
        "idle",
    }
    if status in working:
        return "working"
    return "stopped"
