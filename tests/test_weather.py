"""Unit tests for weather fetching, formatting, and background polling."""

import time
from collections.abc import Callable
from datetime import datetime
from typing import Any
from urllib.error import URLError

import pytest

from pomodoro.weather import WeatherData, WeatherService, WeatherState, fetch_weather


def _wait_for_state(
    svc: WeatherService,
    predicate: Callable[[WeatherState], bool],
    timeout: float = 2.0,
) -> WeatherState:
    """Poll ``svc.get_state()`` until ``predicate`` holds or ``timeout`` expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = svc.get_state()
        if predicate(state):
            return state
        time.sleep(0.02)
    return svc.get_state()


def test_open_meteo_named_location() -> None:
    """Verify geocoding, Open-Meteo parsing, and unit formatting."""

    def fake_get(url: str) -> dict[str, Any]:
        if "geocoding-api.open-meteo.com" in url:
            return {
                "results": [
                    {
                        "name": "Berlin",
                        "country_code": "DE",
                        "latitude": 52.52,
                        "longitude": 13.405,
                    }
                ]
            }
        if "api.open-meteo.com" in url:
            return {
                "current": {
                    "temperature_2m": 18.4,
                    "apparent_temperature": 17.1,
                    "relative_humidity_2m": 55,
                    "wind_speed_10m": 12.2,
                    "weather_code": 2,
                }
            }
        raise AssertionError(f"Unexpected URL: {url}")

    data = fetch_weather("Berlin", http_get=fake_get)
    assert data.location == "Berlin, DE"
    assert data.temperature_c == pytest.approx(18.4)
    assert data.condition == "Partly cloudy"
    assert data.humidity_pct == 55
    assert "18°C" in data.format_summary(use_fahrenheit=False)
    assert "65°F" in data.format_summary(use_fahrenheit=True)


def test_fallback_to_wttr_when_open_meteo_fails() -> None:
    """Verify fallback to wttr.in when Open-Meteo raises a network error."""

    def fake_get(url: str) -> dict[str, Any]:
        if "wttr.in" in url:
            return {
                "current_condition": [
                    {
                        "temp_C": "10",
                        "FeelsLikeC": "8",
                        "humidity": "70",
                        "windspeedKmph": "15",
                        "weatherDesc": [{"value": "Light rain"}],
                    }
                ],
                "nearest_area": [
                    {
                        "areaName": [{"value": "London"}],
                        "country": [{"value": "United Kingdom"}],
                    }
                ],
            }
        raise URLError("offline")

    data = fetch_weather("London", http_get=fake_get)
    assert data.location == "London, United Kingdom"
    assert data.condition == "Light rain"
    assert data.temperature_c == pytest.approx(10.0)


def test_weather_service_background_updates() -> None:
    """Verify initial fetch and location update on the background poller."""
    calls: list[str] = []

    def fake_fetcher(loc: str) -> WeatherData:
        calls.append(loc)
        return WeatherData(
            location=loc or "AutoCity",
            temperature_c=20.0,
            feels_like_c=19.0,
            condition="Clear sky",
            humidity_pct=50,
            wind_kmh=10.0,
            updated_at=datetime.now(),
        )

    svc = WeatherService(location="Paris", fetcher=fake_fetcher)
    svc.start()
    try:
        initial = _wait_for_state(
            svc, lambda s: s.data is not None and not s.loading
        )
        assert initial.data is not None
        assert initial.data.location == "Paris"

        svc.set_location("Tokyo")
        updated = _wait_for_state(
            svc,
            lambda s: (
                s.data is not None and s.data.location == "Tokyo" and not s.loading
            ),
        )
        assert updated.data is not None
        assert updated.data.location == "Tokyo"
    finally:
        svc.stop()
