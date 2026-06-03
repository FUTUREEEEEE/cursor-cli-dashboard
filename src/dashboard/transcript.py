import json
import re
import time
from pathlib import Path

from dashboard.store import PROJECTS_ROOT

USER_QUERY_RE = re.compile(r"<user_query>\s*(.*?)\s*</user_query>", re.DOTALL)
SYSTEM_ONLY_RE = re.compile(r"^\s*<system_reminder>", re.DOTALL)


def discover_transcripts() -> list[Path]:
    paths = []
    if not PROJECTS_ROOT.exists():
        return paths
    for jsonl in PROJECTS_ROOT.glob("*/agent-transcripts/*/*.jsonl"):
        if "/subagents/" in str(jsonl):
            continue
        if jsonl.parent.name != jsonl.stem:
            continue
        paths.append(jsonl)
    return paths


def workspace_slug_from_path(transcript_path: Path) -> str:
    parts = transcript_path.parts
    idx = parts.index("projects") if "projects" in parts else -1
    if idx >= 0 and idx + 1 < len(parts):
        return parts[idx + 1]
    return "unknown"


def parse_lines(transcript_path: Path) -> list[dict]:
    lines = []
    with transcript_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            lines.append(json.loads(line))
    return lines


def _user_message_text(row: dict) -> str:
    parts = []
    for block in row.get("message", {}).get("content", []):
        if block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "\n".join(parts).strip()


def _normalize_instruction(text: str) -> str:
    match = USER_QUERY_RE.search(text)
    if match:
        return match.group(1).strip()
    if SYSTEM_ONLY_RE.match(text):
        return ""
    return text.strip()


def extract_latest_user_task(lines: list[dict]) -> str:
    for row in reversed(lines):
        if row.get("role") != "user":
            continue
        instruction = _normalize_instruction(_user_message_text(row))
        if instruction:
            return instruction
    return ""


def _last_user_index(lines: list[dict]) -> int:
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].get("role") == "user":
            return i
    return -1


def extract_latest_assistant_reply(lines: list[dict]) -> str:
    start = _last_user_index(lines)
    if start < 0:
        return ""
    parts = []
    for row in lines[start + 1 :]:
        if row.get("role") != "assistant":
            continue
        for block in row.get("message", {}).get("content", []):
            if block.get("type") != "text":
                continue
            text = block.get("text", "").strip()
            if not text or text == "[REDACTED]":
                continue
            parts.append(text)
    return "\n\n".join(parts)


REPLY_MAX_STORE = 8192


def reply_fields(lines: list[dict]) -> dict:
    full = extract_latest_assistant_reply(lines)
    if not full:
        return {"last_reply": None, "last_reply_preview": None}
    capped = full[:REPLY_MAX_STORE]
    preview = capped[:500] + ("..." if len(capped) > 500 else "")
    return {"last_reply": capped, "last_reply_preview": preview}


def last_tool_from_lines(lines: list[dict]) -> str | None:
    for row in reversed(lines):
        content = row.get("message", {}).get("content", [])
        for block in reversed(content):
            if block.get("type") == "tool_use":
                return block.get("name")
    return None


def awaiting_tool_after_last_user(lines: list[dict]) -> bool:
    start = _last_user_index(lines)
    if start < 0:
        return False
    saw_assistant = False
    for row in lines[start + 1 :]:
        if row.get("role") != "assistant":
            continue
        saw_assistant = True
        content = row.get("message", {}).get("content", [])
        if content and content[-1].get("type") == "text":
            return False
    return saw_assistant


PENDING_TOOL_STALE_S = 90
LONG_SHELL_STALE_S = 1800


def _last_tool_use(lines: list[dict]) -> dict | None:
    if not lines:
        return None
    last = lines[-1]
    if last.get("role") != "assistant":
        return None
    content = last.get("message", {}).get("content", [])
    if not content or content[-1].get("type") != "tool_use":
        return None
    return content[-1]


def is_long_running_shell(lines: list[dict]) -> bool:
    block = _last_tool_use(lines)
    if not block:
        return False
    if block.get("name") not in ("Shell", "Await"):
        return False
    wait_ms = block.get("input", {}).get("block_until_ms") or 0
    return wait_ms >= 60_000


def transcript_is_interrupted(
    lines: list[dict],
    *,
    transcript_mtime: float | None = None,
    now: float | None = None,
    stuck_after_s: int = 90,
) -> bool:
    if not lines or transcript_mtime is None or now is None:
        return False
    if now - transcript_mtime <= stuck_after_s:
        return False
    return awaiting_tool_after_last_user(lines)


def transcript_has_pending_tool(
    lines: list[dict],
    *,
    transcript_mtime: float | None = None,
    now: float | None = None,
) -> bool:
    if not _last_tool_use(lines):
        return False
    if not awaiting_tool_after_last_user(lines):
        return False
    if transcript_mtime is not None and now is not None:
        stale_s = LONG_SHELL_STALE_S if is_long_running_shell(lines) else PENDING_TOOL_STALE_S
        if now - transcript_mtime > stale_s:
            return False
    return True


def scan_transcripts() -> list[dict]:
    results = []
    for path in discover_transcripts():
        agent_id = path.stem
        lines = parse_lines(path)
        task = extract_latest_user_task(lines)
        preview = task[:200] + ("..." if len(task) > 200 else "")
        mtime = path.stat().st_mtime
        results.append(
            {
                "session_id": agent_id,
                "workspace_slug": workspace_slug_from_path(path),
                "transcript_path": str(path),
                "current_instruction": task,
                "task_preview": preview,
                "last_tool": last_tool_from_lines(lines),
                "transcript_mtime": mtime,
                "pending_tool": transcript_has_pending_tool(
                    lines, transcript_mtime=mtime, now=time.time()
                ),
                "lines": lines,
                **reply_fields(lines),
            }
        )
    return results
