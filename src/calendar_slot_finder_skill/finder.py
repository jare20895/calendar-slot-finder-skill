from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Iterable


class CalendarInputError(ValueError):
    """Raised when the calendar file or CLI input is invalid."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "invalid_input",
        field: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.field = field

    def to_dict(self) -> dict[str, object]:
        return {
            "error": {
                "code": self.code,
                "message": str(self),
                "field": self.field,
            }
        }


@dataclass(frozen=True)
class BusyInterval:
    start: datetime
    end: datetime


@dataclass(frozen=True)
class ParsedCalendar:
    path: str
    attendee: str
    busy: tuple[BusyInterval, ...]
    warnings: tuple[str, ...]


def _parse_iso_datetime(value: str, *, field: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise CalendarInputError(
            f"Field '{field}' must be an ISO 8601 datetime.",
            code="invalid_datetime",
            field=field,
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _unfold_lines(content: str) -> list[str]:
    unfolded: list[str] = []
    for raw_line in content.splitlines():
        line = raw_line.rstrip("\r")
        if line.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    return unfolded


def _split_property(line: str) -> tuple[str, str, dict[str, str]]:
    if ":" not in line:
        raise CalendarInputError(
            f"Malformed calendar line without ':' separator: {line!r}",
            code="malformed_ics",
        )
    left, value = line.split(":", 1)
    segments = left.split(";")
    name = segments[0].upper()
    params: dict[str, str] = {}
    for segment in segments[1:]:
        if "=" in segment:
            key, param_value = segment.split("=", 1)
            params[key.upper()] = param_value
    return name, value.strip(), params


def _parse_ics_datetime(value: str, params: dict[str, str]) -> datetime:
    if params.get("VALUE", "").upper() == "DATE":
        parsed_date = datetime.strptime(value, "%Y%m%d").date()
        return datetime.combine(parsed_date, time.min, tzinfo=UTC)

    if value.endswith("Z"):
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)

    try:
        naive = datetime.strptime(value, "%Y%m%dT%H%M%S")
    except ValueError as exc:
        raise CalendarInputError(
            f"Unsupported ICS datetime value: {value!r}",
            code="unsupported_datetime",
        ) from exc
    return naive.replace(tzinfo=UTC)


def parse_calendar(path: str | Path) -> ParsedCalendar:
    file_path = Path(path)
    if not file_path.exists():
        raise CalendarInputError(
            f"Calendar file not found: {file_path}",
            code="missing_input",
            field="calendar",
        )

    content = file_path.read_text(encoding="utf-8")
    lines = _unfold_lines(content)
    busy: list[BusyInterval] = []
    warnings: list[str] = []
    attendee = file_path.stem
    current_event: dict[str, tuple[str, dict[str, str]]] | None = None

    for line in lines:
        if not line:
            continue
        if line == "BEGIN:VEVENT":
            current_event = {}
            continue
        if line == "END:VEVENT":
            if current_event is None:
                continue
            if "DTSTART" not in current_event or "DTEND" not in current_event:
                raise CalendarInputError(
                    f"VEVENT in {file_path.name} is missing DTSTART or DTEND.",
                    code="invalid_event",
                )
            start_raw, start_params = current_event["DTSTART"]
            end_raw, end_params = current_event["DTEND"]
            start = _parse_ics_datetime(start_raw, start_params)
            end = _parse_ics_datetime(end_raw, end_params)
            if end <= start:
                raise CalendarInputError(
                    f"VEVENT in {file_path.name} has DTEND earlier than DTSTART.",
                    code="invalid_event",
                )
            busy.append(BusyInterval(start=start, end=end))
            current_event = None
            continue

        if current_event is None:
            if line.upper().startswith("X-WR-CALNAME:"):
                attendee = line.split(":", 1)[1].strip() or attendee
            continue

        name, value, params = _split_property(line)
        if name == "RRULE":
            warnings.append(f"{file_path.name}: RRULE detected and ignored for v1.")
            continue
        if name in {"DTSTART", "DTEND"}:
            current_event[name] = (value, params)

    busy.sort(key=lambda item: item.start)
    return ParsedCalendar(
        path=str(file_path),
        attendee=attendee,
        busy=tuple(busy),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def _merge_intervals(intervals: Iterable[BusyInterval]) -> list[BusyInterval]:
    ordered = sorted(intervals, key=lambda item: item.start)
    merged: list[BusyInterval] = []
    for interval in ordered:
        if not merged or interval.start > merged[-1].end:
            merged.append(interval)
            continue
        merged[-1] = BusyInterval(start=merged[-1].start, end=max(merged[-1].end, interval.end))
    return merged


def _clip_to_window(
    interval: BusyInterval,
    window_start: datetime,
    window_end: datetime,
) -> BusyInterval | None:
    start = max(interval.start, window_start)
    end = min(interval.end, window_end)
    if end <= start:
        return None
    return BusyInterval(start=start, end=end)


def _subtract_busy(
    window_start: datetime,
    window_end: datetime,
    busy: Iterable[BusyInterval],
) -> list[BusyInterval]:
    free: list[BusyInterval] = []
    cursor = window_start
    for interval in _merge_intervals(busy):
        clipped = _clip_to_window(interval, window_start, window_end)
        if clipped is None:
            continue
        if clipped.start > cursor:
            free.append(BusyInterval(start=cursor, end=clipped.start))
        cursor = max(cursor, clipped.end)
    if cursor < window_end:
        free.append(BusyInterval(start=cursor, end=window_end))
    return free


def _intersect_free(
    left: Iterable[BusyInterval],
    right: Iterable[BusyInterval],
) -> list[BusyInterval]:
    left_list = list(left)
    right_list = list(right)
    intersections: list[BusyInterval] = []
    i = 0
    j = 0
    while i < len(left_list) and j < len(right_list):
        start = max(left_list[i].start, right_list[j].start)
        end = min(left_list[i].end, right_list[j].end)
        if start < end:
            intersections.append(BusyInterval(start=start, end=end))
        if left_list[i].end <= right_list[j].end:
            i += 1
        else:
            j += 1
    return intersections


def _expand_slots(
    free_intervals: Iterable[BusyInterval],
    *,
    duration: timedelta,
    increment: timedelta,
    max_results: int | None,
) -> list[BusyInterval]:
    slots: list[BusyInterval] = []
    for interval in free_intervals:
        cursor = interval.start
        while cursor + duration <= interval.end:
            slots.append(BusyInterval(start=cursor, end=cursor + duration))
            if max_results is not None and len(slots) >= max_results:
                return slots
            cursor += increment
    return slots


def _serialize_interval(interval: BusyInterval) -> dict[str, object]:
    duration_minutes = int((interval.end - interval.start).total_seconds() // 60)
    return {
        "start": interval.start.isoformat().replace("+00:00", "Z"),
        "end": interval.end.isoformat().replace("+00:00", "Z"),
        "duration_minutes": duration_minutes,
    }


def render_markdown(report: dict[str, object]) -> str:
    lines = [
        "# Calendar Slot Report",
        "",
        f"- Window: {report['window']['start']} to {report['window']['end']}",
        f"- Attendees: {', '.join(report['attendees'])}",
        f"- Slots found: {len(report['slots'])}",
        "",
    ]
    warnings = report["warnings"]
    if warnings:
        lines.append("## Warnings")
        lines.append("")
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    lines.append("## Candidate Slots")
    lines.append("")
    if report["slots"]:
        for slot in report["slots"]:
            lines.append(
                f"- {slot['start']} to {slot['end']} ({slot['duration_minutes']} minutes)"
            )
    else:
        lines.append("- No shared slots satisfied the requested duration.")
    lines.append("")
    lines.append("Safe boundary: local `.ics` files only; no hosted calendar integration.")
    return "\n".join(lines)


def find_candidate_slots(
    calendar_paths: Iterable[str | Path],
    *,
    window_start: str,
    window_end: str,
    duration_minutes: int,
    slot_increment_minutes: int = 30,
    max_results: int | None = None,
) -> dict[str, object]:
    paths = [str(Path(path)) for path in calendar_paths]
    if not paths:
        raise CalendarInputError("At least one calendar file is required.", field="calendar")
    if duration_minutes <= 0:
        raise CalendarInputError(
            "Field 'duration_minutes' must be greater than zero.",
            code="invalid_duration",
            field="duration_minutes",
        )
    if slot_increment_minutes <= 0:
        raise CalendarInputError(
            "Field 'slot_increment_minutes' must be greater than zero.",
            code="invalid_increment",
            field="slot_increment_minutes",
        )
    if max_results is not None and max_results <= 0:
        raise CalendarInputError(
            "Field 'max_results' must be greater than zero when provided.",
            code="invalid_max_results",
            field="max_results",
        )

    search_start = _parse_iso_datetime(window_start, field="window_start")
    search_end = _parse_iso_datetime(window_end, field="window_end")
    if search_end <= search_start:
        raise CalendarInputError(
            "Field 'window_end' must be later than 'window_start'.",
            code="invalid_window",
            field="window_end",
        )

    calendars = [parse_calendar(path) for path in paths]
    shared_free = [BusyInterval(start=search_start, end=search_end)]
    for calendar in calendars:
        attendee_free = _subtract_busy(search_start, search_end, calendar.busy)
        shared_free = _intersect_free(shared_free, attendee_free)

    duration = timedelta(minutes=duration_minutes)
    increment = timedelta(minutes=slot_increment_minutes)
    slots = _expand_slots(
        shared_free,
        duration=duration,
        increment=increment,
        max_results=max_results,
    )

    warnings: list[str] = []
    for calendar in calendars:
        warnings.extend(calendar.warnings)

    return {
        "ok": True,
        "summary": {
            "calendars_processed": len(calendars),
            "slots_found": len(slots),
        },
        "window": {
            "start": search_start.isoformat().replace("+00:00", "Z"),
            "end": search_end.isoformat().replace("+00:00", "Z"),
        },
        "parameters": {
            "duration_minutes": duration_minutes,
            "slot_increment_minutes": slot_increment_minutes,
            "max_results": max_results,
        },
        "attendees": [calendar.attendee for calendar in calendars],
        "slots": [_serialize_interval(slot) for slot in slots],
        "warnings": warnings,
    }
