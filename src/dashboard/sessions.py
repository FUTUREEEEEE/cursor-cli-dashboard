import hashlib
import json
import sqlite3
from pathlib import Path

CHATS_ROOT = Path.home() / ".cursor/chats"

_name_index: dict[str, str] = {}


def _md5_path(path: str) -> str:
    return hashlib.md5(path.encode()).hexdigest()


def chats_hash_for_slug(workspace_slug: str) -> str | None:
    candidates = [
        f"/{workspace_slug}",
        workspace_slug,
        str(Path.home() / workspace_slug),
    ]
    for path in candidates:
        h = _md5_path(path)
        if (CHATS_ROOT / h).is_dir():
            return h
    return None


def chats_hash_for_root(workspace_root: str) -> str | None:
    h = _md5_path(workspace_root)
    if (CHATS_ROOT / h).is_dir():
        return h
    return None


def _decode_meta_value(raw: str) -> dict:
    if raw.startswith("{"):
        return json.loads(raw)
    return json.loads(bytes.fromhex(raw).decode())


def _session_db_paths(agent_id: str, workspace_slug: str | None = None) -> list[Path]:
    paths = []
    if workspace_slug:
        h = chats_hash_for_slug(workspace_slug)
        if h:
            p = CHATS_ROOT / h / agent_id / "store.db"
            if p.exists():
                paths.append(p)
    for p in CHATS_ROOT.glob(f"*/{agent_id}/store.db"):
        if p not in paths:
            paths.append(p)
    return paths


def read_session_meta(agent_id: str, workspace_slug: str | None = None) -> dict:
    for db_path in _session_db_paths(agent_id, workspace_slug):
        row = sqlite3.connect(db_path).execute(
            "SELECT value FROM meta WHERE key='0'"
        ).fetchone()
        if not row:
            continue
        data = _decode_meta_value(row[0])
        return {
            "name": data.get("name"),
            "mode": data.get("mode"),
            "agentId": data.get("agentId"),
        }
    return {}


def read_session_name(agent_id: str, workspace_slug: str | None = None) -> str | None:
    if agent_id in _name_index:
        return _name_index[agent_id]

    for db_path in _session_db_paths(agent_id, workspace_slug):
        row = sqlite3.connect(db_path).execute(
            "SELECT value FROM meta WHERE key='0'"
        ).fetchone()
        if not row:
            continue
        data = _decode_meta_value(row[0])
        name = data.get("name")
        if name:
            _name_index[agent_id] = name
            return name
    return None


def build_name_index() -> dict[str, str]:
    global _name_index
    for db_path in CHATS_ROOT.glob("*/*/store.db"):
        agent_id = db_path.parent.name
        if agent_id in _name_index:
            continue
        row = sqlite3.connect(db_path).execute(
            "SELECT value FROM meta WHERE key='0'"
        ).fetchone()
        if not row:
            continue
        data = _decode_meta_value(row[0])
        name = data.get("name")
        if name:
            _name_index[agent_id] = name
    return dict(_name_index)
