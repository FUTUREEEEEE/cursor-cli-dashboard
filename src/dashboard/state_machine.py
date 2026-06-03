import time

WORKING_WINDOW_S = 300
INTERRUPTED_TOOL_S = 90

HOOK_STATUS = {
    "beforeSubmitPrompt": "working",
    "preToolUse": "working",
    "sessionStart": "working",
    "sessionEnd": "stopped",
    "stop": "stopped",
}


def _parse_ts(ts: str | None) -> float | None:
    if not ts:
        return None
    from datetime import datetime

    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return dt.timestamp()


def _recent_event(record: dict, event_types: set[str], within_s: int, now: float) -> bool:
    for ev in reversed(record.get("events", [])):
        if ev.get("type") not in event_types:
            continue
        ts = _parse_ts(ev.get("ts"))
        if ts and now - ts <= within_s:
            return True
    return False


def status_from_hooks(record: dict, within_s: int = WORKING_WINDOW_S, now: float | None = None) -> str | None:
    now = now or time.time()
    for ev in reversed(record.get("events", [])):
        mapped = HOOK_STATUS.get(ev.get("type"))
        if not mapped:
            continue
        ts = _parse_ts(ev.get("ts"))
        if ts and now - ts <= within_s:
            return mapped
    return None


def infer_status(record: dict, scanned: dict | None = None, now: float | None = None) -> str:
    now = now or time.time()

    if record.get("last_stop_status") in ("completed", "aborted", "error"):
        return "stopped"

    if _recent_event(record, {"reconnecting"}, WORKING_WINDOW_S, now):
        return "reconnecting"

    hook_status = status_from_hooks(record, WORKING_WINDOW_S, now)
    if hook_status:
        return hook_status

    if not scanned:
        return "stopped"

    mtime = scanned.get("transcript_mtime")
    lines = scanned.get("lines") or []

    if scanned.get("pending_tool"):
        return "working"

    if mtime is not None and now - mtime <= WORKING_WINDOW_S:
        from dashboard.transcript import transcript_is_interrupted

        if transcript_is_interrupted(
            lines, transcript_mtime=mtime, now=now, stuck_after_s=INTERRUPTED_TOOL_S
        ):
            return "stopped"
        return "working"

    return "stopped"


def normalize_status(status: str) -> str:
    from dashboard.store import normalize_status as _norm

    return _norm(status)
