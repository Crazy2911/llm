from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from app.config import DATA_DIR, settings


_CACHE_PATH = DATA_DIR / "cached" / "open_meteo_cache.json"


def _load_cache() -> dict[str, Any]:
    if _CACHE_PATH.exists():
        return json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
    return {}


async def fetch_weather_and_aqi(
    lat: float,
    lon: float,
    city: str,
    cache_key: str = "parent",
) -> tuple[dict[str, Any], str]:
    """Poll Open-Meteo Forecast & Air Quality APIs with cached fallback."""
    cache = _load_cache().get(cache_key, {})
    weather_url = "https://api.open-meteo.com/v1/forecast"
    aqi_url = "https://air-quality-api.open-meteo.com/v1/air-quality"

    try:
        async def _poll():
            async with httpx.AsyncClient(timeout=settings.external_api_timeout_sec) as client:
                w_resp = await client.get(
                    weather_url,
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m",
                    },
                )
                a_resp = await client.get(
                    aqi_url,
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "current": "pm2_5,us_aqi",
                    },
                )
                return w_resp, a_resp

        w_resp, a_resp = await asyncio.wait_for(_poll(), timeout=min(float(settings.external_api_timeout_sec), 3.5))
        if w_resp.status_code == 200 and a_resp.status_code == 200:
            w = w_resp.json().get("current", {})
            a = a_resp.json().get("current", {})
            return (
                {
                    "city": city,
                    "lat": lat,
                    "lon": lon,
                    "temperature_c": round(float(w.get("temperature_2m", 30.0)), 1),
                    "apparent_temperature_c": round(float(w.get("apparent_temperature", 32.0)), 1),
                    "humidity_pct": int(w.get("relative_humidity_2m", 60)),
                    "wind_kmh": round(float(w.get("wind_speed_10m", 10.0)), 1),
                    "pm2_5": round(float(a.get("pm2_5", 45.0)), 1),
                    "us_aqi": int(a.get("us_aqi", 110)),
                    "source": "Open-Meteo Live API",
                },
                "Open-Meteo Live API",
            )
    except Exception:
        pass

    fallback = {
        "city": city,
        "lat": lat,
        "lon": lon,
        "temperature_c": cache.get("temperature_c", 31.4),
        "apparent_temperature_c": cache.get("apparent_temperature_c", 34.8),
        "humidity_pct": cache.get("humidity_pct", 62),
        "wind_kmh": cache.get("wind_kmh", 11.2),
        "pm2_5": cache.get("pm2_5", 68.4),
        "us_aqi": cache.get("us_aqi", 156),
        "source": "Open-Meteo (cached)",
    }
    return fallback, "Open-Meteo (cached)"
