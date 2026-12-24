from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_DIR / "examples"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_DIR / "src")
    return subprocess.run(
        [sys.executable, "-m", "calendar_slot_finder_skill", *args],
        cwd=PROJECT_DIR,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def test_cli_writes_json_and_markdown(tmp_path: Path) -> None:
    json_path = tmp_path / "report.json"
    md_path = tmp_path / "report.md"
    result = run_cli(
        "find",
        str(FIXTURES / "alex.ics"),
        str(FIXTURES / "blair.ics"),
        "--window-start",
        "2026-06-02T09:00:00Z",
        "--window-end",
        "2026-06-02T13:00:00Z",
        "--duration-minutes",
        "30",
        "--slot-increment-minutes",
        "30",
        "--output-json",
        str(json_path),
        "--output-md",
        str(md_path),
    )
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["summary"]["slots_found"] == 3
    assert json_path.exists()
    assert md_path.exists()
    assert "Candidate Slots" in md_path.read_text(encoding="utf-8")


def test_cli_returns_structured_error_for_invalid_calendar() -> None:
    result = run_cli(
        "find",
        str(FIXTURES / "invalid_missing_dtend.ics"),
        "--window-start",
        "2026-06-02T09:00:00Z",
        "--window-end",
        "2026-06-02T13:00:00Z",
        "--duration-minutes",
        "30",
    )
    assert result.returncode == 2
    payload = json.loads(result.stderr)
    assert payload["error"]["code"] == "invalid_event"
