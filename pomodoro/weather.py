"""Background weather fetching service using free, keyless APIs."""

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

type JsonObject = dict[str, Any]
type HttpGet = Callable[[str], JsonObject]

USER_AGENT: Final[str] = "pomodoro-tui/0.1 (Python urllib)"
DEFAULT_TIMEOUT: Final[float] = 6.0
DEFAULT_REFRESH_SECONDS: Final[float] = 900.0  # 15 minutes
_MIN_REFRESH_SECONDS: Final[float] = 30.0
_KMH_TO_MPH: Final[float] = 0.621371

WMO_CODES: Final[dict[int, str]] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Dense drizzle",
    56: "Freezing drizzle",
    57: "Heavy freezing drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Heavy freezing rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Light showers",
    81: "Rain showers",
    82: "Heavy showers",
    85: "Light snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Storm with hail",
    99: "Severe storm",
}


def _celsius_to_fahrenheit(celsius: float) -> float:
    """Convert a temperature in degrees Celsius to degrees Fahrenheit."""
    return celsius * 9.0 / 5.0 + 32.0


@dataclass(frozen=True)
class WeatherData:
    """Snapshot of current weather conditions for a resolved location.

    Attributes:
        location: Display name of the resolved city/region.
        temperature_c: Current temperature in degrees Celsius.
        feels_like_c: Apparent temperature in degrees Celsius.
        condition: Human-readable weather condition summary.
        humidity_pct: Relative humidity percentage, if reported.
        wind_kmh: Wind speed in km/h, if reported.
        updated_at: Local timestamp when the data was fetched.
    """

    location: str
    temperature_c: float
    feels_like_c: float
    condition: str
    humidity_pct: int | None
    wind_kmh: float | None
    updated_at: datetime

    def format_summary(self, use_fahrenheit: bool = False) -> str:
        """Format a single-line weather summary for the TUI status bar.

        Args:
            use_fahrenheit: Format temperatures in °F and wind in mph when ``True``,
                otherwise use °C and km/h.

        Returns:
            Human-readable weather string separated by middle dots.
        """
        if use_fahrenheit:
            temp = _celsius_to_fahrenheit(self.temperature_c)
            feels = _celsius_to_fahrenheit(self.feels_like_c)
            temp_str = f"{temp:.0f}°F (feels {feels:.0f}°F)"
            wind_str = (
                f"Wind {self.wind_kmh * _KMH_TO_MPH:.0f} mph"
                if self.wind_kmh is not None
                else None
            )
        else:
            temp_str = f"{self.temperature_c:.0f}°C (feels {self.feels_like_c:.0f}°C)"
            wind_str = (
                f"Wind {self.wind_kmh:.0f} km/h"
                if self.wind_kmh is not None
                else None
            )

        parts = [f"{self.location}: {temp_str}", self.condition]
        if self.humidity_pct is not None:
            parts.append(f"Hum {self.humidity_pct}%")
        if wind_str is not None:
            parts.append(wind_str)
        return " · ".join(parts)


type WeatherFetcher = Callable[[str], WeatherData]


@dataclass(frozen=True)
class WeatherState:
    """Thread-safe snapshot of the background weather poller state.

    Attributes:
        data: Most recently fetched weather data, if available.
        loading: Whether a refresh request is currently in flight.
        error: Error message from the most recent failed fetch, if any.
        location_query: Active user location query (empty means IP auto-detect).
    """

    data: WeatherData | None = None
    loading: bool = False
    error: str | None = None
    location_query: str = ""


def _http_get_json(url: str, timeout: float = DEFAULT_TIMEOUT) -> JsonObject:
    """Perform an HTTP GET request and decode the JSON object response.

    Args:
        url: Target HTTP(S) URL.
        timeout: Socket timeout in seconds.

    Returns:
        Decoded top-level JSON object.

    Raises:
        ValueError: If the response body is not valid JSON or not a JSON object.
        URLError: If the network request fails.
    """
    req = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        parsed = json.loads(resp.read().decode(charset))
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object in response")
    return parsed


