from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .finder import CalendarInputError, find_candidate_slots, render_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="calendar-slot-finder-skill",
        description="Suggest candidate meeting windows from local .ics files.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    find_parser = subparsers.add_parser("find", help="Compute shared candidate meeting slots.")
    find_parser.add_argument("calendar", nargs="+", help="One or more local .ics files.")
    find_parser.add_argument("--window-start", required=True, help="ISO 8601 search-window start.")
    find_parser.add_argument("--window-end", required=True, help="ISO 8601 search-window end.")
    find_parser.add_argument("--duration-minutes", required=True, type=int, help="Meeting length.")
    find_parser.add_argument(
        "--slot-increment-minutes",
        type=int,
        default=30,
        help="Increment for candidate slot generation.",
    )
    find_parser.add_argument("--max-results", type=int, default=None, help="Optional slot limit.")
    find_parser.add_argument("--output-json", type=Path, default=None, help="Write JSON report.")
    find_parser.add_argument("--output-md", type=Path, default=None, help="Write Markdown report.")
    return parser


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        report = find_candidate_slots(
            args.calendar,
            window_start=args.window_start,
            window_end=args.window_end,
            duration_minutes=args.duration_minutes,
            slot_increment_minutes=args.slot_increment_minutes,
            max_results=args.max_results,
        )
    except CalendarInputError as exc:
        json.dump(exc.to_dict(), sys.stderr, indent=2)
        sys.stderr.write("\n")
        return 2

    if args.output_json is not None:
        _write_text(args.output_json, json.dumps(report, indent=2) + "\n")

    markdown = render_markdown(report)
    if args.output_md is not None:
        _write_text(args.output_md, markdown + "\n")

    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
