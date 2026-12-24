# Validation

## Commands Run

```bash
python -m pip install -e .
python -m pytest -q
python -m ruff check src tests
PYTHONPATH=src python -m calendar_slot_finder_skill find \
  examples/alex.ics \
  examples/blair.ics \
  --window-start 2026-06-02T09:00:00Z \
  --window-end 2026-06-02T13:00:00Z \
  --duration-minutes 30 \
  --slot-increment-minutes 30 \
  --max-results 5 \
  --output-json examples/generated_report.json \
  --output-md examples/generated_report.md
PYTHONPATH=src python -m calendar_slot_finder_skill find \
  examples/invalid_missing_dtend.ics \
  --window-start 2026-06-02T09:00:00Z \
  --window-end 2026-06-02T13:00:00Z \
  --duration-minutes 30
```

## Inputs Used

- `examples/alex.ics`: synthetic calendar with two busy windows.
- `examples/blair.ics`: synthetic calendar with two busy windows and one ignored `RRULE` example.
- `examples/invalid_missing_dtend.ics`: malformed fixture used to validate error handling.

## Output Produced

### Test And Lint Results

- `python -m pytest -q` produced `9 passed in 0.31s`.
- `python -m ruff check src tests` produced `All checks passed!`.

### Successful Slot Search

The successful CLI run wrote:

- `examples/generated_report.json`
- `examples/generated_report.md`

The JSON summary reported:

- `calendars_processed: 2`
- `slots_found: 3`

The returned slot starts were:

- `2026-06-02T10:00:00Z`
- `2026-06-02T12:00:00Z`
- `2026-06-02T12:30:00Z`

The warnings list included an `RRULE detected and ignored for v1` message for `blair.ics`.

### Invalid Input Handling

The malformed calendar run exited with code `2` and returned structured JSON on stderr with:

- `error.code: invalid_event`
- message explaining that the `VEVENT` was missing `DTSTART` or `DTEND`

## Why This Demonstrates Correct Behavior

- The happy-path fixtures have overlapping free time only at the three reported windows, so the computed slots match the expected free/busy intersection.
- The emitted warning proves unsupported recurring-event syntax is detected and surfaced instead of silently misrepresented as supported behavior.
- The invalid fixture shows the CLI fails safely with a machine-readable error contract instead of producing partial or misleading slot suggestions.
- Passing tests and lint confirm the parser, slot finder, and CLI surface are working consistently from a clean checkout.
