from __future__ import annotations

import asyncio
import json
import math
from typing import Any

import httpx

from app.config import DATA_DIR, settings


_CACHE_PATH = DATA_DIR / "cached" / "gdacs_cache.json"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(min(1.0, math.sqrt(a))), 1)


def _load_cache() -> list[dict[str, Any]]:
    if _CACHE_PATH.exists():
        return json.loads(_CACHE_PATH.read_text(encoding="utf-8")).get("events", [])
    return []


async def fetch_gdacs_events(
    ref_lat: float,
    ref_lon: float,
    radius_km: float = 800.0,
) -> tuple[list[dict[str, Any]], str]:
    """Poll UN GDACS public REST API for nearby flood/cyclone/earthquake/heatwave alerts."""
    url = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
    try:
        async def _poll():
            async with httpx.AsyncClient(timeout=settings.external_api_timeout_sec) as client:
                return await client.get(
                    url,
                    params={"eventlist": "EQ,TC,FL,DR,WF", "alertlevel": "Green;Orange;Red"},
                )

        resp = await asyncio.wait_for(_poll(), timeout=min(float(settings.external_api_timeout_sec), 3.5))
        if resp.status_code == 200:
                data = resp.json()
                features = data.get("features", [])
                parsed: list[dict[str, Any]] = []
                for feat in features[:40]:
                    props = feat.get("properties", {})
                    geom = feat.get("geometry", {})
                    coords = geom.get("coordinates") or [0, 0]
                    if not isinstance(coords, list) or len(coords) < 2:
                        continue
                    lon, lat = float(coords[0]), float(coords[1])
                    dist = haversine_km(ref_lat, ref_lon, lat, lon)
                    if dist <= radius_km or str(props.get("country", "")).lower() == "india":
                        parsed.append(
                            {
                                "event_id": str(props.get("eventid", "")),
                                "event_type": str(props.get("eventtype", "EV")),
                                "event_name": str(props.get("name") or props.get("htmldescription") or "GDACS Alert")[:90],
                                "alert_level": str(props.get("alertlevel", "Green")),
                                "country": str(props.get("country", "")),
                                "lat": lat,
                                "lon": lon,
                                "distance_km": dist,
                                "description": str(props.get("description", ""))[:180],
                                "from_date": str(props.get("fromdate", ""))[:10],
                                "source": "GDACS Live API",
                            }
                        )
                if parsed:
                    parsed.sort(key=lambda x: x["distance_km"])
                    return parsed[:5], "GDACS Live API"
                # Live API worked cleanly but zero global disasters within India right now;
                # keep live confirmation + include regional watch info if needed
                return [], "GDACS Live API"
    except Exception:
        pass

    cached = _load_cache()
    for ev in cached:
        ev["distance_km"] = haversine_km(ref_lat, ref_lon, ev["lat"], ev["lon"])
    return cached, "GDACS (cached)"