def _fetch_open_meteo_for_coords(
    lat: float,
    lon: float,
    location_name: str,
    http_get: HttpGet = _http_get_json,
) -> WeatherData:
    """Fetch current weather from Open-Meteo for explicit coordinates.

    Args:
        lat: Latitude in decimal degrees.
        lon: Longitude in decimal degrees.
        location_name: Display name to attach to the returned ``WeatherData``.
        http_get: Injectable HTTP JSON getter for testing.

    Returns:
        Parsed ``WeatherData`` snapshot.

    Raises:
        ValueError: If required current-weather fields are missing.
    """
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat:.4f}&longitude={lon:.4f}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,"
        "wind_speed_10m,weather_code"
    )
    payload = http_get(url)
    current = payload.get("current") or {}
    if "temperature_2m" not in current:
        raise ValueError("Missing current temperature in Open-Meteo response")

    temp_c = float(current["temperature_2m"])
    feels_c = float(current.get("apparent_temperature", temp_c))
    humidity = (
        int(round(float(current["relative_humidity_2m"])))
        if current.get("relative_humidity_2m") is not None
        else None
    )
    wind_kmh = (
        float(current["wind_speed_10m"])
        if current.get("wind_speed_10m") is not None
        else None
    )
    code = int(current.get("weather_code", -1))
    condition = WMO_CODES.get(code, "Unknown")

    return WeatherData(
        location=location_name,
        temperature_c=temp_c,
        feels_like_c=feels_c,
        condition=condition,
        humidity_pct=humidity,
        wind_kmh=wind_kmh,
        updated_at=datetime.now(),
    )


def _fetch_via_open_meteo(
    location: str,
    http_get: HttpGet = _http_get_json,
) -> WeatherData:
    """Resolve ``location`` (or IP geolocation) and fetch weather via Open-Meteo.

    Args:
        location: City/location query, or empty string for IP auto-detection.
        http_get: Injectable HTTP JSON getter for testing.

    Returns:
        Parsed ``WeatherData`` snapshot.

    Raises:
        ValueError: If geocoding or IP geolocation fails.
    """
    query = location.strip()
    if query:
        geo_url = (
            "https://geocoding-api.open-meteo.com/v1/search"
            f"?name={quote(query)}&count=1&language=en&format=json"
        )
        geo = http_get(geo_url)
        results = geo.get("results") or []
        if not results:
            raise ValueError(f"Location not found: {query}")
        first = results[0]
        lat = float(first["latitude"])
        lon = float(first["longitude"])
        name = str(first.get("name") or query)
        country_code = first.get("country_code")
        label = f"{name}, {country_code}" if country_code else name
    else:
        ip_info = http_get("https://ipwho.is/")
        if not ip_info.get("success", True):
            raise ValueError(str(ip_info.get("message") or "IP geolocation failed"))
        lat = float(ip_info["latitude"])
        lon = float(ip_info["longitude"])
        city = str(ip_info.get("city") or "Local")
        country_code = ip_info.get("country_code")
        label = f"{city}, {country_code}" if country_code else city

    return _fetch_open_meteo_for_coords(lat, lon, label, http_get=http_get)


def _fetch_via_wttr(
    location: str,
    http_get: HttpGet = _http_get_json,
) -> WeatherData:
    """Fetch current weather from wttr.in as a fallback provider.

    Args:
        location: City/location query, or empty string for IP auto-detection.
        http_get: Injectable HTTP JSON getter for testing.

    Returns:
        Parsed ``WeatherData`` snapshot.

    Raises:
        ValueError: If the response omits ``current_condition``.
    """
    query = quote(location.strip()) if location.strip() else ""
    url = f"https://wttr.in/{query}?format=j1"
    payload = http_get(url)
    current_list = payload.get("current_condition") or []
    if not current_list:
        raise ValueError("Missing current_condition in wttr.in response")
    cur = current_list[0]

    temp_c = float(cur["temp_C"])
    feels_c = float(cur.get("FeelsLikeC", temp_c))
    humidity = int(cur["humidity"]) if cur.get("humidity") is not None else None
    raw_wind = cur.get("windspeedKmph")
    wind_kmh = float(raw_wind) if raw_wind is not None else None
    desc_list = cur.get("weatherDesc") or []
    condition = (
        str(desc_list[0].get("value", "Unknown")).strip()
        if desc_list and isinstance(desc_list[0], dict)
        else "Unknown"
    )

    area_list = payload.get("nearest_area") or []
    resolved_loc = location.strip() or "Local"
    if area_list and isinstance(area_list[0], dict):
        area = area_list[0]
        area_names = area.get("areaName") or []
        countries = area.get("country") or []
        city = area_names[0].get("value", "").strip() if area_names else ""
        country = countries[0].get("value", "").strip() if countries else ""
        if city and country:
            resolved_loc = f"{city}, {country}"
        elif city:
            resolved_loc = city

    return WeatherData(
        location=resolved_loc,
        temperature_c=temp_c,
        feels_like_c=feels_c,
        condition=condition,
        humidity_pct=humidity,
        wind_kmh=wind_kmh,
        updated_at=datetime.now(),
    )


