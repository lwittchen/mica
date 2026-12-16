"""CLI entry point for the Pomodoro TUI app."""

import argparse
import sys

from pomodoro.timer import TimerConfig
from pomodoro.ui import PomodoroApp


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="A terminal Pomodoro timer with live local clock and current weather.",
    )
    parser.add_argument(
        "-w",
        "--work",
        type=_positive_int,
        default=25,
        help="Focus session duration in minutes (default: 25)",
    )
    parser.add_argument(
        "-s",
        "--short-break",
        type=_positive_int,
        default=5,
        help="Short break duration in minutes (default: 5)",
    )
    parser.add_argument(
        "-l",
        "--long-break",
        type=_positive_int,
        default=15,
        help="Long break duration in minutes (default: 15)",
    )
    parser.add_argument(
        "--sessions",
        type=_positive_int,
        default=4,
        help="Focus sessions before a long break (default: 4)",
    )
    parser.add_argument(
        "--location",
        type=str,
        default="",
        help="City/location for weather (leave empty for IP auto-detection)",
    )
    parser.add_argument(
        "-u",
        "--units",
        choices=("c", "f"),
        default="c",
        help="Temperature units: 'c' for Celsius or 'f' for Fahrenheit (default: c)",
    )
    parser.add_argument(
        "--no-bell",
        action="store_true",
        help="Disable terminal bell when a session finishes",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = TimerConfig(
        focus_minutes=args.work,
        short_break_minutes=args.short_break,
        long_break_minutes=args.long_break,
        sessions_before_long_break=args.sessions,
    )
    app = PomodoroApp(
        config=config,
        location=args.location,
        use_fahrenheit=(args.units == "f"),
        bell=not args.no_bell,
    )
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
