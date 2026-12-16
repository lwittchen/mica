"""Unit tests for the Pomodoro timer state machine."""

import unittest

from pomodoro.timer import PomodoroTimer, TimerConfig, TimerMode


class FakeClock:
    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class PomodoroTimerTests(unittest.TestCase):
    def test_initial_state(self) -> None:
        clock = FakeClock()
        timer = PomodoroTimer(TimerConfig(focus_minutes=25), clock=clock)
        self.assertEqual(timer.mode, TimerMode.FOCUS)
        self.assertFalse(timer.running)
        self.assertEqual(timer.formatted_remaining(), "25:00")
        self.assertAlmostEqual(timer.progress, 0.0)

    def test_countdown_and_pause(self) -> None:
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
        timer = PomodoroTimer(TimerConfig(focus_minutes=25), clock=FakeClock())
        next_mode = timer.skip()
        self.assertEqual(next_mode, TimerMode.SHORT_BREAK)
        self.assertEqual(timer.completed_focus_sessions, 0)

    def test_adjust_minutes_clamps_to_one_minute(self) -> None:
        timer = PomodoroTimer(TimerConfig(focus_minutes=2), clock=FakeClock())
        timer.adjust_minutes(3)
        self.assertEqual(timer.formatted_remaining(), "05:00")
        timer.adjust_minutes(-10)
        self.assertEqual(timer.formatted_remaining(), "01:00")


if __name__ == "__main__":
    unittest.main()
