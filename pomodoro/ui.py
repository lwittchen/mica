"""Curses TUI for the Pomodoro app with live clock and weather."""

import curses
import locale
from datetime import datetime, timedelta
from typing import Final

from pomodoro.timer import PomodoroTimer, TimerConfig, TimerMode
from pomodoro.weather import WeatherService, WeatherState

BIG_DIGITS: Final[dict[str, tuple[str, ...]]] = {
    "0": (
        " ███ ",
        "█   █",
        "█   █",
        "█   █",
        " ███ ",
    ),
    "1": (
        "  █  ",
        " ██  ",
        "  █  ",
        "  █  ",
        " ███ ",
    ),
    "2": (
        " ███ ",
        "█   █",
        "  ██ ",
        " █   ",
        "█████",
    ),
    "3": (
        "████ ",
        "    █",
        " ███ ",
        "    █",
        "████ ",
    ),
    "4": (
        "█   █",
        "█   █",
        "█████",
        "    █",
        "    █",
    ),
    "5": (
        "█████",
        "█    ",
        "████ ",
        "    █",
        "████ ",
    ),
    "6": (
        " ███ ",
        "█    ",
        "████ ",
        "█   █",
        " ███ ",
    ),
    "7": (
        "█████",
        "   █ ",
        "  █  ",
        " █   ",
        " █   ",
    ),
    "8": (
        " ███ ",
        "█   █",
        " ███ ",
        "█   █",
        " ███ ",
    ),
    "9": (
        " ███ ",
        "█   █",
        " ████",
        "    █",
        " ███ ",
    ),
    ":": (
        "   ",
        " █ ",
        "   ",
        " █ ",
        "   ",
    ),
}

MIN_WIDTH: Final[int] = 54
MIN_HEIGHT: Final[int] = 20
CARD_MAX_WIDTH: Final[int] = 74
CARD_HEIGHT: Final[int] = 20
POLL_TIMEOUT_MS: Final[int] = 100
MAX_LOCATION_LENGTH: Final[int] = 40

COLOR_FOCUS: Final[int] = 1
COLOR_SHORT_BREAK: Final[int] = 2
COLOR_LONG_BREAK: Final[int] = 3
COLOR_CLOCK: Final[int] = 4
COLOR_WEATHER: Final[int] = 5
COLOR_BORDER: Final[int] = 6
COLOR_BANNER: Final[int] = 7


def render_big_text(text: str) -> list[str]:
    """Render digits and colons into 5 lines of Unicode block art.

    Args:
        text: String of digits and colons (e.g. ``"25:00"``).

    Returns:
        Five equal-height text rows representing the rendered glyphs.
    """
    rows = ["" for _ in range(5)]
    for idx, ch in enumerate(text):
        glyph = BIG_DIGITS.get(ch, BIG_DIGITS["0"])
        sep = " " if idx > 0 else ""
        for row_idx in range(5):
            rows[row_idx] += sep + glyph[row_idx]
    return rows


def render_progress_bar(progress: float, width: int) -> str:
    """Render a Unicode progress bar for a ratio in ``[0.0, 1.0]``.

    Args:
        progress: Completion ratio clamped to ``[0.0, 1.0]``.
        width: Total character width of the bar.

    Returns:
        String of ``width`` block characters.
    """
    clamped = min(1.0, max(0.0, progress))
    filled = int(round(clamped * width))
    return ("█" * filled) + ("░" * (width - filled))


def truncate_text(text: str, max_len: int) -> str:
    """Truncate ``text`` to at most ``max_len`` characters with an ellipsis.

    Args:
        text: Input string to truncate.
        max_len: Maximum allowed length.

    Returns:
        Truncated string fitting within ``max_len`` characters.
    """
    if max_len <= 0:
        return ""
    if len(text) <= max_len:
        return text
    if max_len == 1:
        return "…"
    return text[: max_len - 1] + "…"