def fetch_weather(
    location: str = "",
    http_get: HttpGet = _http_get_json,
) -> WeatherData:
    """Fetch current weather via Open-Meteo, falling back to wttr.in.

    Args:
        location: City/location query, or empty string for IP auto-detection.
        http_get: Injectable HTTP JSON getter for testing.

    Returns:
        Current ``WeatherData`` from the first provider that succeeds.

    Raises:
        RuntimeError: If all weather providers fail.
    """
    errors: list[str] = []
    for fetcher in (_fetch_via_open_meteo, _fetch_via_wttr):
        try:
            return fetcher(location, http_get=http_get)
        except (URLError, TimeoutError, ValueError, KeyError, OSError) as exc:
            errors.append(str(exc))
    raise RuntimeError(errors[0] if errors else "Weather fetch failed")


class WeatherService:
    """Thread-safe background weather poller for the TUI."""

    def __init__(
        self,
        location: str = "",
        refresh_seconds: float = DEFAULT_REFRESH_SECONDS,
        fetcher: WeatherFetcher = fetch_weather,
    ) -> None:
        """Initialize the weather polling service.

        Args:
            location: Initial city/location query, or empty for auto-detection.
            refresh_seconds: Polling interval in seconds (clamped to >= 30s).
            fetcher: Callable that fetches ``WeatherData`` for a location query.
        """
        self._lock: threading.Lock = threading.Lock()
        self._wakeup: threading.Event = threading.Event()
        self._stop_event: threading.Event = threading.Event()
        self._refresh_seconds: float = max(_MIN_REFRESH_SECONDS, refresh_seconds)
        self._fetcher: WeatherFetcher = fetcher
        self._state: WeatherState = WeatherState(
            data=None,
            loading=True,
            error=None,
            location_query=location.strip(),
        )
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the background weather polling daemon thread if not running."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="weather-poller",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Signal the background polling thread to stop."""
        self._stop_event.set()
        self._wakeup.set()

    def get_state(self) -> WeatherState:
        """Return the latest immutable ``WeatherState`` snapshot."""
        with self._lock:
            return self._state

    def refresh_now(self) -> None:
        """Trigger an immediate weather refresh on the polling thread."""
        with self._lock:
            self._state = WeatherState(
                data=self._state.data,
                loading=True,
                error=None,
                location_query=self._state.location_query,
            )
        self._wakeup.set()

    def set_location(self, location: str) -> None:
        """Update the target location query and trigger an immediate refresh.

        Args:
            location: New city/location query, or empty string for auto-detection.
        """
        cleaned = location.strip()
        with self._lock:
            self._state = WeatherState(
                data=self._state.data,
                loading=True,
                error=None,
                location_query=cleaned,
            )
        self._wakeup.set()

    def _run(self) -> None:
        """Poll weather periodically until ``stop()`` is called."""
        while not self._stop_event.is_set():
            self._wakeup.clear()
            with self._lock:
                query = self._state.location_query
                self._state = WeatherState(
                    data=self._state.data,
                    loading=True,
                    error=self._state.error,
                    location_query=query,
                )

            try:
                data = self._fetcher(query)
                with self._lock:
                    # Only apply if location didn't change mid-flight.
                    if self._state.location_query == query:
                        self._state = WeatherState(
                            data=data,
                            loading=False,
                            error=None,
                            location_query=query,
                        )
            except Exception as exc:  # noqa: BLE001 - surface clean status in UI
                with self._lock:
                    if self._state.location_query == query:
                        self._state = WeatherState(
                            data=self._state.data,
                            loading=False,
                            error=str(exc) or "Unable to fetch weather",
                            location_query=query,
                        )

            self._wakeup.wait(timeout=self._refresh_seconds)
