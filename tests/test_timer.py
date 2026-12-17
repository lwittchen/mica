"""Unit tests for the Pomodoro timer state machine."""

import pytest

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


@pytest.fixture
def clock() -> FakeClock:
    """Return a deterministic fake clock starting at zero."""
    return FakeClock()


def test_initial_state(clock: FakeClock) -> None:
    """Verify initial focus mode, paused state, and zero progress."""
    timer = PomodoroTimer(TimerConfig(focus_minutes=25), clock=clock)
    assert timer.mode is TimerMode.FOCUS
    assert timer.running is False
    assert timer.formatted_remaining() == "25:00"
    assert timer.progress == pytest.approx(0.0)


def test_countdown_and_pause(clock: FakeClock) -> None:
    """Verify countdown rounding, pause freeze, and toggle resume."""
    clock.now = 100.0
    timer = PomodoroTimer(TimerConfig(focus_minutes=1), clock=clock)
    timer.start()
    clock.advance(10.2)
    assert timer.tick() is False
    assert timer.formatted_remaining() == "00:50"

    timer.pause()
    clock.advance(30.0)
    assert timer.tick() is False
    assert timer.formatted_remaining() == "00:50"

    timer.toggle()
    assert timer.running is True


def test_cycle_transitions_to_long_break(clock: FakeClock) -> None:
    """Verify focus completions transition to short and long breaks."""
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
    assert timer.tick() is True
    assert timer.completed_focus_sessions == 1
    assert timer.mode is TimerMode.SHORT_BREAK
    assert timer.last_completed_mode is TimerMode.FOCUS
    assert timer.running is False

    # Complete short break -> focus
    timer.start()
    clock.advance(60.0)
    assert timer.tick() is True
    assert timer.mode is TimerMode.FOCUS
    assert timer.completed_focus_sessions == 1

    # Complete focus #2 -> long break
    timer.start()
    clock.advance(60.0)
    assert timer.tick() is True
    assert timer.completed_focus_sessions == 2
    assert timer.mode is TimerMode.LONG_BREAK
    assert timer.formatted_remaining() == "02:00"


def test_skip_does_not_increment_completed_sessions(clock: FakeClock) -> None:
    """Verify skipping a focus session does not count as completed."""
    timer = PomodoroTimer(TimerConfig(focus_minutes=25), clock=clock)
    next_mode = timer.skip()
    assert next_mode is TimerMode.SHORT_BREAK
    assert timer.completed_focus_sessions == 0


def test_adjust_minutes_clamps_to_one_minute(clock: FakeClock) -> None:
    """Verify minute adjustments clamp remaining time to at least 1 minute."""
    timer = PomodoroTimer(TimerConfig(focus_minutes=2), clock=clock)
    timer.adjust_minutes(3)
    assert timer.formatted_remaining() == "05:00"
    timer.adjust_minutes(-10)
    assert timer.formatted_remaining() == "01:00"
