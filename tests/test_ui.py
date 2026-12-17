"""Unit tests for the Textual Pomodoro TUI."""

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from textual.widgets import Digits, Footer, Static

from pomodoro.timer import TimerConfig, TimerMode
from pomodoro.ui import LocationModal, PomodoroApp
from pomodoro.weather import WeatherData, WeatherService, WeatherState


class FakeWeatherService(WeatherService):
    """In-memory weather service double for headless TUI tests."""

    def __init__(self, state: WeatherState | None = None) -> None:
        super().__init__(location="")
        self._fake_state = state or WeatherState(
            data=WeatherData(
                location="Berlin, DE",
                temperature_c=20.0,
                feels_like_c=19.0,
                condition="Clear sky",
                humidity_pct=50,
                wind_kmh=10.0,
                updated_at=datetime(2026, 12, 17, 12, 0),
            ),
            loading=False,
            error=None,
            location_query="Berlin",
        )
        self.started = False
        self.stopped = False
        self.refresh_calls = 0
        self.set_location_calls: list[str] = []

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def get_state(self) -> WeatherState:
        return self._fake_state

    def refresh_now(self) -> None:
        self.refresh_calls += 1

    def set_location(self, location: str) -> None:
        cleaned = location.strip()
        self.set_location_calls.append(cleaned)
        self._fake_state = WeatherState(
            data=self._fake_state.data,
            loading=False,
            error=self._fake_state.error,
            location_query=cleaned,
        )


@pytest.fixture
def fake_weather() -> FakeWeatherService:
    """Return an isolated in-memory weather service double."""
    return FakeWeatherService()


async def test_timer_controls_and_weather_actions(
    fake_weather: FakeWeatherService,
) -> None:
    """Verify initial render, Footer, and timer/mode/weather keybindings."""
    app = PomodoroApp(
        config=TimerConfig(
            focus_minutes=25,
            short_break_minutes=5,
            long_break_minutes=15,
        ),
        weather_service=fake_weather,
    )

    async with app.run_test(size=(80, 24)) as pilot:
        assert fake_weather.started is True
        assert isinstance(app.query_one(Footer), Footer)
        digits = app.query_one("#timer-digits", Digits)
        assert digits.value == "25:00"
        assert app.timer.mode is TimerMode.FOCUS
        assert app.timer.running is False

        await pilot.press("space")
        assert app.timer.running is True
        await pilot.press("space")
        assert app.timer.running is False

        await pilot.press("plus")
        assert app.timer.formatted_remaining() == "26:00"
        await pilot.press("equals_sign")
        assert app.timer.formatted_remaining() == "27:00"
        await pilot.press("minus")
        assert app.timer.formatted_remaining() == "26:00"
        await pilot.press("underscore")
        assert app.timer.formatted_remaining() == "25:00"

        await pilot.press("2")
        assert app.timer.mode is TimerMode.SHORT_BREAK
        assert digits.value == "05:00"

        await pilot.press("3")
        assert app.timer.mode is TimerMode.LONG_BREAK
        assert digits.value == "15:00"

        await pilot.press("1")
        assert app.timer.mode is TimerMode.FOCUS
        assert digits.value == "25:00"

        await pilot.press("n")
        assert app.timer.mode is TimerMode.SHORT_BREAK
        await pilot.press("s")
        assert app.timer.mode is TimerMode.FOCUS

        await pilot.press("plus")
        assert digits.value == "26:00"
        await pilot.press("r")
        assert digits.value == "25:00"

        assert app.use_fahrenheit is False
        await pilot.press("u")
        assert app.use_fahrenheit is True
        weather_text = str(app.query_one("#weather-info", Static).render())
        assert "68°F" in weather_text

        await pilot.press("w")
        assert fake_weather.refresh_calls == 1

    assert fake_weather.stopped is True


async def test_location_modal_submit_and_cancel(
    fake_weather: FakeWeatherService,
) -> None:
    """Verify LocationModal handles shortcut keys, ticks, Escape, and brackets."""
    app = PomodoroApp(weather_service=fake_weather)

    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("l")
        assert isinstance(app.screen, LocationModal)

        # Allow the 100ms tick interval to run while the modal is open.
        await pilot.pause(0.15)

        # Clear "Berlin" and type "Quito" (contains shortcut keys q, u).
        await pilot.press(*(["backspace"] * len("Berlin")))
        for ch in "Quito":
            await pilot.press(ch)
        await pilot.press("enter")

        assert not isinstance(app.screen, LocationModal)
        assert fake_weather.set_location_calls == ["Quito"]
        assert app.use_fahrenheit is False

        # Open modal, type "Rome", press Escape -> cancelled.
        await pilot.press("l")
        assert isinstance(app.screen, LocationModal)
        await pilot.press(*(["backspace"] * len("Quito")))
        for ch in "Rome":
            await pilot.press(ch)
        await pilot.press("escape")

        assert not isinstance(app.screen, LocationModal)
        assert fake_weather.set_location_calls == ["Quito"]

        # Submitting a value with Rich-like brackets escapes notify safely.
        await pilot.press("l")
        await pilot.press(*(["backspace"] * len("Quito")))
        for ch in "[Berlin]":
            await pilot.press(ch)
        await pilot.press("enter")

        assert not isinstance(app.screen, LocationModal)
        assert fake_weather.set_location_calls == ["Quito", "[Berlin]"]


async def test_weather_error_with_brackets_renders_safely() -> None:
    """Verify weather error messages with Rich-like brackets do not crash."""
    weather = FakeWeatherService(
        state=WeatherState(
            data=None,
            loading=False,
            error="[Errno -3] Offline",
            location_query="",
        )
    )
    app = PomodoroApp(weather_service=weather)

    async with app.run_test(size=(80, 24)):
        rendered = str(app.query_one("#weather-info", Static).render())
        assert "[Errno -3] Offline" in rendered


@pytest.mark.parametrize(("bell_enabled", "expected_calls"), [(True, 1), (False, 0)])
async def test_completion_notification_and_bell_setting(
    bell_enabled: bool,
    expected_calls: int,
    fake_weather: FakeWeatherService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify session completion notifies and respects ``bell_enabled``."""
    app = PomodoroApp(bell=bell_enabled, weather_service=fake_weather)
    async with app.run_test(size=(80, 24)):
        mock_bell = MagicMock()
        mock_notify = MagicMock()
        monkeypatch.setattr(app.timer, "tick", lambda: True)
        monkeypatch.setattr(app, "bell", mock_bell)
        monkeypatch.setattr(app, "notify", mock_notify)

        app.timer.last_completed_mode = TimerMode.FOCUS
        app._tick_and_refresh()

        assert mock_bell.call_count == expected_calls
        mock_notify.assert_called_once()
        assert "FOCUS complete!" in mock_notify.call_args.args[0]


async def test_quit_keybinding(fake_weather: FakeWeatherService) -> None:
    """Verify pressing ``q`` exits the app when no modal is open."""
    app = PomodoroApp(weather_service=fake_weather)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("q")
    assert app.return_code == 0
