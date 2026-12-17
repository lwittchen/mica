"""Unit tests for the CLI argument parser."""

import pytest

from pomodoro.cli import build_parser


def test_defaults() -> None:
    """Verify default argument values when no flags are provided."""
    args = build_parser().parse_args([])
    assert args.work == 25
    assert args.short_break == 5
    assert args.long_break == 15
    assert args.sessions == 4
    assert args.location == ""
    assert args.units == "c"
    assert args.no_bell is False


def test_custom_flags() -> None:
    """Verify custom CLI flags override defaults as expected."""
    args = build_parser().parse_args(
        [
            "-w",
            "50",
            "-s",
            "10",
            "-l",
            "20",
            "--sessions",
            "3",
            "--location",
            "Berlin",
            "-u",
            "f",
            "--no-bell",
        ]
    )
    assert args.work == 50
    assert args.short_break == 10
    assert args.long_break == 20
    assert args.sessions == 3
    assert args.location == "Berlin"
    assert args.units == "f"
    assert args.no_bell is True


@pytest.mark.parametrize(
    "flag", ["--work", "--short-break", "--long-break", "--sessions"]
)
@pytest.mark.parametrize("bad_value", ["0", "-5"])
def test_non_positive_integers_rejected(
    flag: str,
    bad_value: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify zero and negative values are rejected for duration flags."""
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args([flag, bad_value])
    assert "must be a positive integer" in capsys.readouterr().err
