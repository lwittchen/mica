"""Unit tests for the CLI argument parser."""

import io
import unittest
from contextlib import redirect_stderr

from pomodoro.cli import build_parser


class CliParserTests(unittest.TestCase):
    """Test cases for ``pomodoro.cli.build_parser``."""

    def test_defaults(self) -> None:
        """Verify default argument values when no flags are provided."""
        args = build_parser().parse_args([])
        self.assertEqual(args.work, 25)
        self.assertEqual(args.short_break, 5)
        self.assertEqual(args.long_break, 15)
        self.assertEqual(args.sessions, 4)
        self.assertEqual(args.location, "")
        self.assertEqual(args.units, "c")
        self.assertFalse(args.no_bell)

    def test_custom_flags(self) -> None:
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
        self.assertEqual(args.work, 50)
        self.assertEqual(args.short_break, 10)
        self.assertEqual(args.long_break, 20)
        self.assertEqual(args.sessions, 3)
        self.assertEqual(args.location, "Berlin")
        self.assertEqual(args.units, "f")
        self.assertTrue(args.no_bell)

    def test_non_positive_integers_rejected(self) -> None:
        """Verify zero and negative values are rejected for duration flags."""
        parser = build_parser()
        for flag in ("--work", "--short-break", "--long-break", "--sessions"):
            for bad_value in ("0", "-5"):
                with self.subTest(flag=flag, value=bad_value):
                    with redirect_stderr(io.StringIO()):
                        with self.assertRaises(SystemExit):
                            parser.parse_args([flag, bad_value])


if __name__ == "__main__":
    unittest.main()
