"""Pomodoro timer state machine."""

from dataclasses import dataclass
from enum import Enum
import time
from typing import Callable


class TimerMode(Enum):
    FOCUS = "focus"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"

    @property
    def label(self) -> str:
        if self is TimerMode.FOCUS:
            return "FOCUS"
        if self is TimerMode.SHORT_BREAK:
            return "SHORT BREAK"
        return "LONG BREAK"


@dataclass(frozen=True)
class TimerConfig:
    focus_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    sessions_before_long_break: int = 4

    def duration_seconds(self, mode: TimerMode) -> int:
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
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config or TimerConfig()
        self._clock = clock
        self.mode: TimerMode = TimerMode.FOCUS
        self.running: bool = False
        self.completed_focus_sessions: int = 0
        self.total_seconds: float = float(self.config.duration_seconds(self.mode))
        self._remaining_seconds: float = self.total_seconds
        self._last_tick: float | None = None
        self.last_completed_mode: TimerMode | None = None

    @property
    def remaining_seconds(self) -> float:
        return max(0.0, self._remaining_seconds)

    @property
    def display_seconds(self) -> int:
        """Whole seconds to display, rounded up while running so 00:00 means done."""
        rem = self.remaining_seconds
        if rem <= 0.0:
            return 0
        whole = int(rem)
        if rem - whole > 1e-9:
            return whole + 1
        return whole

    @property
    def progress(self) -> float:
        """Completion ratio in [0.0, 1.0]."""
        if self.total_seconds <= 0:
            return 1.0
        elapsed = self.total_seconds - self.remaining_seconds
        return min(1.0, max(0.0, elapsed / self.total_seconds))

    @property
    def cycle_position(self) -> int:
        """Completed focus sessions within the current long-break cycle."""
        cycle_len = max(1, self.config.sessions_before_long_break)
        return self.completed_focus_sessions % cycle_len

    def start(self) -> None:
        if self.running:
            return
        if self._remaining_seconds <= 0:
            self.reset()
        self.running = True
        self._last_tick = self._clock()
        self.last_completed_mode = None

    def pause(self) -> None:
        if not self.running:
            return
        self.tick()
        self.running = False
        self._last_tick = None

    def toggle(self) -> None:
        if self.running:
            self.pause()
        else:
            self.start()

    def reset(self) -> None:
        self.running = False
        self._last_tick = None
        self.total_seconds = float(self.config.duration_seconds(self.mode))
        self._remaining_seconds = self.total_seconds
        self.last_completed_mode = None

    def set_mode(self, mode: TimerMode) -> None:
        self.mode = mode
        self.reset()

    def adjust_minutes(self, delta_minutes: int) -> None:
        """Add or subtract minutes from the current session."""
        if self.running:
            self.tick()
        delta_sec = delta_minutes * 60.0
        new_rem = max(60.0, self._remaining_seconds + delta_sec)
        self._remaining_seconds = new_rem
        if new_rem > self.total_seconds:
            self.total_seconds = new_rem

    def next_mode(self, count_completed: bool = False) -> TimerMode:
        """Advance to the next mode in the Pomodoro cycle."""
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
        """Skip the current session without incrementing completed focus count."""
        return self.next_mode(count_completed=False)

    def tick(self) -> bool:
        """Advance the timer if running. Returns True if a session just completed."""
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
        secs = self.display_seconds
        minutes, seconds = divmod(secs, 60)
        return f"{minutes:02d}:{seconds:02d}"
