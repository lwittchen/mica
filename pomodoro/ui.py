"""Textual TUI for the Pomodoro app with live clock and weather."""

from datetime import datetime, timedelta
from typing import Final

from rich.markup import escape
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.timer import Timer
from textual.widgets import Digits, Footer, Input, ProgressBar, Rule, Static

from pomodoro.timer import PomodoroTimer, TimerConfig, TimerMode
from pomodoro.weather import WeatherService, WeatherState

MAX_LOCATION_LENGTH: Final[int] = 40
POLL_INTERVAL_SECONDS: Final[float] = 0.1

_MODE_STYLES: Final[dict[TimerMode, str]] = {
    TimerMode.FOCUS: "red",
    TimerMode.SHORT_BREAK: "green",
    TimerMode.LONG_BREAK: "cyan",
}


def _line(text: str, style: str = "") -> Text:
    """Create a single-line, ellipsis-truncated Rich ``Text`` renderable."""
    return Text(text, style=style, no_wrap=True, overflow="ellipsis")


class LocationModal(ModalScreen[str | None]):
    """Modal dialog for editing the weather location query."""

    DEFAULT_CSS = """
    LocationModal {
        align: center middle;
    }

    LocationModal > Vertical {
        width: 54;
        max-width: 90%;
        height: auto;
        border: round $accent;
        background: $surface;
        padding: 1 2;
    }

    LocationModal Static {
        width: 1fr;
        text-align: center;
    }

    LocationModal #modal-title {
        text-style: bold;
        margin-bottom: 1;
    }

    LocationModal #modal-hint {
        color: $text-muted;
        margin-top: 1;
    }
    """

    BINDINGS = [Binding("escape", "dismiss(None)", "Cancel")]

    def __init__(self, initial: str = "") -> None:
        """Initialize the modal with the current location query."""
        super().__init__()
        self._initial: str = initial

    def compose(self) -> ComposeResult:
        """Build the centered location input dialog."""
        with Vertical():
            yield Static("Weather Location", id="modal-title")
            yield Input(
                value=self._initial,
                placeholder="City (blank = auto-detect)",
                max_length=MAX_LOCATION_LENGTH,
                id="location-input",
            )
            yield Static(Text("[Enter] Apply   [Esc] Cancel"), id="modal-hint")

    def on_mount(self) -> None:
        """Focus the input field with the cursor at the end."""
        location_input = self.query_one("#location-input", Input)
        location_input.cursor_position = len(location_input.value)
        location_input.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Dismiss the modal with the trimmed location query."""
        self.dismiss(event.value.strip())


class PomodoroApp(App[None]):
    """Interactive Textual TUI combining Pomodoro timer, clock, and weather."""

    CSS = """
    Screen {
        align: center middle;
    }

    #card {
        width: 74;
        max-width: 96%;
        height: auto;
        border: round $foreground 35%;
        padding: 0 2;

        &.mode-focus {
            #title, #timer-digits, .bar--bar, .bar--complete { color: ansi_red; }
        }

        &.mode-short_break {
            #title, #timer-digits, .bar--bar, .bar--complete { color: ansi_green; }
        }

        &.mode-long_break {
            #title, #timer-digits, .bar--bar, .bar--complete { color: ansi_cyan; }
        }
    }

    #header, #weather-row, #progress-row {
        height: 1;
    }

    #mode-tabs, #timer-digits, #status, #cycle {
        width: 1fr;
        text-align: center;
    }

    #title {
        width: auto;
        text-style: bold;
    }

    #clock {
        width: 1fr;
        text-align: right;
    }

    .divider {
        margin: 0;
        color: $foreground 25%;
    }

    #weather-info {
        width: 1fr;
    }

    #weather-stamp {
        width: auto;
        margin-left: 2;
    }

    #timer-digits {
        margin: 1 0;
    }

    #progress-row {
        align-horizontal: center;
    }

    #progress {
        width: auto;
    }

    #status {
        margin-top: 1;
    }
    """

    BINDINGS = [
        Binding("space", "toggle_timer", "Start/Pause"),
        Binding("r,R", "reset_timer", "Reset", key_display="r"),
        Binding("n,N,s,S", "skip_mode", "Skip", key_display="n"),
        Binding("1", "set_mode('focus')", "Focus", show=False),
        Binding("2", "set_mode('short_break')", "Short Break", show=False),
        Binding("3", "set_mode('long_break')", "Long Break", show=False),
        Binding("plus,equals_sign", "adjust_minutes(1)", "+1m", key_display="+"),
        Binding("minus,underscore", "adjust_minutes(-1)", "-1m", key_display="-"),
        Binding("w,W", "refresh_weather", "Weather", key_display="w"),
        Binding("l,L", "edit_location", "Location", key_display="l"),
        Binding("u,U", "toggle_units", "°C/°F", key_display="u"),
        Binding("q,Q", "quit", "Quit", key_display="q"),
        Binding("ctrl+c", "quit", "Quit", show=False, priority=True),
    ]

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
        super().__init__()
        self.timer: PomodoroTimer = PomodoroTimer(config=config)
        self.weather: WeatherService = weather_service or WeatherService(
            location=location
        )
        self.use_fahrenheit: bool = use_fahrenheit
        self.bell_enabled: bool = bell
        self._refresh_timer: Timer | None = None

    def compose(self) -> ComposeResult:
        """Build the centered Pomodoro card layout and docked footer."""
        with Vertical(id="card", classes=f"mode-{self.timer.mode.value}"):
            with Horizontal(id="header"):
                yield Static("● POMODORO", id="title")
                yield Static("", id="clock")
            yield Rule(classes="divider")
            with Horizontal(id="weather-row"):
                yield Static("", id="weather-info")
                yield Static("", id="weather-stamp")
            yield Rule(classes="divider")
            yield Static("", id="mode-tabs")
            yield Digits(self.timer.formatted_remaining(), id="timer-digits")
            with Horizontal(id="progress-row"):
                yield ProgressBar(
                    total=100,
                    show_eta=False,
                    show_percentage=True,
                    id="progress",
                )
            yield Static("", id="status")
            yield Static("", id="cycle")
        yield Footer()

    def on_mount(self) -> None:
        """Start the background weather poller and periodic UI refresh timer."""
        self.weather.start()
        self._refresh_timer = self.set_interval(
            POLL_INTERVAL_SECONDS, self._tick_and_refresh
        )
        self._refresh_view()

    def on_unmount(self) -> None:
        """Stop the refresh timer and background weather poller on exit."""
        if self._refresh_timer is not None:
            self._refresh_timer.stop()
            self._refresh_timer = None
        self.weather.stop()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """Disable main-screen shortcuts while a modal screen is open."""
        return action == "quit" or not isinstance(self.screen, ModalScreen)

    def _tick_and_refresh(self) -> None:
        """Advance the timer, notify on completion, and refresh widgets."""
        if self.timer.tick():
            if self.bell_enabled:
                self.bell()
            finished = self.timer.last_completed_mode
            finished_name = finished.label if finished else "SESSION"
            self.notify(
                f"✓ {finished_name} complete! Next: {self.timer.mode.label}",
                timeout=10.0,
            )
        self._refresh_view()

    def _refresh_view(self) -> None:
        """Synchronize all widget contents and mode styling with current state."""
        if not self.is_mounted or not self.screen_stack:
            return
        screen = self.screen_stack[0]
        now = datetime.now()
        mode = self.timer.mode

        card = screen.query_one("#card", Vertical)
        active_cls = f"mode-{mode.value}"
        for m in TimerMode:
            cls = f"mode-{m.value}"
            card.set_class(cls == active_cls, cls)

        clock_text = Text.assemble(
            (now.strftime("%a, %b %d %Y  "), "dim"),
            (now.strftime("%H:%M:%S"), "bold yellow"),
            no_wrap=True,
        )
        screen.query_one("#clock", Static).update(clock_text)

        self._update_weather(screen, self.weather.get_state())
        self._update_mode_tabs(screen, mode)

        screen.query_one("#timer-digits", Digits).update(
            self.timer.formatted_remaining()
        )
        screen.query_one("#progress", ProgressBar).update(
            progress=self.timer.progress * 100.0
        )

        self._update_status(screen, now)
        self._update_cycle(screen)

    def _update_weather(self, screen: Screen[None], state: WeatherState) -> None:
        """Update the weather summary and timestamp widgets."""
        stamp = ""
        if state.data is not None:
            text = _line(
                state.data.format_summary(use_fahrenheit=self.use_fahrenheit),
                "bold cyan",
            )
            stamp = (
                "updating..."
                if state.loading
                else state.data.updated_at.strftime("%H:%M")
            )
        elif state.loading:
            hint = f" ({state.location_query})" if state.location_query else ""
            text = _line(f"Weather: Fetching{hint}...", "cyan")
        else:
            text = _line(f"Weather: {state.error or 'Unavailable'}  [w: retry]", "dim")

        screen.query_one("#weather-info", Static).update(text)
        screen.query_one("#weather-stamp", Static).update(
            Text(stamp, style="dim", no_wrap=True)
        )

    def _update_mode_tabs(
        self, screen: Screen[None], active_mode: TimerMode
    ) -> None:
        """Render the Pomodoro mode selector tabs with active highlight."""
        parts: list[tuple[str, str]] = []
        for idx, mode in enumerate(TimerMode, start=1):
            if idx > 1:
                parts.append(("   ", "dim"))
            style = (
                f"bold underline {_MODE_STYLES[mode]}"
                if mode is active_mode
                else "dim"
            )
            parts.append((f"[{idx}] {mode.label}", style))
        screen.query_one("#mode-tabs", Static).update(
            Text.assemble(*parts, no_wrap=True, overflow="ellipsis")
        )

    def _update_status(self, screen: Screen[None], now: datetime) -> None:
        """Render the current timer status line."""
        if self.timer.running:
            finish_time = now + timedelta(seconds=self.timer.remaining_seconds)
            text = _line(
                f"▸ RUNNING  ·  Ends at {finish_time.strftime('%H:%M:%S')}",
                f"bold {_MODE_STYLES[self.timer.mode]}",
            )
        elif self.timer.remaining_seconds < self.timer.total_seconds - 0.5:
            text = _line("❚❚ PAUSED  ·  Press Space to resume", "bold yellow")
        else:
            text = _line(
                f"● READY ({self.timer.mode.label})  ·  Press Space to start",
                "bold",
            )
        screen.query_one("#status", Static).update(text)

    def _update_cycle(self, screen: Screen[None]) -> None:
        """Render the Pomodoro cycle indicator dots and completed count."""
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
        screen.query_one("#cycle", Static).update(
            _line(f"{dots}   ·   {total_done} focus {noun} done", "dim")
        )

    def action_toggle_timer(self) -> None:
        """Start or pause the Pomodoro timer."""
        self.timer.toggle()
        self._refresh_view()

    def action_reset_timer(self) -> None:
        """Reset the current Pomodoro session."""
        self.timer.reset()
        self.notify("Timer reset", timeout=2.0)
        self._refresh_view()

    def action_skip_mode(self) -> None:
        """Skip to the next Pomodoro mode."""
        new_mode = self.timer.skip()
        self.notify(f"Switched to {new_mode.label}", timeout=2.5)
        self._refresh_view()

    def action_set_mode(self, mode_value: str) -> None:
        """Switch directly to the specified ``TimerMode`` value."""
        self.timer.set_mode(TimerMode(mode_value))
        self._refresh_view()

    def action_adjust_minutes(self, delta: int) -> None:
        """Add or subtract minutes from the current session."""
        self.timer.adjust_minutes(delta)
        self._refresh_view()

    def action_refresh_weather(self) -> None:
        """Trigger an immediate background weather refresh."""
        self.weather.refresh_now()
        self.notify("Refreshing weather...", timeout=2.0)
        self._refresh_view()

    def action_toggle_units(self) -> None:
        """Toggle weather temperature and wind units between °C and °F."""
        self.use_fahrenheit = not self.use_fahrenheit
        unit = "°F" if self.use_fahrenheit else "°C"
        self.notify(f"Temperature units: {unit}", timeout=2.0)
        self._refresh_view()

    def action_edit_location(self) -> None:
        """Open the modal dialog to edit the weather location."""
        current_query = self.weather.get_state().location_query
        self.push_screen(LocationModal(current_query), self._apply_location)

    def _apply_location(self, query: str | None) -> None:
        """Apply a submitted location query from ``LocationModal``."""
        if query is None:
            return
        self.weather.set_location(query)
        label = query or "auto-detect"
        self.notify(f"Weather location set to: {escape(label)}", timeout=3.0)
        self._refresh_view()
