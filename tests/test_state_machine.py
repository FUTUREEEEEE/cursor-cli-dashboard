import json
import time
from datetime import datetime, timezone
from pathlib import Path

from dashboard.state_machine import infer_status
from dashboard.store import apply_status, normalize_status

FIXTURES = Path(__file__).parent / "fixtures" / "status_cases.json"


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def test_status_cases_from_fixtures():
    cases = json.loads(FIXTURES.read_text(encoding="utf-8"))
    for case in cases:
        got = infer_status(case["record"], case.get("scanned"), now=case["now"])
        assert got == case["expect"], f"{case['name']}: got {got}, want {case['expect']}"


def test_toolemu_pending_shell():
    now = 2000.0
    record = {"session_id": "fa75885a-044f-4faf-af35-380f38f176e5", "events": []}
    scanned = {
        "transcript_mtime": now - 40,
        "pending_tool": True,
        "lines": [
            {"role": "user", "message": {"content": [{"type": "text", "text": "run"}]}},
            {"role": "assistant", "message": {"content": [{"type": "tool_use", "name": "Shell"}]}},
        ],
    }
    assert infer_status(record, scanned, now=now) == "working"


def test_safetybench_stopped():
    now = 2000.0
    record = {"session_id": "1a55b92d-a784-49ca-83f9-16754329f071", "events": []}
    scanned = {
        "transcript_mtime": now - 200,
        "pending_tool": False,
        "lines": [
            {"role": "user", "message": {"content": [{"type": "text", "text": "汇报进度"}]}},
            {"role": "assistant", "message": {"content": [{"type": "tool_use", "name": "Shell"}]}},
        ],
    }
    assert infer_status(record, scanned, now=now) == "stopped"


def test_post_tool_use_hook_does_not_keep_working():
    now = 2000.0
    record = {
        "session_id": "x",
        "events": [{"ts": _iso(now - 30), "type": "postToolUse"}],
    }
    scanned = {
        "transcript_mtime": now - 200,
        "pending_tool": False,
        "lines": [
            {"role": "user", "message": {"content": [{"type": "text", "text": "q"}]}},
            {"role": "assistant", "message": {"content": [{"type": "tool_use", "name": "Shell"}]}},
        ],
    }
    assert infer_status(record, scanned, now=now) == "stopped"


def test_last_stop_forces_stopped():
    now = 2000.0
    record = {"session_id": "y", "last_stop_status": "completed", "events": []}
    scanned = {
        "transcript_mtime": now - 10,
        "pending_tool": True,
        "lines": [],
    }
    assert infer_status(record, scanned, now=now) == "stopped"


def test_apply_status_keeps_timer_when_unchanged():
    record = {"status": "working", "status_updated_at": _iso(1000.0)}
    apply_status(record, "working")
    assert record["status_updated_at"] == _iso(1000.0)


def test_apply_status_resets_timer_on_change():
    record = {"status": "stopped", "status_updated_at": _iso(1000.0)}
    before = time.time()
    apply_status(record, "working")
    ts = datetime.fromisoformat(record["status_updated_at"].replace("Z", "+00:00")).timestamp()
    assert ts >= before
    assert record["status"] == "working"


def test_normalize_legacy_generating():
    assert normalize_status("generating") == "working"
    assert normalize_status("not_running") == "stopped"


def test_recent_hook_working():
    now = 2000.0
    record = {"session_id": "b", "events": [{"ts": _iso(now - 30), "type": "preToolUse"}]}
    scanned = {"transcript_mtime": now - 2000, "pending_tool": False, "lines": []}
    assert infer_status(record, scanned, now=now) == "working"


def test_recent_hook_stop():
    now = 2000.0
    record = {"session_id": "c", "events": [{"ts": _iso(now - 30), "type": "stop"}]}
    scanned = {"transcript_mtime": now - 100, "pending_tool": False, "lines": []}
    assert infer_status(record, scanned, now=now) == "stopped"


def test_explicit_reconnecting_event():
    now = 2000.0
    record = {"session_id": "d", "events": [{"ts": _iso(now - 30), "type": "reconnecting"}]}
    scanned = {"transcript_mtime": now - 2000, "pending_tool": False, "lines": []}
    assert infer_status(record, scanned, now=now) == "reconnecting"


def test_long_shell_pending_still_working():
    now = 5000.0
    record = {"session_id": "fa75885a-044f-4faf-af35-380f38f176e5", "events": []}
    scanned = {
        "transcript_mtime": now - 400,
        "pending_tool": True,
        "lines": [
            {"role": "user", "message": {"content": [{"type": "text", "text": "run"}]}},
            {
                "role": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "name": "Shell",
                            "input": {"block_until_ms": 120000},
                        }
                    ]
                },
            },
        ],
    }
    assert infer_status(record, scanned, now=now) == "working"


def test_safetybench_fixture_snapshot():
    lines = json.loads(
        (Path(__file__).parent / "fixtures" / "safetybench_stuck_lines.json").read_text(
            encoding="utf-8"
        )
    )
    now = 2000.0
    record = {"session_id": "1a55b92d-a784-49ca-83f9-16754329f071", "events": []}
    scanned = {
        "transcript_mtime": now - 200,
        "pending_tool": False,
        "lines": lines,
    }
    assert infer_status(record, scanned, now=now) == "stopped"
