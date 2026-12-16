"""CLI entry point for the Pomodoro TUI app."""

import argparse
import sys
from collections.abc import Sequence
from typing import Final

from pomodoro.timer import TimerConfig
from pomodoro.ui import PomodoroApp

_DEFAULT_CONFIG: Final[TimerConfig] = TimerConfig()


def _positive_int(value: str) -> int:
    """Parse ``value`` as a strictly positive integer for ``argparse``.

    Args:
        value: Raw command-line argument string.

    Returns:
        Parsed positive integer.

    Raises:
        argparse.ArgumentTypeError: If ``value`` is not an integer > 0.
    """
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    """Build and configure the command-line argument parser.

    Returns:
        Configured ``argparse.ArgumentParser`` instance.
    """
    parser = argparse.ArgumentParser(
        description=(
            "A terminal Pomodoro timer with live local clock and current weather."
        ),
    )
    parser.add_argument(
        "-w",
        "--work",
        type=_positive_int,
        default=_DEFAULT_CONFIG.focus_minutes,
        help=(
            "Focus session duration in minutes "
            f"(default: {_DEFAULT_CONFIG.focus_minutes})"
        ),
    )
    parser.add_argument(
        "-s",
        "--short-break",
        type=_positive_int,
        default=_DEFAULT_CONFIG.short_break_minutes,
        help=(
            "Short break duration in minutes "
            f"(default: {_DEFAULT_CONFIG.short_break_minutes})"
        ),
    )
    parser.add_argument(
        "-l",
        "--long-break",
        type=_positive_int,
        default=_DEFAULT_CONFIG.long_break_minutes,
        help=(
            "Long break duration in minutes "
            f"(default: {_DEFAULT_CONFIG.long_break_minutes})"
        ),
    )
    parser.add_argument(
        "--sessions",
        type=_positive_int,
        default=_DEFAULT_CONFIG.sessions_before_long_break,
        help=(
            "Focus sessions before a long break "
            f"(default: {_DEFAULT_CONFIG.sessions_before_long_break})"
        ),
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


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments and launch the Pomodoro TUI application.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]`` when ``None``.

    Returns:
        Process exit status code (``0`` on normal exit).
    """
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
