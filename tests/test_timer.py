"""Unit tests for the Pomodoro timer state machine."""

import unittest

from pomodoro.timer import PomodoroTimer, TimerConfig, TimerMode


class FakeClock:
    """Deterministic monotonic clock double for timer unit tests."""

    def __init__(self, now: float = 0.0) -> None:
        """Initialize the fake clock at ``now`` seconds."""
        self.now: float = now

    def __call__(self) -> float:
        """Return the current fake timestamp in seconds."""
        return self.now

    def advance(self, seconds: float) -> None:
        """Advance the fake clock by ``seconds`` seconds."""
        self.now += seconds


class PomodoroTimerTests(unittest.TestCase):
    """Test cases for ``PomodoroTimer`` state transitions and formatting."""

    def test_initial_state(self) -> None:
        """Verify initial focus mode, paused state, and zero progress."""
        clock = FakeClock()
        timer = PomodoroTimer(TimerConfig(focus_minutes=25), clock=clock)
        self.assertEqual(timer.mode, TimerMode.FOCUS)
        self.assertFalse(timer.running)
        self.assertEqual(timer.formatted_remaining(), "25:00")
        self.assertAlmostEqual(timer.progress, 0.0)

    def test_countdown_and_pause(self) -> None:
        """Verify countdown rounding, pause freeze, and toggle resume."""
        clock = FakeClock(100.0)
        timer = PomodoroTimer(TimerConfig(focus_minutes=1), clock=clock)
        timer.start()
        clock.advance(10.2)
        self.assertFalse(timer.tick())
        self.assertEqual(timer.formatted_remaining(), "00:50")

        timer.pause()
        clock.advance(30.0)
        self.assertFalse(timer.tick())
        self.assertEqual(timer.formatted_remaining(), "00:50")

        timer.toggle()
        self.assertTrue(timer.running)

    def test_cycle_transitions_to_long_break(self) -> None:
        """Verify focus completions transition to short and long breaks."""
        clock = FakeClock(0.0)
        cfg = TimerConfig(
            focus_minutes=1,
            short_break_minutes=1,
            long_break_minutes=2,
            sessions_before_long_break=2,
        )
        timer = PomodoroTimer(cfg, clock=clock)

        # Complete focus #1 -> short break
        timer.start()
        clock.advance(60.0)
        self.assertTrue(timer.tick())
        self.assertEqual(timer.completed_focus_sessions, 1)
        self.assertEqual(timer.mode, TimerMode.SHORT_BREAK)
        self.assertEqual(timer.last_completed_mode, TimerMode.FOCUS)
        self.assertFalse(timer.running)

        # Complete short break -> focus
        timer.start()
        clock.advance(60.0)
        self.assertTrue(timer.tick())
        self.assertEqual(timer.mode, TimerMode.FOCUS)
        self.assertEqual(timer.completed_focus_sessions, 1)

        # Complete focus #2 -> long break
        timer.start()
        clock.advance(60.0)
        self.assertTrue(timer.tick())
        self.assertEqual(timer.completed_focus_sessions, 2)
        self.assertEqual(timer.mode, TimerMode.LONG_BREAK)
        self.assertEqual(timer.formatted_remaining(), "02:00")

    def test_skip_does_not_increment_completed_sessions(self) -> None:
        """Verify skipping a focus session does not count as completed."""
        timer = PomodoroTimer(TimerConfig(focus_minutes=25), clock=FakeClock())
        next_mode = timer.skip()
        self.assertEqual(next_mode, TimerMode.SHORT_BREAK)
        self.assertEqual(timer.completed_focus_sessions, 0)

    def test_adjust_minutes_clamps_to_one_minute(self) -> None:
        """Verify minute adjustments clamp remaining time to at least 1 minute."""
        timer = PomodoroTimer(TimerConfig(focus_minutes=2), clock=FakeClock())
        timer.adjust_minutes(3)
        self.assertEqual(timer.formatted_remaining(), "05:00")
        timer.adjust_minutes(-10)
        self.assertEqual(timer.formatted_remaining(), "01:00")


if __name__ == "__main__":
    unittest.main()
