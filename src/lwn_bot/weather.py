from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date

import requests

logger = logging.getLogger(__name__)

# Toshkent shahri markazi
TASHKENT_LAT = 41.2995
TASHKENT_LON = 69.2401
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


@dataclass(frozen=True)
class WeatherReport:
    forecast_date: date
    temp_min_c: float
    temp_max_c: float
    precip_probability_pct: int | None
    wind_max_ms: float
    source: str = "Open-Meteo"
    error: str | None = None


def fetch_tashkent_weather(session: requests.Session | None = None, timeout: float = 30.0) -> WeatherReport:
    sess = session or requests.Session()
    params = {
        "latitude": TASHKENT_LAT,
        "longitude": TASHKENT_LON,
        "daily": ",".join(
            [
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_probability_max",
                "wind_speed_10m_max",
            ]
        ),
        "timezone": "Asia/Tashkent",
        "forecast_days": 1,
        "wind_speed_unit": "ms",
    }
    try:
        resp = sess.get(OPEN_METEO_URL, params=params, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        daily = data["daily"]
        forecast_date = date.fromisoformat(daily["time"][0])
        precip = daily.get("precipitation_probability_max", [None])[0]
        return WeatherReport(
            forecast_date=forecast_date,
            temp_min_c=float(daily["temperature_2m_min"][0]),
            temp_max_c=float(daily["temperature_2m_max"][0]),
            precip_probability_pct=int(precip) if precip is not None else None,
            wind_max_ms=float(daily["wind_speed_10m_max"][0]),
        )
    except Exception:  # noqa: BLE001 — bo‘lim mustaqil ishlashi uchun
        logger.warning("Ob-havo so‘rovi muvaffaqiyatsiz")
        return WeatherReport(
            forecast_date=date.today(),
            temp_min_c=0.0,
            temp_max_c=0.0,
            precip_probability_pct=None,
            wind_max_ms=0.0,
            error="unavailable",
        )
