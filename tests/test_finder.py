from __future__ import annotations

import json
from pathlib import Path

import pytest

from calendar_slot_finder_skill.finder import (
    CalendarInputError,
    find_candidate_slots,
    parse_calendar,
)

FIXTURES = Path(__file__).resolve().parents[1] / "examples"


def test_parse_calendar_reads_attendee_and_events() -> None:
    parsed = parse_calendar(FIXTURES / "alex.ics")
    assert parsed.attendee == "Alex"
    assert len(parsed.busy) == 2
    assert parsed.busy[0].start.isoformat() == "2026-06-02T09:00:00+00:00"


def test_find_candidate_slots_happy_path() -> None:
    report = find_candidate_slots(
        [FIXTURES / "alex.ics", FIXTURES / "blair.ics"],
        window_start="2026-06-02T09:00:00Z",
        window_end="2026-06-02T13:00:00Z",
        duration_minutes=30,
        slot_increment_minutes=30,
        max_results=5,
    )
    assert report["summary"]["slots_found"] == 3
    starts = [slot["start"] for slot in report["slots"]]
    assert starts == [
        "2026-06-02T10:00:00Z",
        "2026-06-02T12:00:00Z",
        "2026-06-02T12:30:00Z",
    ]


def test_find_candidate_slots_all_day_busy_yields_no_slots() -> None:
    report = find_candidate_slots(
        [FIXTURES / "full_day_busy.ics"],
        window_start="2026-06-02T09:00:00Z",
        window_end="2026-06-02T17:00:00Z",
        duration_minutes=30,
    )
    assert report["summary"]["slots_found"] == 0
    assert report["slots"] == []


def test_find_candidate_slots_emits_rrule_warning() -> None:
    report = find_candidate_slots(
        [FIXTURES / "blair.ics"],
        window_start="2026-06-02T09:00:00Z",
        window_end="2026-06-02T13:00:00Z",
        duration_minutes=30,
    )
    assert any("RRULE detected and ignored" in warning for warning in report["warnings"])


def test_invalid_event_raises_structured_error() -> None:
    with pytest.raises(CalendarInputError) as exc_info:
        parse_calendar(FIXTURES / "invalid_missing_dtend.ics")
    assert exc_info.value.code == "invalid_event"


def test_invalid_window_order_raises_structured_error() -> None:
    with pytest.raises(CalendarInputError) as exc_info:
        find_candidate_slots(
            [FIXTURES / "alex.ics"],
            window_start="2026-06-02T13:00:00Z",
            window_end="2026-06-02T09:00:00Z",
            duration_minutes=30,
        )
    assert exc_info.value.to_dict()["error"]["field"] == "window_end"


def test_json_is_serializable() -> None:
    report = find_candidate_slots(
        [FIXTURES / "alex.ics"],
        window_start="2026-06-02T09:00:00Z",
        window_end="2026-06-02T12:00:00Z",
        duration_minutes=30,
    )
    payload = json.dumps(report)
    assert '"ok": true' in payload
