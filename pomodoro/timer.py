"""Pomodoro timer state machine."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Final

type Clock = Callable[[], float]

_EPSILON: Final[float] = 1e-9
_MIN_SESSION_SECONDS: Final[float] = 60.0


class TimerMode(Enum):
    """Supported session modes in a Pomodoro cycle."""

    FOCUS = "focus"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"

    @property
    def label(self) -> str:
        """Return the human-readable uppercase label for this mode."""
        if self is TimerMode.FOCUS:
            return "FOCUS"
        if self is TimerMode.SHORT_BREAK:
            return "SHORT BREAK"
        return "LONG BREAK"


@dataclass(frozen=True)
class TimerConfig:
    """Configuration for Pomodoro session durations and cycle length.

    Attributes:
        focus_minutes: Duration of a focus session in minutes.
        short_break_minutes: Duration of a short break in minutes.
        long_break_minutes: Duration of a long break in minutes.
        sessions_before_long_break: Focus sessions completed before a long break.
    """

    focus_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    sessions_before_long_break: int = 4

    def duration_seconds(self, mode: TimerMode) -> int:
        """Return the configured duration in seconds for the given mode."""
        if mode is TimerMode.FOCUS:
            return max(1, self.focus_minutes) * 60
        if mode is TimerMode.SHORT_BREAK:
            return max(1, self.short_break_minutes) * 60
        return max(1, self.long_break_minutes) * 60


class PomodoroTimer:
    """Monotonic-clock-based Pomodoro timer."""

    def __init__(
        self,
        config: TimerConfig | None = None,
        clock: Clock = time.monotonic,
    ) -> None:
        """Initialize the timer in the paused focus state.

        Args:
            config: Session durations and cycle settings. Uses defaults if omitted.
            clock: Callable returning monotonic elapsed seconds.
        """
        self.config: TimerConfig = config or TimerConfig()
        self._clock: Clock = clock
        self.mode: TimerMode = TimerMode.FOCUS
        self.running: bool = False
        self.completed_focus_sessions: int = 0
        self.total_seconds: float = float(self.config.duration_seconds(self.mode))
        self._remaining_seconds: float = self.total_seconds
        self._last_tick: float | None = None
        self.last_completed_mode: TimerMode | None = None

    @property
    def remaining_seconds(self) -> float:
        """Return remaining seconds in the current session, clamped at zero."""
        return max(0.0, self._remaining_seconds)

    @property
    def display_seconds(self) -> int:
        """Return whole seconds to display, rounded up so 00:00 means done."""
        rem = self.remaining_seconds
        if rem <= 0.0:
            return 0
        whole = int(rem)
        if rem - whole > _EPSILON:
            return whole + 1
        return whole

    @property
    def progress(self) -> float:
        """Return completion ratio in ``[0.0, 1.0]``."""
        if self.total_seconds <= 0:
            return 1.0
        elapsed = self.total_seconds - self.remaining_seconds
        return min(1.0, max(0.0, elapsed / self.total_seconds))

    @property
    def cycle_position(self) -> int:
        """Return completed focus sessions within the current long-break cycle."""
        cycle_len = max(1, self.config.sessions_before_long_break)
        return self.completed_focus_sessions % cycle_len

    def start(self) -> None:
        """Start or resume the countdown from its remaining duration."""
        if self.running:
            return
        if self._remaining_seconds <= 0:
            self.reset()
        self.running = True
        self._last_tick = self._clock()
        self.last_completed_mode = None

    def pause(self) -> None:
        """Pause the countdown after recording any elapsed time."""
        if not self.running:
            return
        self.tick()
        self.running = False
        self._last_tick = None

    def toggle(self) -> None:
        """Toggle the timer between running and paused."""
        if self.running:
            self.pause()
        else:
            self.start()

    def reset(self) -> None:
        """Stop the timer and restore the full duration for the current mode."""
        self.running = False
        self._last_tick = None
        self.total_seconds = float(self.config.duration_seconds(self.mode))
        self._remaining_seconds = self.total_seconds
        self.last_completed_mode = None

    def set_mode(self, mode: TimerMode) -> None:
        """Switch to ``mode`` and reset the countdown.

        Args:
            mode: Target Pomodoro session mode.
        """
        self.mode = mode
        self.reset()

    def adjust_minutes(self, delta_minutes: int) -> None:
        """Add or subtract whole minutes from the current session.

        Args:
            delta_minutes: Signed minute offset to apply, clamped to 1 minute.
        """
        if self.running:
            self.tick()
        delta_sec = delta_minutes * 60.0
        new_rem = max(_MIN_SESSION_SECONDS, self._remaining_seconds + delta_sec)
        self._remaining_seconds = new_rem
        if new_rem > self.total_seconds:
            self.total_seconds = new_rem

    def next_mode(self, count_completed: bool = False) -> TimerMode:
        """Advance to the next mode in the Pomodoro cycle.

        Args:
            count_completed: Whether to count a finished focus session toward
                long-break progression.

        Returns:
            The newly activated ``TimerMode``.
        """
        prev_mode = self.mode
        if prev_mode is TimerMode.FOCUS:
            if count_completed:
                self.completed_focus_sessions += 1
                cycle_len = max(1, self.config.sessions_before_long_break)
                if self.completed_focus_sessions % cycle_len == 0:
                    target = TimerMode.LONG_BREAK
                else:
                    target = TimerMode.SHORT_BREAK
            else:
                target = TimerMode.SHORT_BREAK
        else:
            target = TimerMode.FOCUS

        self.set_mode(target)
        return target

    def skip(self) -> TimerMode:
        """Skip the current session without incrementing completed focus count.

        Returns:
            The newly activated ``TimerMode``.
        """
        return self.next_mode(count_completed=False)

    def tick(self) -> bool:
        """Advance the timer using the monotonic clock.

        Returns:
            ``True`` if a running session just completed and transitioned to the
            next mode, ``False`` otherwise.
        """
        if not self.running:
            return False

        now = self._clock()
        if self._last_tick is None:
            self._last_tick = now
            return False

        elapsed = max(0.0, now - self._last_tick)
        self._last_tick = now
        self._remaining_seconds -= elapsed

        if self._remaining_seconds <= 0.0:
            finished_mode = self.mode
            self._remaining_seconds = 0.0
            self.running = False
            self._last_tick = None
            self.next_mode(count_completed=(finished_mode is TimerMode.FOCUS))
            self.last_completed_mode = finished_mode
            return True

        return False

    def formatted_remaining(self) -> str:
        """Format the remaining time as ``MM:SS``."""
        secs = self.display_seconds
        minutes, seconds = divmod(secs, 60)
        return f"{minutes:02d}:{seconds:02d}"
