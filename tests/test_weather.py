"""Unit tests for weather fetching, formatting, and background polling."""

import time
import unittest
from datetime import datetime
from typing import Any
from urllib.error import URLError

from pomodoro.ui import render_big_text, render_progress_bar, truncate_text
from pomodoro.weather import WeatherData, WeatherService, fetch_weather


class WeatherTests(unittest.TestCase):
    """Test cases for weather fetching, background polling, and UI helpers."""

    def test_open_meteo_named_location(self) -> None:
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
        self.assertEqual(data.location, "Berlin, DE")
        self.assertAlmostEqual(data.temperature_c, 18.4)
        self.assertEqual(data.condition, "Partly cloudy")
        self.assertEqual(data.humidity_pct, 55)
        self.assertIn("18°C", data.format_summary(use_fahrenheit=False))
        self.assertIn("65°F", data.format_summary(use_fahrenheit=True))

    def test_fallback_to_wttr_when_open_meteo_fails(self) -> None:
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
        self.assertEqual(data.location, "London, United Kingdom")
        self.assertEqual(data.condition, "Light rain")
        self.assertAlmostEqual(data.temperature_c, 10.0)

    def test_weather_service_background_updates(self) -> None:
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
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                st = svc.get_state()
                if st.data is not None and not st.loading:
                    break
                time.sleep(0.02)
            st = svc.get_state()
            self.assertIsNotNone(st.data)
            assert st.data is not None
            self.assertEqual(st.data.location, "Paris")

            svc.set_location("Tokyo")
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                st = svc.get_state()
                if (
                    st.data is not None
                    and st.data.location == "Tokyo"
                    and not st.loading
                ):
                    break
                time.sleep(0.02)
            updated = svc.get_state()
            self.assertIsNotNone(updated.data)
            assert updated.data is not None
            self.assertEqual(updated.data.location, "Tokyo")
        finally:
            svc.stop()

    def test_ui_helpers(self) -> None:
        """Verify block-digit rendering, progress bar, and text truncation."""
        rows = render_big_text("25:00")
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(len(r) == len(rows[0]) for r in rows))
        self.assertEqual(render_progress_bar(0.5, 10), "█████░░░░░")
        self.assertEqual(truncate_text("hello world", 5), "hell…")


if __name__ == "__main__":
    unittest.main()
