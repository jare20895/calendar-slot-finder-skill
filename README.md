# calendar-slot-finder-skill

`calendar-slot-finder-skill` is a local-first Python CLI that reads one or more `.ics` calendar files, converts `VEVENT` entries into busy intervals, and proposes shared candidate meeting slots inside a requested time window.

Safe boundary: local calendar files only. The tool does not connect to Google Calendar, Microsoft 365, CalDAV, or any hosted scheduler.

## What It Does

- Parses local `.ics` files into busy intervals.
- Supports UTC timestamps, floating timestamps, and all-day events.
- Intersects availability across multiple attendee calendars.
- Produces structured JSON for agents and Markdown for human review.
- Emits warnings for detectable unsupported constructs such as `RRULE`.

## Non-Goals

- No live calendar API integration or credential handling.
- No recurring-event expansion in v1.
- No automatic meeting booking or invite creation.
- No hidden runtime services or hosted backends.

## Install

```bash
python -m pip install -e .
```

## Usage

```bash
calendar-slot-finder-skill find \
  examples/alex.ics \
  examples/blair.ics \
  --window-start 2026-06-02T09:00:00Z \
  --window-end 2026-06-02T13:00:00Z \
  --duration-minutes 30 \
  --slot-increment-minutes 30 \
  --max-results 5 \
  --output-json examples/generated_report.json \
  --output-md examples/generated_report.md
```

## Input Contract

- One or more local `.ics` files.
- Required search window:
  - `--window-start`
  - `--window-end`
- Required slot length:
  - `--duration-minutes`
- Optional controls:
  - `--slot-increment-minutes`
  - `--max-results`
  - `--output-json`
  - `--output-md`

Accepted search-window timestamps are ISO 8601 datetimes such as `2026-06-02T09:00:00Z` or `2026-06-02T09:00:00+00:00`.

## Output Contract

The JSON report contains:

- `ok`
- `summary`
- `window`
- `parameters`
- `attendees`
- `slots`
- `warnings`

Each slot includes:

- `start`
- `end`
- `duration_minutes`

The Markdown report includes a summary table, warnings, and a slot list.

## Exit Codes

- `0`: success, at least one slot found or no slot found but parsing completed
- `2`: invalid CLI arguments or malformed `.ics` input

## Supported Calendar Features In V1

- `VEVENT`
- `DTSTART`
- `DTEND`
- all-day `VALUE=DATE`

Unsupported but detected features are reported as warnings:

- `RRULE`

## Example Fixtures

- [examples/alex.ics](examples/alex.ics)
- [examples/blair.ics](examples/blair.ics)
- [examples/full_day_busy.ics](examples/full_day_busy.ics)
- [examples/invalid_missing_dtend.ics](examples/invalid_missing_dtend.ics)

## Validation

Executed validation evidence is recorded in [validation.md](validation.md).