class PomodoroApp:
    """Interactive curses TUI combining Pomodoro timer, clock, and weather."""

    def __init__(
        self,
        config: TimerConfig | None = None,
        location: str = "",
        use_fahrenheit: bool = False,
        bell: bool = True,
        weather_service: WeatherService | None = None,
    ) -> None:
        """Initialize the TUI application state.

        Args:
            config: Timer durations and cycle settings. Uses defaults if omitted.
            location: Initial city/location query, or empty for auto-detection.
            use_fahrenheit: Display weather in °F and mph when ``True``.
            bell: Ring the terminal bell when a session finishes.
            weather_service: Optional custom ``WeatherService`` instance.
        """
        self.timer: PomodoroTimer = PomodoroTimer(config=config)
        self.weather: WeatherService = weather_service or WeatherService(
            location=location
        )
        self.use_fahrenheit: bool = use_fahrenheit
        self.bell: bool = bell
        self._has_colors: bool = False
        self._editing_location: bool = False
        self._location_buffer: str = location
        self._flash_message: str | None = None
        self._flash_until: datetime | None = None

    def run(self) -> None:
        """Start the background weather service and run the curses event loop."""
        locale.setlocale(locale.LC_ALL, "")
        self.weather.start()
        try:
            curses.wrapper(self._main_loop)
        except KeyboardInterrupt:
            pass
        finally:
            self.weather.stop()

    @staticmethod
    def _set_cursor_visibility(visible: int) -> None:
        """Set curses cursor visibility, ignoring unsupported-terminal errors."""
        try:
            curses.curs_set(visible)
        except curses.error:
            pass

    def _init_colors(self) -> None:
        """Initialize terminal color pairs if the terminal supports color."""
        if not curses.has_colors():
            self._has_colors = False
            return
        curses.start_color()
        try:
            curses.use_default_colors()
            bg = -1
        except curses.error:
            bg = curses.COLOR_BLACK

        curses.init_pair(COLOR_FOCUS, curses.COLOR_RED, bg)
        curses.init_pair(COLOR_SHORT_BREAK, curses.COLOR_GREEN, bg)
        curses.init_pair(COLOR_LONG_BREAK, curses.COLOR_CYAN, bg)
        curses.init_pair(COLOR_CLOCK, curses.COLOR_YELLOW, bg)
        curses.init_pair(COLOR_WEATHER, curses.COLOR_CYAN, bg)
        curses.init_pair(COLOR_BORDER, curses.COLOR_WHITE, bg)
        curses.init_pair(COLOR_BANNER, curses.COLOR_MAGENTA, bg)
        self._has_colors = True

    def _color(self, pair_id: int, extra: int = 0) -> int:
        """Return curses attributes combining ``pair_id`` with ``extra`` flags."""
        if self._has_colors:
            return curses.color_pair(pair_id) | extra
        return extra

    def _mode_color_pair(self, mode: TimerMode) -> int:
        """Return the color pair ID associated with ``mode``."""
        if mode is TimerMode.FOCUS:
            return COLOR_FOCUS
        if mode is TimerMode.SHORT_BREAK:
            return COLOR_SHORT_BREAK
        return COLOR_LONG_BREAK

    def _set_flash(self, message: str, seconds: float = 4.0) -> None:
        """Display a temporary status banner message for ``seconds`` seconds."""
        self._flash_message = message
        self._flash_until = datetime.now() + timedelta(seconds=seconds)

    def _main_loop(self, stdscr: curses.window) -> None:
        """Run the curses tick, render, and keyboard-input loop."""
        self._init_colors()
        self._set_cursor_visibility(0)
        stdscr.nodelay(False)
        stdscr.timeout(POLL_TIMEOUT_MS)
        stdscr.keypad(True)

        while True:
            completed = self.timer.tick()
            if completed:
                if self.bell:
                    try:
                        curses.beep()
                    except curses.error:
                        pass
                finished = self.timer.last_completed_mode
                finished_name = finished.label if finished else "SESSION"
                self._set_flash(
                    f"✓ {finished_name} complete! Next: {self.timer.mode.label}",
                    seconds=10.0,
                )

            if self._flash_until and datetime.now() >= self._flash_until:
                self._flash_message = None
                self._flash_until = None

            self._draw(stdscr)

            key = stdscr.getch()
            if key == -1:
                continue
            if not self._handle_key(key):
                break

    def _handle_key(self, key: int) -> bool:
        """Process a keypress.

        Args:
            key: Key code returned by ``stdscr.getch()``.

        Returns:
            ``False`` when the application should exit, ``True`` otherwise.
        """
        if self._editing_location:
            return self._handle_location_input(key)

        if key in (ord("q"), ord("Q"), 3):  # q or Ctrl-C
            return False
        if key == ord(" "):
            self.timer.toggle()
        elif key in (ord("r"), ord("R")):
            self.timer.reset()
            self._set_flash("Timer reset", seconds=2.0)
        elif key in (ord("n"), ord("N"), ord("s"), ord("S")):
            new_mode = self.timer.skip()
            self._set_flash(f"Switched to {new_mode.label}", seconds=2.5)
        elif key == ord("1"):
            self.timer.set_mode(TimerMode.FOCUS)
        elif key == ord("2"):
            self.timer.set_mode(TimerMode.SHORT_BREAK)
        elif key == ord("3"):
            self.timer.set_mode(TimerMode.LONG_BREAK)
        elif key in (ord("+"), ord("=")):
            self.timer.adjust_minutes(1)
        elif key in (ord("-"), ord("_")):
            self.timer.adjust_minutes(-1)
        elif key in (ord("w"), ord("W")):
            self.weather.refresh_now()
            self._set_flash("Refreshing weather...", seconds=2.0)
        elif key in (ord("u"), ord("U")):
            self.use_fahrenheit = not self.use_fahrenheit
            unit = "°F" if self.use_fahrenheit else "°C"
            self._set_flash(f"Temperature units: {unit}", seconds=2.0)
        elif key in (ord("l"), ord("L")):
            self._editing_location = True
            self._location_buffer = self.weather.get_state().location_query
            self._set_cursor_visibility(1)
        return True

    def _handle_location_input(self, key: int) -> bool:
        """Process a keypress while editing the weather location inline.

        Args:
            key: Key code returned by ``stdscr.getch()``.

        Returns:
            Always ``True`` so the main loop stays active.
        """
        if key == 27:  # Esc
            self._editing_location = False
            self._set_cursor_visibility(0)
            return True
        if key in (10, 13, curses.KEY_ENTER):
            self._editing_location = False
            self._set_cursor_visibility(0)
            query = self._location_buffer.strip()
            self.weather.set_location(query)
            label = query if query else "auto-detect"
            self._set_flash(f"Weather location set to: {label}", seconds=3.0)
            return True
        if key in (curses.KEY_BACKSPACE, 127, 8):
            self._location_buffer = self._location_buffer[:-1]
            return True
        if 32 <= key <= 126 and len(self._location_buffer) < MAX_LOCATION_LENGTH:
            self._location_buffer += chr(key)
        return True

    def _safe_addstr(
        self,
        win: curses.window,
        y: int,
        x: int,
        text: str,
        attr: int = 0,
    ) -> None:
        """Write ``text`` at ``(y, x)``, clipping to window bounds safely."""
        max_y, max_x = win.getmaxyx()
        if y < 0 or y >= max_y or x >= max_x:
            return
        if x < 0:
            text = text[-x:]
            x = 0
        available = max_x - x
        if available <= 0:
            return
        clipped = text[:available]
        try:
            win.addstr(y, x, clipped, attr)
        except curses.error:
            pass

    def _draw_box_line(
        self,
        win: curses.window,
        y: int,
        x: int,
        width: int,
        left: str,
        fill: str,
        right: str,
        attr: int,
    ) -> None:
        """Draw a horizontal card border or divider line."""
        line = left + (fill * (width - 2)) + right
        self._safe_addstr(win, y, x, line, attr)

    def _draw_frame_row(
        self,
        win: curses.window,
        y: int,
        x: int,
        width: int,
        border_attr: int,
    ) -> None:
        """Draw left and right vertical borders for one row of the card."""
        self._safe_addstr(win, y, x, "│", border_attr)
        self._safe_addstr(win, y, x + width - 1, "│", border_attr)

    def _draw(self, stdscr: curses.window) -> None:
        """Render the complete TUI card onto ``stdscr``."""
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()

        if max_x < MIN_WIDTH or max_y < MIN_HEIGHT:
            msg = (
                f"Terminal too small ({max_x}x{max_y}). "
                f"Need >= {MIN_WIDTH}x{MIN_HEIGHT}."
            )
            self._safe_addstr(
                stdscr,
                max_y // 2,
                max(0, (max_x - len(msg)) // 2),
                truncate_text(msg, max_x),
                curses.A_BOLD,
            )
            stdscr.refresh()
            return

        card_w = min(CARD_MAX_WIDTH, max(MIN_WIDTH, max_x - 4))
        card_h = CARD_HEIGHT
        start_x = (max_x - card_w) // 2
        start_y = (max_y - card_h) // 2
        inner_w = card_w - 4  # 1 border + 1 padding on each side
        inner_x = start_x + 2

        border_attr = self._color(COLOR_BORDER, curses.A_DIM)
        mode_pair = self._mode_color_pair(self.timer.mode)
        mode_attr = self._color(mode_pair, curses.A_BOLD)

        # Outer box & dividers
        self._draw_box_line(
            stdscr, start_y, start_x, card_w, "╭", "─", "╮", border_attr
        )
        for row in range(1, card_h - 1):
            self._draw_frame_row(stdscr, start_y + row, start_x, card_w, border_attr)
        self._draw_box_line(
            stdscr, start_y + 2, start_x, card_w, "├", "─", "┤", border_attr
        )
        self._draw_box_line(
            stdscr, start_y + 4, start_x, card_w, "├", "─", "┤", border_attr
        )
        self._draw_box_line(
            stdscr, start_y + card_h - 4, start_x, card_w, "├", "─", "┤", border_attr
        )
        self._draw_box_line(
            stdscr, start_y + card_h - 1, start_x, card_w, "╰", "─", "╯", border_attr
        )

        # Row 1: Title + Live Local Date & Time
        now = datetime.now()
        title = "● POMODORO"
        date_str = now.strftime("%a, %b %d %Y")
        time_str = now.strftime("%H:%M:%S")
        clock_block = f"{date_str}  {time_str}"

        self._safe_addstr(stdscr, start_y + 1, inner_x, title, mode_attr)
        clock_x = inner_x + inner_w - len(clock_block)
        if clock_x > inner_x + len(title) + 1:
            self._safe_addstr(
                stdscr,
                start_y + 1,
                clock_x,
                date_str + "  ",
                curses.A_DIM,
            )
            self._safe_addstr(
                stdscr,
                start_y + 1,
                clock_x + len(date_str) + 2,
                time_str,
                self._color(COLOR_CLOCK, curses.A_BOLD),
            )
        else:
            self._safe_addstr(
                stdscr,
                start_y + 1,
                inner_x + inner_w - len(time_str),
                time_str,
                self._color(COLOR_CLOCK, curses.A_BOLD),
            )

        # Row 3: Weather Bar
        self._draw_weather_row(
            stdscr, start_y + 3, inner_x, inner_w, self.weather.get_state()
        )

        # Row 5: Mode selector tabs
        self._draw_mode_tabs(stdscr, start_y + 5, inner_x, inner_w)

        # Rows 7..11: Big timer digits
        big_lines = render_big_text(self.timer.formatted_remaining())
        for idx, line in enumerate(big_lines):
            tx = inner_x + max(0, (inner_w - len(line)) // 2)
            self._safe_addstr(stdscr, start_y + 7 + idx, tx, line, mode_attr)

        # Row 13: Progress bar
        bar_w = min(34, inner_w - 8)
        pct = int(round(self.timer.progress * 100))
        bar_text = f"{render_progress_bar(self.timer.progress, bar_w)} {pct:3d}%"
        bx = inner_x + max(0, (inner_w - len(bar_text)) // 2)
        self._safe_addstr(stdscr, start_y + 13, bx, bar_text, self._color(mode_pair))

        # Row 14: Status / Flash Banner
        self._draw_status_row(stdscr, start_y + 14, inner_x, inner_w, now)

        # Row 15: Cycle dots & completed count
        cycle_len = max(1, self.timer.config.sessions_before_long_break)
        done_in_cycle = self.timer.cycle_position
        if (
            self.timer.mode is TimerMode.LONG_BREAK
            and self.timer.completed_focus_sessions > 0
            and done_in_cycle == 0
        ):
            filled_dots = cycle_len
        else:
            filled_dots = done_in_cycle
        dots = " ".join("●" if i < filled_dots else "○" for i in range(cycle_len))
        total_done = self.timer.completed_focus_sessions
        noun = "session" if total_done == 1 else "sessions"
        cycle_text = f"{dots}   ·   {total_done} focus {noun} done"
        cx = inner_x + max(0, (inner_w - len(cycle_text)) // 2)
        self._safe_addstr(
            stdscr,
            start_y + 15,
            cx,
            truncate_text(cycle_text, inner_w),
            curses.A_DIM,
        )

        # Rows 16..17: Footer or Location Input
        self._draw_footer(stdscr, start_y + card_h - 3, inner_x, inner_w)

        stdscr.refresh()

    def _draw_weather_row(
        self,
        stdscr: curses.window,
        y: int,
        x: int,
        width: int,
        state: WeatherState,
    ) -> None:
        """Render the current weather summary, loading state, or error message."""
        if state.data is not None:
            summary = state.data.format_summary(use_fahrenheit=self.use_fahrenheit)
            stamp = (
                "updating..."
                if state.loading
                else state.data.updated_at.strftime("%H:%M")
            )
            max_summary = width - len(stamp) - 2
            left_text = truncate_text(summary, max_summary)
            self._safe_addstr(
                stdscr, y, x, left_text, self._color(COLOR_WEATHER, curses.A_BOLD)
            )
            self._safe_addstr(
                stdscr, y, x + width - len(stamp), stamp, curses.A_DIM
            )
        elif state.loading:
            loc_hint = f" ({state.location_query})" if state.location_query else ""
            text = truncate_text(f"Weather: Fetching{loc_hint}...", width)
            self._safe_addstr(stdscr, y, x, text, self._color(COLOR_WEATHER))
        else:
            err = state.error or "Unavailable"
            text = truncate_text(f"Weather: {err}  [w: retry]", width)
            self._safe_addstr(stdscr, y, x, text, curses.A_DIM)

    def _draw_mode_tabs(
        self,
        stdscr: curses.window,
        y: int,
        x: int,
        width: int,
    ) -> None:
        """Render the centered Pomodoro mode selector tabs."""
        tabs = [
            (TimerMode.FOCUS, "[1] FOCUS"),
            (TimerMode.SHORT_BREAK, "[2] SHORT BREAK"),
            (TimerMode.LONG_BREAK, "[3] LONG BREAK"),
        ]
        sep = "   "
        total_len = sum(len(lbl) for _, lbl in tabs) + len(sep) * (len(tabs) - 1)
        cursor_x = x + max(0, (width - total_len) // 2)
        for idx, (mode, label) in enumerate(tabs):
            if idx > 0:
                self._safe_addstr(stdscr, y, cursor_x, sep, curses.A_DIM)
                cursor_x += len(sep)
            if mode is self.timer.mode:
                attr = self._color(
                    self._mode_color_pair(mode),
                    curses.A_BOLD | curses.A_UNDERLINE,
                )
            else:
                attr = curses.A_DIM
            self._safe_addstr(stdscr, y, cursor_x, label, attr)
            cursor_x += len(label)

    def _draw_status_row(
        self,
        stdscr: curses.window,
        y: int,
        x: int,
        width: int,
        now: datetime,
    ) -> None:
        """Render either the active flash banner or current timer status line."""
        if self._flash_message:
            text = truncate_text(self._flash_message, width)
            sx = x + max(0, (width - len(text)) // 2)
            self._safe_addstr(
                stdscr, y, sx, text, self._color(COLOR_BANNER, curses.A_BOLD)
            )
            return

        if self.timer.running:
            finish_time = now + timedelta(seconds=self.timer.remaining_seconds)
            text = f"▸ RUNNING  ·  Ends at {finish_time.strftime('%H:%M:%S')}"
            attr = self._color(self._mode_color_pair(self.timer.mode), curses.A_BOLD)
        elif self.timer.remaining_seconds < self.timer.total_seconds - 0.5:
            text = "❚❚ PAUSED  ·  Press Space to resume"
            attr = self._color(COLOR_CLOCK, curses.A_BOLD)
        else:
            text = f"● READY ({self.timer.mode.label})  ·  Press Space to start"
            attr = curses.A_BOLD

        clipped = truncate_text(text, width)
        sx = x + max(0, (width - len(clipped)) // 2)
        self._safe_addstr(stdscr, y, sx, clipped, attr)

    def _draw_footer(
        self,
        stdscr: curses.window,
        y: int,
        x: int,
        width: int,
    ) -> None:
        """Render either the inline location prompt or keybinding help rows."""
        if self._editing_location:
            prompt = "Location (blank = auto): "
            line1 = truncate_text(prompt + self._location_buffer, width)
            line2 = truncate_text("[Enter] Apply   [Esc] Cancel", width)
            self._safe_addstr(
                stdscr, y, x, line1, self._color(COLOR_WEATHER, curses.A_BOLD)
            )
            self._safe_addstr(stdscr, y + 1, x, line2, curses.A_DIM)
            cursor_x = min(x + len(line1), x + width - 1)
            try:
                stdscr.move(y, cursor_x)
            except curses.error:
                pass
            return

        row1 = "[Space] Start/Pause  [r] Reset  [n] Skip  [1-3] Mode"
        row2 = "[+/-] ±1m  [w] Weather  [l] Location  [u] °C/°F  [q] Quit"
        r1 = truncate_text(row1, width)
        r2 = truncate_text(row2, width)
        self._safe_addstr(
            stdscr, y, x + max(0, (width - len(r1)) // 2), r1, curses.A_DIM
        )
        self._safe_addstr(
            stdscr, y + 1, x + max(0, (width - len(r2)) // 2), r2, curses.A_DIM
        )
