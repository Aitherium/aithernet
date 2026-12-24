"""expedition_service.py — AitherNet / ShadowBroker Autonomous Global Agent Expedition Engine.

Dispatches autonomous AitherOS field agents (Aither, Lyra, Atlas, Hera, Iris, or Full Squad)
to explore ANY place or multi-stop itinerary on Earth, streaming real-time progress, agent
coordinates, live weather (including authentic Weather-Hold -> Return Pass adaptation),
ShadowBroker live sensors (CCTV, flights, satellites, ships, power plants, datacenters,
earthquakes, fires, news/GDELT), OpenStreetMap Overpass ground landmarks, Wikipedia &
Wikimedia Commons photography, sovereign AitherSearch eyewitness intel, zero-libc
awzeal_microsec tactical telemetry, local aitherzeal-35b narrative synthesis, optional
chatterbox:aither spoken dispatch, and Ed25519 awseal-v1 cryptographic packaging.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import math
import os
import re
import secrets
import shutil
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

from services.expedition_renderer import (
    render_expedition_html,
    render_expedition_markdown,
)

logger = logging.getLogger("services.expedition_service")

_LOCK = threading.RLock()
_SUBSCRIBERS_LOCK = threading.RLock()
_SUBSCRIBERS: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]]] = {}

_EXPEDITIONS_DIR_NAME = "expeditions"
_GLOBE_LAYER_NAME = "World Agent Expeditions"
_GLOBE_LAYER_COLOR = "#22d3ee"
_MAX_EXPEDITIONS = 150
_ORIGIN_HQ = {"name": "Aitherium Command HQ", "lat": 41.7637, "lng": -72.6851}
_SAFE_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")
_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sb-expedition")

_WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

AGENT_PERSONAS: dict[str, dict[str, str]] = {
    "aither": {
        "id": "aither",
        "name": "Aither",
        "role": "Prime Explorer & Systems Synthesizer",
        "color": "#22d3ee",
        "voice": "chatterbox:aither",
    },
    "lyra": {
        "id": "lyra",
        "name": "Lyra",
        "role": "Deep Field Researcher & Archivist",
        "color": "#a78bfa",
        "voice": "chatterbox:aither",
    },
    "atlas": {
        "id": "atlas",
        "name": "Atlas",
        "role": "Geo-Engineering & Logistics Strategist",
        "color": "#f59e0b",
        "voice": "chatterbox:aither",
    },
    "hera": {
        "id": "hera",
        "name": "Hera",
        "role": "Live Wire & Eyewitness Correspondent",
        "color": "#f43f5e",
        "voice": "chatterbox:aither",
    },
    "iris": {
        "id": "iris",
        "name": "Iris",
        "role": "Visual & Architectural Field Scout",
        "color": "#10b981",
        "voice": "chatterbox:aither",
    },
    "squad": {
        "id": "squad",
        "name": "Full Recon Squad",
        "role": "Aither + Lyra + Atlas + Iris Parallel Dispatch",
        "color": "#38bdf8",
        "voice": "chatterbox:aither",
    },
}

EXPEDITION_PRESETS: list[dict[str, Any]] = [
    {
        "id": "bailong-elevator",
        "title": "Bailong Elevator — Zhangjiajie Cliff Face",
        "category": "Human vs. Nature",
        "tagline": "326m glass elevator bolted straight into a quartz-sandstone monolith in Hunan, China.",
        "focus": "human_vs_nature",
        "agent_persona": "aither",
        "stops": [
            {
                "query": "Bailong Elevator, Zhangjiajie, Hunan, China",
                "lat": 29.3547,
                "lng": 110.4337,
                "note": "World's tallest outdoor cliffside elevator in Wulingyuan.",
            }
        ],
    },
    {
        "id": "liziba-chongqing",
        "title": "Liziba Station — Train Through a 19-Story Apartment",
        "category": "Impossible Engineering",
        "tagline": "Live commuter monorail flying through floors 6–8 of a residential tower in Chongqing.",
        "focus": "impossible_places",
        "agent_persona": "atlas",
        "stops": [
            {
                "query": "Liziba Station, Chongqing, China",
                "lat": 29.5517,
                "lng": 106.5376,
                "note": "Chongqing Rail Transit Line 2 passing directly through a residential building.",
            }
        ],
    },
    {
        "id": "coober-pedy",
        "title": "Coober Pedy — Subterranean Outback City",
        "category": "Human vs. Nature",
        "tagline": "Opal-mining town in South Australia where homes, hotels, and churches live underground.",
        "focus": "human_vs_nature",
        "agent_persona": "lyra",
        "stops": [
            {
                "query": "Coober Pedy, South Australia",
                "lat": -29.0135,
                "lng": 134.7544,
                "note": "Underground desert dugouts built to beat 45°C Outback heat.",
            }
        ],
    },
    {
        "id": "svalbard-seed-vault",
        "title": "Svalbard Global Seed Vault — Arctic Doomsday Fortress",
        "category": "Extreme Infrastructure",
        "tagline": "Humanity's crop backup carved 120m into Arctic permafrost on Spitsbergen, Norway.",
        "focus": "human_vs_nature",
        "agent_persona": "aither",
        "stops": [
            {
                "query": "Svalbard Global Seed Vault, Longyearbyen, Norway",
                "lat": 78.2357,
                "lng": 15.4914,
                "note": "Permafrost vault 1,300km past the Arctic Circle.",
            }
        ],
    },
    {
        "id": "setenil-de-las-bodegas",
        "title": "Setenil de las Bodegas — Town Under a Rock Canyon",
        "category": "Impossible Places",
        "tagline": "Andalusian village built directly underneath a massive overhanging basalt cliff.",
        "focus": "impossible_places",
        "agent_persona": "iris",
        "stops": [
            {
                "query": "Setenil de las Bodegas, Cadiz, Spain",
                "lat": 36.8639,
                "lng": -5.1783,
                "note": "Streets and homes roofed by solid canyon rock.",
            }
        ],
    },
    {
        "id": "millau-viaduct",
        "title": "Millau Viaduct — Highway Above the Clouds",
        "category": "Impossible Engineering",
        "tagline": "343m cable-stayed motorway bridge towering above France's Tarn Gorge.",
        "focus": "human_vs_nature",
        "agent_persona": "atlas",
        "stops": [
            {
                "query": "Millau Viaduct, Aveyron, France",
                "lat": 44.0775,
                "lng": 3.0228,
                "note": "Taller than the Eiffel Tower, spanning the Tarn valley.",
            }
        ],
    },
    {
        "id": "maunsell-sea-forts",
        "title": "Maunsell Sea Forts — Stilted Steel Towers at Sea",
        "category": "Forgotten Megastructures",
        "tagline": "WWII anti-aircraft fortresses standing in the North Sea off the Thames Estuary.",
        "focus": "impossible_places",
        "agent_persona": "hera",
        "stops": [
            {
                "query": "Red Sands Maunsell Sea Forts, Thames Estuary, UK",
                "lat": 51.4481,
                "lng": 0.9692,
                "note": "Clustered 1943 steel towers rising out of open tidal water.",
            }
        ],
    },
    {
        "id": "world-tour-human-vs-nature",
        "title": "World Tour: Human Engineering vs. Nature (3 Stops)",
        "category": "Multi-Stop World Tour",
        "tagline": "Dispatch a squad across China, Spain, and the Arctic to rank the boldest human builds on Earth.",
        "focus": "human_vs_nature",
        "agent_persona": "squad",
        "stops": [
            {
                "query": "Bailong Elevator, Zhangjiajie, China",
                "lat": 29.3547,
                "lng": 110.4337,
                "note": "Cliffside glass megastructure in Hunan.",
            },
            {
                "query": "Setenil de las Bodegas, Spain",
                "lat": 36.8639,
                "lng": -5.1783,
                "note": "Whitewashed streets carved beneath solid rock.",
            },
            {
                "query": "Svalbard Global Seed Vault, Norway",
                "lat": 78.2357,
                "lng": 15.4914,
                "note": "Arctic permafrost fortress.",
            },
        ],
    },
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def _data_root() -> Path:
    env_dir = os.environ.get("SHADOWBROKER_EXPEDITIONS_DIR", "").strip()
    if env_dir:
        root = Path(env_dir)
    else:
        base = Path(os.environ.get("SHADOWBROKER_DATA_DIR", "/app/data"))
        root = base / _EXPEDITIONS_DIR_NAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def _index_path() -> Path:
    return _data_root() / "index.json"


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}.{secrets.token_hex(4)}")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _atomic_write_json(path: Path, obj: Any) -> None:
    raw = json.dumps(obj, indent=2, ensure_ascii=False).encode("utf-8")
    _atomic_write_bytes(path, raw)


def _load_index() -> dict[str, Any]:
    p = _index_path()
    if not p.is_file():
        return {"expeditions": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("expeditions", {})
            return data
    except Exception as exc:
        logger.warning("Failed to load expeditions index: %s", exc)
    return {"expeditions": {}}


def _save_index(idx: dict[str, Any]) -> None:
    _atomic_write_json(_index_path(), idx)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _compute_merkle_root(hashes: list[str]) -> str:
    if not hashes:
        return hashlib.sha256(b"").hexdigest()
    layer = sorted(hashes)
    while len(layer) > 1:
        nxt: list[str] = []
        for i in range(0, len(layer), 2):
            left = layer[i]
            right = layer[i + 1] if i + 1 < len(layer) else left
            nxt.append(hashlib.sha256(f"{left}:{right}".encode("ascii")).hexdigest())
        layer = nxt
    return layer[0]


def _get_signer() -> Any:
    try:
        from routers.aither_comms import _signer
        return _signer
    except Exception:
        return None


def _sign_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    signer = _get_signer()
    if signer is not None and hasattr(signer, "sign_envelope"):
        try:
            return dict(signer.sign_envelope(payload))
        except Exception as exc:
            logger.warning("Ed25519 signer fallback for expedition: %s", exc)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {
        "alg": "sha256-unsigned",
        "scheme": "awseal-v1",
        "key_id": "local-fallback",
        "public_key": None,
        "digest": hashlib.sha256(canonical).hexdigest(),
        "sig": "",
        "verified": False,
    }


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lng2 - lng1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _great_circle_points(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
    steps: int = 24,
) -> list[list[float]]:
    """Return [lng, lat] coordinates along a spherical great-circle path."""
    p1, l1 = math.radians(lat1), math.radians(lng1)
    p2, l2 = math.radians(lat2), math.radians(lng2)
    x1, y1, z1 = math.cos(p1) * math.cos(l1), math.cos(p1) * math.sin(l1), math.sin(p1)
    x2, y2, z2 = math.cos(p2) * math.cos(l2), math.cos(p2) * math.sin(l2), math.sin(p2)
    dot = max(-1.0, min(1.0, x1 * x2 + y1 * y2 + z1 * z2))
    omega = math.acos(dot)
    if omega < 1e-6:
        return [[round(lng1, 5), round(lat1, 5)], [round(lng2, 5), round(lat2, 5)]]
    sin_o = math.sin(omega)
    pts: list[list[float]] = []
    for i in range(steps + 1):
        t = i / steps
        a = math.sin((1.0 - t) * omega) / sin_o
        b = math.sin(t * omega) / sin_o
        x = a * x1 + b * x2
        y = a * y1 + b * y2
        z = a * z1 + b * z2
        lat = math.degrees(math.atan2(z, math.sqrt(x * x + y * y)))
        lng = math.degrees(math.atan2(y, x))
        pts.append([round(lng, 5), round(lat, 5)])
    return pts


# ---------------------------------------------------------------------------
# SSE Real-Time Fanout & Disk Persistence
# ---------------------------------------------------------------------------

def subscribe_expedition(expedition_id: str) -> tuple[asyncio.Queue[dict[str, Any]], Callable[[], None]]:
    """Register an async queue to receive live expedition SSE events."""
    loop = asyncio.get_running_loop()
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
    with _SUBSCRIBERS_LOCK:
        _SUBSCRIBERS.setdefault(expedition_id, []).append((loop, q))

    def _unsub() -> None:
        with _SUBSCRIBERS_LOCK:
            lst = _SUBSCRIBERS.get(expedition_id)
            if lst:
                _SUBSCRIBERS[expedition_id] = [(lp, qq) for lp, qq in lst if qq is not q]
                if not _SUBSCRIBERS[expedition_id]:
                    _SUBSCRIBERS.pop(expedition_id, None)

    return q, _unsub


def _broadcast_event(expedition_id: str, event: dict[str, Any]) -> None:
    with _SUBSCRIBERS_LOCK:
        targets = list(_SUBSCRIBERS.get(expedition_id) or [])
    for loop, q in targets:
        try:
            loop.call_soon_threadsafe(_enqueue_nowait, q, event)
        except Exception:
            pass


def _enqueue_nowait(q: asyncio.Queue[dict[str, Any]], item: dict[str, Any]) -> None:
    try:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        q.put_nowait(item)
    except Exception:
        pass


def _save_expedition_doc(doc: dict[str, Any]) -> None:
    exp_id = str(doc["expedition_id"])
    exp_dir = _data_root() / exp_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(exp_dir / "expedition.json", doc)

    # Compact index summary for fast listing and GeoJSON
    stops = doc.get("stops") or []
    report = doc.get("report") or {}
    summary = {
        "expedition_id": exp_id,
        "title": doc.get("title") or doc.get("destination_label") or exp_id,
        "destination_label": doc.get("destination_label") or "",
        "agent_persona": doc.get("agent_persona") or "aither",
        "agent_name": doc.get("agent_name") or "Aither",
        "agent_color": doc.get("agent_color") or _GLOBE_LAYER_COLOR,
        "focus": doc.get("focus") or "impossible_places",
        "status": doc.get("status") or "queued",
        "phase": doc.get("phase") or "queued",
        "progress_pct": int(doc.get("progress_pct") or 0),
        "created_at": doc.get("created_at") or "",
        "updated_at": doc.get("updated_at") or "",
        "completed_at": doc.get("completed_at") or "",
        "has_audio": bool(doc.get("has_audio")),
        "weather_hold_count": sum(
            1 for s in stops if (s.get("weather") or {}).get("weather_hold_triggered")
        ),
        "stop_count": len(stops),
        "stops_preview": [
            {
                "query": s.get("query") or "",
                "display_name": s.get("display_name") or s.get("query") or "",
                "lat": s.get("lat"),
                "lng": s.get("lng"),
                "country": s.get("country") or "",
                "status": s.get("status") or "pending",
                "pass_count": int(s.get("pass_count") or 1),
                "weather_condition": (s.get("weather") or {}).get("condition") or "",
                "weather_hold": bool((s.get("weather") or {}).get("weather_hold_triggered")),
                "photo_url": ((s.get("photos") or [{}])[0] or {}).get("thumb_url")
                or ((s.get("photos") or [{}])[0] or {}).get("url")
                or "",
            }
            for s in stops
        ],
        "current_position": doc.get("current_position"),
        "origin": doc.get("origin") or _ORIGIN_HQ,
        "headline": report.get("headline") or "",
        "field_verdict": report.get("field_verdict") or "",
        "overall_wonder": (report.get("scores") or {}).get("overall_wonder"),
        "merkle_root": (doc.get("awseal") or {}).get("merkle_root") or "",
        "key_id": (doc.get("awseal") or {}).get("key_id") or "",
        "error": doc.get("error") or "",
    }
    with _LOCK:
        idx = _load_index()
        idx["expeditions"][exp_id] = summary
        # Prune oldest beyond cap
        if len(idx["expeditions"]) > _MAX_EXPEDITIONS:
            ordered = sorted(
                idx["expeditions"].items(),
                key=lambda kv: str(kv[1].get("created_at") or ""),
                reverse=True,
            )
            keep = dict(ordered[:_MAX_EXPEDITIONS])
            idx["expeditions"] = keep
        _save_index(idx)


def _emit_step(
    doc: dict[str, Any],
    *,
    event_type: str,
    phase: str,
    progress_pct: int,
    message: str,
    stop_index: int | None = None,
    detail: dict[str, Any] | None = None,
    position: dict[str, Any] | None = None,
    status: str | None = None,
    persist: bool = True,
) -> None:
    now = _utc_iso()
    doc["phase"] = phase
    doc["progress_pct"] = max(0, min(100, int(progress_pct)))
    doc["updated_at"] = now
    if status:
        doc["status"] = status
    if position is not None:
        doc["current_position"] = position

    ev = {
        "seq": len(doc.get("events") or []) + 1,
        "ts": now,
        "event_type": event_type,
        "phase": phase,
        "progress_pct": doc["progress_pct"],
        "status": doc["status"],
        "stop_index": stop_index,
        "message": message,
        "detail": detail or {},
        "position": doc.get("current_position"),
    }
    doc.setdefault("events", []).append(ev)
    if len(doc["events"]) > 200:
        doc["events"] = doc["events"][-200:]
    if persist:
        _save_expedition_doc(doc)
    _broadcast_event(str(doc["expedition_id"]), ev)


# ---------------------------------------------------------------------------
# Live Real-World Collectors
# ---------------------------------------------------------------------------

def _geocode_place(query: str, lat: float | None = None, lng: float | None = None) -> dict[str, Any]:
    """Resolve place name or reverse-geocode coordinates via OpenStreetMap Nominatim."""
    headers = {"User-Agent": "AitherNet-ShadowBroker-Expedition/1.0 (https://aithernet.aitherium.com)"}
    result: dict[str, Any] = {
        "query": query,
        "display_name": query or (f"{lat:.4f}, {lng:.4f}" if lat is not None and lng is not None else "Unknown Place"),
        "lat": float(lat) if lat is not None else None,
        "lng": float(lng) if lng is not None else None,
        "country": "",
        "region": "",
        "place_type": "",
        "osm_id": None,
        "source": "input",
    }
    try:
        with httpx.Client(timeout=8.0, headers=headers, follow_redirects=True) as client:
            if result["lat"] is None or result["lng"] is None:
                r = client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"q": query, "format": "jsonv2", "limit": 1, "addressdetails": 1},
                )
                if r.status_code == 200 and r.json():
                    top = r.json()[0]
                    addr = top.get("address") or {}
                    result["lat"] = float(top["lat"])
                    result["lng"] = float(top["lon"])
                    result["display_name"] = str(top.get("display_name") or query)[:160]
                    result["country"] = str(addr.get("country") or "")
                    result["region"] = str(
                        addr.get("state") or addr.get("province") or addr.get("region") or addr.get("county") or ""
                    )
                    result["place_type"] = str(top.get("type") or top.get("category") or "")
                    result["osm_id"] = top.get("osm_id")
                    result["source"] = "nominatim_search"
            else:
                r = client.get(
                    "https://nominatim.openstreetmap.org/reverse",
                    params={"lat": result["lat"], "lon": result["lng"], "format": "jsonv2", "zoom": 14, "addressdetails": 1},
                )
                if r.status_code == 200:
                    top = r.json()
                    addr = top.get("address") or {}
                    if not query or query.startswith("Coord "):
                        result["display_name"] = str(top.get("display_name") or result["display_name"])[:160]
                    result["country"] = str(addr.get("country") or "")
                    result["region"] = str(
                        addr.get("state") or addr.get("province") or addr.get("region") or addr.get("county") or ""
                    )
                    result["place_type"] = str(top.get("type") or top.get("category") or "")
                    result["osm_id"] = top.get("osm_id")
                    result["source"] = "nominatim_reverse"
    except Exception as exc:
        logger.debug("Nominatim geocode fallback for %r: %s", query, exc)

    if result["lat"] is None or result["lng"] is None:
        raise ValueError(f"Could not geocode destination {query!r} — try a more specific place name or pick coordinates on the globe.")
    return result


def _collect_live_weather(lat: float, lng: float, *, force_weather_retry: bool = False) -> dict[str, Any]:
    """Fetch live real-time weather, elevation & next clear-sky forecast window via Open-Meteo."""
    weather: dict[str, Any] = {
        "source": "open-meteo",
        "available": False,
        "temp_c": None,
        "feels_like_c": None,
        "wind_kmh": None,
        "wind_gusts_kmh": None,
        "cloud_cover_pct": None,
        "precipitation_mm": None,
        "visibility_km": None,
        "weather_code": None,
        "condition": "Unavailable",
        "is_day": None,
        "elevation_m": None,
        "timezone": "",
        "weather_hold_triggered": False,
        "weather_hold_reason": "",
        "next_clear_window": "",
    }
    try:
        with httpx.Client(timeout=8.0, follow_redirects=True) as client:
            r = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": round(lat, 5),
                    "longitude": round(lng, 5),
                    "current": "temperature_2m,apparent_temperature,is_day,precipitation,weather_code,cloud_cover,wind_speed_10m,wind_gusts_10m",
                    "hourly": "cloud_cover,visibility,precipitation",
                    "forecast_days": 2,
                    "timezone": "auto",
                },
            )
            if r.status_code == 200:
                data = r.json()
                cur = data.get("current") or {}
                hourly = data.get("hourly") or {}
                wcode = cur.get("weather_code")
                vis_list = hourly.get("visibility") or []
                cur_vis_m = vis_list[0] if vis_list else None
                cloud_pct = cur.get("cloud_cover")
                precip = cur.get("precipitation")

                weather.update({
                    "available": True,
                    "temp_c": cur.get("temperature_2m"),
                    "feels_like_c": cur.get("apparent_temperature"),
                    "wind_kmh": cur.get("wind_speed_10m"),
                    "wind_gusts_kmh": cur.get("wind_gusts_10m"),
                    "cloud_cover_pct": cloud_pct,
                    "precipitation_mm": precip,
                    "visibility_km": round(float(cur_vis_m) / 1000.0, 1) if cur_vis_m is not None else None,
                    "weather_code": wcode,
                    "condition": _WMO_WEATHER_CODES.get(int(wcode), f"WMO {wcode}") if wcode is not None else "Unknown",
                    "is_day": bool(cur.get("is_day")) if cur.get("is_day") is not None else None,
                    "elevation_m": data.get("elevation"),
                    "timezone": str(data.get("timezone") or ""),
                })

                # Find next clear-sky hour in 48h forecast
                times = hourly.get("time") or []
                clouds = hourly.get("cloud_cover") or []
                for ts_h, cc in zip(times[1:36], clouds[1:36]):
                    if cc is not None and float(cc) <= 40.0:
                        weather["next_clear_window"] = str(ts_h)
                        break

                reasons: list[str] = []
                if cloud_pct is not None and float(cloud_pct) >= 75.0:
                    reasons.append(f"heavy cloud deck ({int(float(cloud_pct))}%)")
                if precip is not None and float(precip) >= 0.3:
                    reasons.append(f"active precipitation ({precip} mm)")
                if weather["visibility_km"] is not None and float(weather["visibility_km"]) < 5.0:
                    reasons.append(f"low visibility ({weather['visibility_km']} km)")
                if wcode is not None and int(wcode) >= 51:
                    reasons.append(f"adverse weather ({weather['condition']})")
                if force_weather_retry and not reasons:
                    reasons.append("operator-requested weather-resilience return pass")

                if reasons:
                    weather["weather_hold_triggered"] = True
                    weather["weather_hold_reason"] = ", ".join(reasons)
    except Exception as exc:
        logger.debug("Open-Meteo fetch failed for %.4f,%.4f: %s", lat, lng, exc)
        if force_weather_retry:
            weather["weather_hold_triggered"] = True
            weather["weather_hold_reason"] = "live weather telemetry unreachable — executing alternate-sensor pass"
    return weather


def _extract_lat_lng(item: dict[str, Any]) -> tuple[float, float] | None:
    if not isinstance(item, dict):
        return None
    lat = item.get("lat", item.get("latitude"))
    lng = item.get("lng", item.get("lon", item.get("longitude")))
    if lat is None or lng is None:
        coords = item.get("coordinates")
        if isinstance(coords, (list, tuple)) and len(coords) >= 2:
            lng, lat = coords[0], coords[1]
    try:
        if lat is None or lng is None:
            return None
        la, lo = float(lat), float(lng)
        if -90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0:
            return la, lo
    except (TypeError, ValueError):
        return None
    return None


def _scan_layer(items: Any, lat: float, lng: float, radius_km: float) -> list[tuple[float, dict[str, Any]]]:
    if not isinstance(items, list):
        return []
    hits: list[tuple[float, dict[str, Any]]] = []
    for obj in items:
        pt = _extract_lat_lng(obj)
        if pt is None:
            continue
        d = _haversine_km(lat, lng, pt[0], pt[1])
        if d <= radius_km:
            hits.append((d, obj))
    hits.sort(key=lambda x: x[0])
    return hits


def _collect_shadowbroker_sensors(lat: float, lng: float, radius_km: float = 120.0) -> dict[str, Any]:
    """Query ShadowBroker's real-time geospatial intelligence layers around the target."""
    counts: dict[str, int] = {}
    nearest_cctv: list[dict[str, Any]] = []
    nearest_flights: list[dict[str, Any]] = []
    nearest_power: list[dict[str, Any]] = []
    nearest_events: list[dict[str, Any]] = []
    total_mw = 0.0

    try:
        from services.fetchers._store import get_latest_data_subset_refs

        snap = get_latest_data_subset_refs(
            "cctv",
            "commercial_flights",
            "military_flights",
            "ships",
            "satellites",
            "earthquakes",
            "firms_fires",
            "power_plants",
            "datacenters",
            "military_bases",
            "airports",
            "news",
            "gdelt",
            "liveuamap",
            "telegram_osint",
            "sigint",
            "internet_outages",
        )

        # Adaptive wider scan for satellites (orbital footprints are ~600km)
        sat_hits = _scan_layer(snap.get("satellites"), lat, lng, max(radius_km, 650.0))
        cctv_hits = _scan_layer(snap.get("cctv"), lat, lng, radius_km)
        fl_hits = _scan_layer(snap.get("commercial_flights"), lat, lng, radius_km)
        mfl_hits = _scan_layer(snap.get("military_flights"), lat, lng, max(radius_km, 250.0))
        ship_hits = _scan_layer(snap.get("ships"), lat, lng, radius_km)
        eq_hits = _scan_layer(snap.get("earthquakes"), lat, lng, max(radius_km, 250.0))
        fire_hits = _scan_layer(snap.get("firms_fires"), lat, lng, radius_km)
        pp_hits = _scan_layer(snap.get("power_plants"), lat, lng, radius_km)
        dc_hits = _scan_layer(snap.get("datacenters"), lat, lng, radius_km)
        mil_hits = _scan_layer(snap.get("military_bases"), lat, lng, radius_km)
        air_hits = _scan_layer(snap.get("airports"), lat, lng, radius_km)
        news_hits = _scan_layer(snap.get("news"), lat, lng, max(radius_km, 250.0))
        gdelt_hits = _scan_layer(snap.get("gdelt"), lat, lng, max(radius_km, 250.0))
        liveua_hits = _scan_layer(snap.get("liveuamap"), lat, lng, max(radius_km, 250.0))
        sig_hits = _scan_layer(snap.get("sigint"), lat, lng, radius_km)
        outage_hits = _scan_layer(snap.get("internet_outages"), lat, lng, max(radius_km, 300.0))
        tg_raw = snap.get("telegram_osint")
        tg_list = tg_raw.get("posts", []) if isinstance(tg_raw, dict) else []
        tg_hits = _scan_layer(tg_list, lat, lng, max(radius_km, 250.0))

        counts = {
            "cctv": len(cctv_hits),
            "commercial_flights": len(fl_hits),
            "military_flights": len(mfl_hits),
            "ships": len(ship_hits),
            "satellites": len(sat_hits),
            "earthquakes": len(eq_hits),
            "firms_fires": len(fire_hits),
            "power_plants": len(pp_hits),
            "datacenters": len(dc_hits),
            "military_bases": len(mil_hits),
            "airports": len(air_hits),
            "news": len(news_hits),
            "gdelt": len(gdelt_hits),
            "liveuamap": len(liveua_hits),
            "telegram_osint": len(tg_hits),
            "sigint": len(sig_hits),
            "internet_outages": len(outage_hits),
        }

        for d, c in cctv_hits[:6]:
            nearest_cctv.append({
                "name": str(c.get("name") or c.get("location") or c.get("city") or "Live Camera")[:90],
                "dist_km": round(d, 1),
                "source": str(c.get("source") or "cctv"),
                "url": str(c.get("media_url") or c.get("url") or c.get("stream_url") or "")[:300],
            })

        for d, f in (mfl_hits[:3] + fl_hits[:5])[:6]:
            nearest_flights.append({
                "callsign": str(f.get("callsign") or f.get("flight") or f.get("icao24") or "AIRCRAFT").strip(),
                "model": str(f.get("model") or f.get("aircraft_type") or ""),
                "alt_ft": f.get("alt_baro") or f.get("altitude"),
                "dist_km": round(d, 1),
                "military": f in [x[1] for x in mfl_hits[:3]],
            })

        for d, p in pp_hits:
            try:
                mw = float(p.get("capacity_mw") or 0.0)
            except (TypeError, ValueError):
                mw = 0.0
            total_mw += mw
            if len(nearest_power) < 5:
                nearest_power.append({
                    "name": str(p.get("name") or "Power Plant")[:80],
                    "fuel_type": str(p.get("fuel_type") or "Other"),
                    "capacity_mw": round(mw, 1),
                    "dist_km": round(d, 1),
                })

        for layer_name, hits in (
            ("earthquake", eq_hits[:3]),
            ("liveuamap", liveua_hits[:3]),
            ("news", news_hits[:3]),
            ("gdelt", gdelt_hits[:3]),
            ("telegram", tg_hits[:2]),
        ):
            for d, ev in hits:
                title = str(ev.get("title") or ev.get("place") or ev.get("name") or layer_name)[:140]
                nearest_events.append({
                    "layer": layer_name,
                    "title": title,
                    "dist_km": round(d, 1),
                    "url": str(ev.get("url") or ev.get("link") or "")[:300],
                })
    except Exception as exc:
        logger.warning("ShadowBroker live sensor scan partial/unavailable: %s", exc)

    return {
        "radius_km": radius_km,
        "counts": counts,
        "total_capacity_mw": round(total_mw, 1),
        "nearest_cctv": nearest_cctv,
        "nearest_flights": nearest_flights,
        "nearest_power": nearest_power,
        "nearest_events": nearest_events[:10],
    }


def _collect_wikipedia_and_photos(query: str, lat: float, lng: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Query Wikipedia Geosearch + OpenSearch + REST summary API for verified facts and photos."""
    headers = {"User-Agent": "AitherNet-ShadowBroker-Expedition/1.0 (https://aithernet.aitherium.com)"}
    articles: list[dict[str, Any]] = []
    photos: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    seen_imgs: set[str] = set()

    def _add_article(title: str, dist_m: float | None = None) -> None:
        clean_t = title.strip()
        if not clean_t or clean_t.lower() in seen_titles or len(articles) >= 6:
            return
        seen_titles.add(clean_t.lower())
        try:
            slug = clean_t.replace(" ", "_")
            r = client.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{httpx.URL(slug)}")
            if r.status_code != 200:
                return
            data = r.json()
            extract = str(data.get("extract") or "").strip()
            if not extract:
                return
            page_url = str((data.get("content_urls") or {}).get("desktop", {}).get("page") or "")
            thumb = (data.get("thumbnail") or {}).get("source") or ""
            orig = (data.get("originalimage") or {}).get("source") or thumb
            articles.append({
                "title": str(data.get("title") or clean_t),
                "description": str(data.get("description") or ""),
                "extract": extract[:700],
                "url": page_url,
                "dist_km": round(dist_m / 1000.0, 2) if dist_m is not None else None,
            })
            if orig and orig not in seen_imgs:
                seen_imgs.add(orig)
                photos.append({
                    "title": str(data.get("title") or clean_t),
                    "url": orig,
                    "thumb_url": thumb or orig,
                    "source": "Wikimedia Commons / Wikipedia",
                    "page_url": page_url,
                })
        except Exception:
            pass

    try:
        with httpx.Client(timeout=8.0, headers=headers, follow_redirects=True) as client:
            # 1) Direct title search from place query
            short_q = query.split(",")[0].strip() if query else ""
            if short_q and not short_q.startswith("Coord "):
                r_s = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": query[:100],
                        "srlimit": 3,
                        "format": "json",
                    },
                )
                if r_s.status_code == 200:
                    for hit in (r_s.json().get("query") or {}).get("search") or []:
                        _add_article(str(hit.get("title") or ""))

            # 2) Exact coordinate Wikipedia geosearch (10 km radius)
            r_g = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "list": "geosearch",
                    "gscoord": f"{lat:.5f}|{lng:.5f}",
                    "gsradius": 10000,
                    "gslimit": 6,
                    "format": "json",
                },
            )
            if r_g.status_code == 200:
                for hit in (r_g.json().get("query") or {}).get("geosearch") or []:
                    _add_article(str(hit.get("title") or ""), dist_m=hit.get("dist"))

            # 3) Wikimedia Commons geotagged photos near coordinate
            r_c = client.get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "geosearch",
                    "ggsprimary": "all",
                    "ggsnamespace": 6,
                    "ggsradius": 8000,
                    "ggscoord": f"{lat:.5f}|{lng:.5f}",
                    "ggslimit": 6,
                    "prop": "imageinfo",
                    "iiprop": "url",
                    "iiurlwidth": 640,
                    "format": "json",
                },
            )
            if r_c.status_code == 200:
                pages = ((r_c.json().get("query") or {}).get("pages") or {}).values()
                for pg in pages:
                    infos = pg.get("imageinfo") or []
                    if not infos:
                        continue
                    ii = infos[0]
                    url = str(ii.get("url") or "")
                    thumb = str(ii.get("thumburl") or url)
                    if not url or url in seen_imgs or url.lower().endswith((".svg", ".ogg", ".ogv", ".webm", ".pdf")):
                        continue
                    seen_imgs.add(url)
                    clean_title = str(pg.get("title") or "Field Photo").replace("File:", "").rsplit(".", 1)[0][:90]
                    photos.append({
                        "title": clean_title,
                        "url": url,
                        "thumb_url": thumb,
                        "source": "Wikimedia Commons Geo",
                        "page_url": str(ii.get("descriptionurl") or url),
                    })
                    if len(photos) >= 8:
                        break
    except Exception as exc:
        logger.debug("Wikipedia/Commons recon partial for %r: %s", query, exc)

    return articles, photos[:8]


def _collect_osm_landmarks(lat: float, lng: float, radius_m: int = 8000) -> list[dict[str, Any]]:
    """Query OpenStreetMap Overpass API for physical engineering & natural landmarks near target."""
    landmarks: list[dict[str, Any]] = []
    q = f"""
[out:json][timeout:6];
(
  node["tourism"~"attraction|viewpoint|museum"](around:{radius_m},{lat:.5f},{lng:.5f});
  node["man_made"~"tower|bridge|observatory|lighthouse|tunnel|bunker"](around:{radius_m},{lat:.5f},{lng:.5f});
  node["natural"~"peak|cliff|cave_entrance|waterfall|gorge|arch"](around:{radius_m},{lat:.5f},{lng:.5f});
  node["historic"~"monument|castle|ruins|fort"](around:{radius_m},{lat:.5f},{lng:.5f});
);
out 20;
"""
    seen: set[str] = set()
    try:
        with httpx.Client(
            timeout=9.0,
            headers={"User-Agent": "AitherNet-ShadowBroker-Expedition/1.0"},
        ) as client:
            r = client.post("https://overpass-api.de/api/interpreter", data={"data": q})
            if r.status_code == 200:
                for el in (r.json().get("elements") or []):
                    tags = el.get("tags") or {}
                    name = str(tags.get("name:en") or tags.get("name") or "").strip()
                    if not name or name.lower() in seen:
                        continue
                    seen.add(name.lower())
                    c_lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
                    c_lng = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
                    dist_km = _haversine_km(lat, lng, float(c_lat), float(c_lng)) if c_lat is not None and c_lng is not None else None
                    cat = (
                        tags.get("man_made")
                        or tags.get("historic")
                        or tags.get("natural")
                        or tags.get("tourism")
                        or tags.get("building")
                        or "landmark"
                    )
                    landmarks.append({
                        "name": name[:100],
                        "category": str(cat),
                        "lat": round(float(c_lat), 5) if c_lat is not None else None,
                        "lng": round(float(c_lng), 5) if c_lng is not None else None,
                        "dist_km": round(dist_km, 2) if dist_km is not None else None,
                    })
    except Exception as exc:
        logger.debug("OSM Overpass recon partial for %.4f,%.4f: %s", lat, lng, exc)

    landmarks.sort(key=lambda x: x["dist_km"] if x.get("dist_km") is not None else 9999.0)
    return landmarks[:14]


def _collect_aither_search(query: str, focus: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Query sovereign AitherSearch (:8114) for deep eyewitness, engineering, and visual intel."""
    search_url = os.environ.get("AITHER_SEARCH_URL", "https://aither-search:8114").strip().rstrip("/")
    results: list[dict[str, Any]] = []
    extra_photos: list[dict[str, Any]] = []

    focus_suffix = {
        "human_vs_nature": "engineering architecture how it was built",
        "impossible_places": "remarkable facts engineering visitor experience",
        "urban_marvel": "urban infrastructure architecture facts",
        "natural_wonder": "geology climate terrain facts",
    }.get(focus, "facts architecture geography")

    try:
        with httpx.Client(timeout=10.0, verify=False) as client:
            r = client.post(
                f"{search_url}/search/quick",
                json={"query": f"{query} {focus_suffix}", "limit": 6},
            )
            if r.status_code == 200:
                payload = r.json()
                for item in (payload.get("results") or [])[:6]:
                    results.append({
                        "title": str(item.get("title") or "Web Intel")[:140],
                        "url": str(item.get("url") or "")[:300],
                        "snippet": str(item.get("snippet") or item.get("content") or "")[:340],
                        "source": "AitherSearch",
                    })
            r_img = client.post(
                f"{search_url}/search/images",
                json={"query": query, "limit": 4},
            )
            if r_img.status_code == 200:
                img_payload = r_img.json()
                for item in (img_payload.get("results") or img_payload.get("images") or [])[:4]:
                    u = str(item.get("image_url") or item.get("url") or item.get("src") or "")
                    if u.startswith("http"):
                        extra_photos.append({
                            "title": str(item.get("title") or query)[:90],
                            "url": u,
                            "thumb_url": str(item.get("thumbnail") or u),
                            "source": "AitherSearch Images",
                            "page_url": str(item.get("source_url") or u),
                        })
    except Exception as exc:
        logger.debug("AitherSearch query fallback for %r: %s", query, exc)

    return results, extra_photos


def _run_microsec_field_check(stop: dict[str, Any], exp_id: str) -> dict[str, Any]:
    """Run ShadowBroker's 14.8 KB zero-libc awzeal_microsec binary over the stop's field telemetry."""
    try:
        from services.microsec_swarm import inspect_microsec_binary, invoke_microsec_binary

        info = inspect_microsec_binary()
        if not info.get("available"):
            return {"available": False, "note": "awzeal_microsec binary unavailable"}
        counts = (stop.get("sensors") or {}).get("counts") or {}
        w = stop.get("weather") or {}
        payload = {
            "advisory_id": f"{exp_id}-{stop.get('index', 0)}",
            "type": "observed-data",
            "severity": "high" if (counts.get("liveuamap", 0) > 0 or counts.get("earthquakes", 0) > 1) else "low",
            "title": f"Field Recon {stop.get('display_name') or stop.get('query')}",
            "description": (
                f"lat={stop.get('lat')} lng={stop.get('lng')} weather={w.get('condition')} "
                f"clouds={w.get('cloud_cover_pct')} flights={counts.get('commercial_flights', 0)} "
                f"cctv={counts.get('cctv', 0)} fires={counts.get('firms_fires', 0)} "
                f"earthquakes={counts.get('earthquakes', 0)}"
            ),
            "confidence": 90,
        }
        verdict = invoke_microsec_binary(
            payload,
            agent_id=f"explorer-{exp_id[-6:]}-{stop.get('index', 0):02d}",
            plane="expedition",
            prev_mem_hash="genesis",
        )
        return {
            "available": True,
            "agent_id": verdict.get("agent_id"),
            "did": verdict.get("did"),
            "risk_score": verdict.get("risk_score"),
            "severity": verdict.get("severity"),
            "exec_us": verdict.get("exec_us"),
            "proof_sha256": verdict.get("proof_sha256"),
        }
    except Exception as exc:
        return {"available": False, "note": str(exc)[:140]}


# ---------------------------------------------------------------------------
# Local Sovereign LLM Field Report Synthesis (aitherzeal-35b via MicroScheduler)
# ---------------------------------------------------------------------------

def _pick_local_model(micro_url: str) -> str:
    preferred = ("aitherzeal-35b", "aitherzeal-35b-5090", "aitherzeal-35b-dgx", "bonsai2.5-27b", "bonsai2-27b")
    try:
        with httpx.Client(timeout=3.0, verify=False) as client:
            r = client.get(f"{micro_url}/v1/models")
            if r.status_code == 200:
                models = r.json().get("data") or []
                avail = {
                    m.get("id"): m.get("aither") or {}
                    for m in models
                    if (m.get("aither") or {}).get("available")
                }
                for cand in preferred:
                    if cand in avail:
                        return cand
                if avail:
                    return next(iter(avail.keys()))
    except Exception:
        pass
    return os.environ.get("SHADOWBROKER_EXPEDITION_LLM_MODEL", "aitherzeal-35b")


def _deterministic_report_fallback(doc: dict[str, Any], engine_label: str = "deterministic-field-compiler") -> dict[str, Any]:
    stops = doc.get("stops") or []
    first = stops[0] if stops else {}
    dest_name = doc.get("title") or first.get("display_name") or first.get("query") or "Target Location"
    total_flights = sum(int(((s.get("sensors") or {}).get("counts") or {}).get("commercial_flights", 0)) for s in stops)
    total_cctv = sum(int(((s.get("sensors") or {}).get("counts") or {}).get("cctv", 0)) for s in stops)
    total_sats = sum(int(((s.get("sensors") or {}).get("counts") or {}).get("satellites", 0)) for s in stops)
    total_landmarks = sum(len(s.get("landmarks") or []) for s in stops)
    total_photos = sum(len(s.get("photos") or []) for s in stops)
    holds = [s for s in stops if (s.get("weather") or {}).get("weather_hold_triggered")]

    wiki_snippets = []
    for s in stops:
        for a in (s.get("wikipedia") or [])[:2]:
            wiki_snippets.append(f"{a.get('title')}: {(a.get('extract') or '')[:220]}")

    first_w = first.get("weather") or {}
    exec_dispatch = (
        f"Autonomous field agent {doc.get('agent_name', 'Aither')} completed a {len(stops)}-stop reconnaissance "
        f"mission covering {dest_name}. Across the target zone, ShadowBroker sensors recorded {total_flights} overhead "
        f"flights, {total_cctv} nearby public cameras, {total_sats} passing orbital assets, {total_landmarks} mapped "
        f"ground landmarks, and {total_photos} verified visual captures."
    )
    if wiki_snippets:
        exec_dispatch += "\n\nField context confirmed on site: " + " | ".join(wiki_snippets[:2])

    human_vs_nature = (
        f"At {dest_name}, human engineering confronts terrain and climate head-on: "
        f"elevation stands at {first.get('elevation_m') if first.get('elevation_m') is not None else 'measured'}m "
        f"with {total_landmarks} distinct structural and natural features mapped around the target perimeter."
    )

    if holds:
        hold_reasons = "; ".join(
            f"{s.get('display_name') or s.get('query')}: {(s.get('weather') or {}).get('weather_hold_reason', 'adverse weather')}"
            for s in holds
        )
        weather_story = (
            f"Pass 1 encountered adverse real-world conditions ({hold_reasons}). Rather than returning empty-handed, "
            f"the agent logged a Weather Hold and executed Pass 2 — compensating with clear-sky archival photography, "
            f"live ShadowBroker sensor telemetry, and ground eyewitness intel."
        )
    else:
        weather_story = (
            f"Live Open-Meteo telemetry on arrival reported {first_w.get('condition', 'observed conditions')} "
            f"at {first_w.get('temp_c', '—')}°C with {first_w.get('cloud_cover_pct', '—')}% cloud cover and "
            f"{first_w.get('visibility_km', '—')} km visibility — enabling clean Pass 1 completion."
        )

    highlights: list[dict[str, str]] = []
    for s in stops:
        for lm in (s.get("landmarks") or [])[:3]:
            highlights.append({
                "category": "LANDMARK",
                "title": str(lm.get("name") or "Structure"),
                "detail": f"Mapped {lm.get('category', 'poi')} at {lm.get('dist_km', 0)} km from expedition waypoint.",
                "evidence_source": "OpenStreetMap Overpass",
            })
        for w_item in (s.get("web_intel") or [])[:2]:
            highlights.append({
                "category": "EYEWITNESS",
                "title": str(w_item.get("title") or "Field Source")[:90],
                "detail": str(w_item.get("snippet") or "")[:220],
                "evidence_source": str(w_item.get("url") or "AitherSearch"),
            })

    eng_score = min(98, max(55, 65 + total_landmarks * 2 + (10 if doc.get("focus") == "human_vs_nature" else 0)))
    nat_score = min(98, max(50, 60 + (15 if (first.get("elevation_m") or 0) > 400 else 5) + (10 if holds else 0)))
    rem_score = min(95, max(35, 85 - min(45, total_cctv * 2)))
    act_score = min(98, max(20, 25 + total_flights * 2 + total_cctv * 3 + total_sats))
    wonder = int(round((eng_score * 0.35 + nat_score * 0.30 + rem_score * 0.15 + act_score * 0.20)))

    return {
        "headline": f"Field Report: {dest_name}",
        "subtitle": f"{len(stops)}-stop autonomous AitherNet reconnaissance · {'Return Pass Weather Adaptation' if holds else 'Pass 1 Verified'}",
        "field_verdict": "WEATHER-TESTED DISPATCH" if holds else "IMPOSSIBLE PLACE VERIFIED",
        "executive_dispatch": exec_dispatch,
        "human_vs_nature": human_vs_nature,
        "weather_story": weather_story,
        "scores": {
            "overall_wonder": wonder,
            "engineering_audacity": eng_score,
            "natural_drama": nat_score,
            "remoteness": rem_score,
            "live_activity": act_score,
        },
        "chapters": [
            {
                "title": "01 · Dispatch & Great-Circle Approach",
                "body": f"Dispatched {doc.get('agent_name', 'Aither')} from Aitherium Command HQ across {round(sum(float(s.get('transit_km') or 0) for s in stops), 1):,} km to lock onto {dest_name}.",
            },
            {
                "title": "02 · Arrival & Weather Journal",
                "body": weather_story,
            },
            {
                "title": "03 · Ground Landmarks & Live Sensor Grid",
                "body": f"Cataloged {total_landmarks} OSM structures/natural features alongside {total_flights} overhead flights, {total_cctv} CCTV feeds, and {total_photos} visual captures.",
            },
            {
                "title": "04 · Verdict: Human Engineering vs. Nature",
                "body": human_vs_nature,
            },
        ],
        "field_highlights": highlights[:8],
        "voice_script": (
            f"AitherNet field dispatch complete for {dest_name}. "
            f"{'Adverse weather triggered a return pass, which we turned into multi-sensor proof. ' if holds else ''}"
            f"We mapped {total_landmarks} landmarks, tracked {total_flights} aircraft overhead, and sealed the full report with Ed25519 custody."
        ),
        "synthesis_model": engine_label,
    }


def _synthesize_expedition_report(doc: dict[str, Any]) -> dict[str, Any]:
    """Synthesize vivid, grounded Field Report via sovereign local aitherzeal-35b ($0)."""
    micro_url = os.environ.get("AITHER_MICROSCHEDULER_URL", "https://aitheros-microscheduler:8150").strip().rstrip("/")
    model = _pick_local_model(micro_url)

    compact_stops = []
    for s in doc.get("stops") or []:
        compact_stops.append({
            "place": s.get("display_name") or s.get("query"),
            "lat": s.get("lat"),
            "lng": s.get("lng"),
            "country": s.get("country"),
            "elevation_m": s.get("elevation_m"),
            "transit_km": s.get("transit_km"),
            "pass_count": s.get("pass_count", 1),
            "weather": s.get("weather"),
            "sensor_counts": (s.get("sensors") or {}).get("counts"),
            "power_mw": (s.get("sensors") or {}).get("total_capacity_mw"),
            "nearest_flights": ((s.get("sensors") or {}).get("nearest_flights") or [])[:4],
            "nearest_cctv": ((s.get("sensors") or {}).get("nearest_cctv") or [])[:4],
            "landmarks": (s.get("landmarks") or [])[:8],
            "wikipedia": [
                {"title": a.get("title"), "extract": (a.get("extract") or "")[:320]}
                for a in (s.get("wikipedia") or [])[:3]
            ],
            "web_intel": [
                {"title": w.get("title"), "snippet": (w.get("snippet") or "")[:220], "url": w.get("url")}
                for w in (s.get("web_intel") or [])[:4]
            ],
            "photo_count": len(s.get("photos") or []),
        })

    prompt = (
        "You are an elite field correspondent and geospatial engineer writing an AitherNet / ShadowBroker "
        "Autonomous World Expedition Report inspired by documentary exploration of 'Impossible Places' "
        "and 'Human Engineering vs. Nature'.\n"
        "STRICT RULES:\n"
        "1. Use ONLY the verified live evidence provided below — NEVER invent measurements, names, or weather.\n"
        "2. Write with crisp, vivid, documentary storytelling — zero corporate fluff.\n"
        "3. Explicitly highlight Human Engineering vs. Nature AND weave any real weather hold / return pass into the story.\n"
        "4. Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        '  "headline": "punchy documentary title",\n'
        '  "subtitle": "one-line field hook",\n'
        '  "field_verdict": "2-4 word uppercase verdict e.g. ENGINEERING MARVEL or WEATHER-TESTED DISPATCH",\n'
        '  "executive_dispatch": "2 crisp paragraphs summarizing what the agent actually found",\n'
        '  "human_vs_nature": "1-2 paragraphs answering how human engineering confronts nature here",\n'
        '  "weather_story": "1 paragraph on real conditions and any Pass 2 weather adaptation",\n'
        '  "scores": {"overall_wonder": 0-100, "engineering_audacity": 0-100, "natural_drama": 0-100, "remoteness": 0-100, "live_activity": 0-100},\n'
        '  "chapters": [{"title": "01 · ...", "body": "..."}, {"title": "02 · ...", "body": "..."}, {"title": "03 · ...", "body": "..."}, {"title": "04 · ...", "body": "..."}],\n'
        '  "field_highlights": [{"category": "ENGINEERING|NATURE|SENSOR|WEATHER|EYEWITNESS", "title": "...", "detail": "...", "evidence_source": "..."}],\n'
        '  "voice_script": "2-3 punchy spoken sentences for the audio field dispatch (plain English, no markdown)"\n'
        "}\n\n"
        f"EXPEDITION CONTEXT:\n"
        f"Title: {doc.get('title')}\n"
        f"Agent: {doc.get('agent_name')} ({doc.get('agent_persona')})\n"
        f"Focus: {doc.get('focus')}\n"
        f"Mission Brief: {doc.get('mission_brief')}\n\n"
        f"VERIFIED LIVE EVIDENCE:\n{json.dumps(compact_stops, ensure_ascii=False)[:4200]}"
    )

    try:
        with httpx.Client(timeout=60.0, verify=False) as client:
            r = client.post(
                f"{micro_url}/v1/chat/completions",
                headers={
                    "X-Priority": "critical",
                    "X-Caller-Priority": "0",
                },
                json={
                    "model": model,
                    "priority": "interactive",
                    "temperature": 0.3,
                    "max_tokens": 2048,
                    "response_format": {"type": "json_object"},
                    "chat_template_kwargs": {"enable_thinking": False},
                    "messages": [
                        {
                            "role": "system",
                            "content": "Return a single valid RFC 8259 JSON object only. Escape all internal quotes and newlines cleanly. Keep each string concise (2-4 sentences).",
                        },
                        {"role": "user", "content": prompt},
                    ],
                },
            )
            if r.status_code == 200:
                content = str(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if content.startswith("```"):
                    content = re.sub(r"^```[a-zA-Z0-9]*\s*", "", content)
                    content = re.sub(r"\s*```$", "", content)
                start = content.find("{")
                end = content.rfind("}")
                if start >= 0 and end > start:
                    raw_json = content[start : end + 1]
                    try:
                        parsed = json.loads(raw_json, strict=False)
                    except json.JSONDecodeError:
                        # Clean trailing commas before } or ]
                        cleaned_json = re.sub(r",\s*([}\]])", r"\1", raw_json)
                        parsed = json.loads(cleaned_json, strict=False)
                    if isinstance(parsed, dict) and parsed.get("executive_dispatch"):
                        base = _deterministic_report_fallback(doc, engine_label=model)
                        merged = {**base, **parsed, "synthesis_model": model}
                        if isinstance(parsed.get("scores"), dict):
                            merged["scores"] = {
                                k: max(0, min(100, int(parsed["scores"].get(k, base["scores"][k]) or 0)))
                                for k in base["scores"]
                            }
                        return merged
    except Exception as exc:
        logger.warning("Local LLM expedition synthesis fallback (%s): %s", model, exc)

    return _deterministic_report_fallback(doc, engine_label="deterministic-fallback")


def _synthesize_voice_dispatch(script_text: str, voice: str = "chatterbox:aither") -> bytes:
    """Synthesize optional spoken field dispatch via AitherVoice (:8084)."""
    cleaned = str(script_text or "").strip()
    if not cleaned:
        return b""
    voice_url = os.environ.get("AITHER_VOICE_URL", "https://aitheros-perceptionmedia:8084/voice/synthesize").strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    chunks: list[str] = []
    cur = ""
    for sent in sentences:
        if cur and len(cur) + 1 + len(sent) > 200:
            chunks.append(cur)
            cur = sent
        else:
            cur = f"{cur} {sent}".strip() if cur else sent
    if cur:
        chunks.append(cur)

    parts: list[bytes] = []
    try:
        with httpx.Client(timeout=45.0, verify=False) as client:
            for chunk in chunks[:4]:
                r = client.post(
                    voice_url,
                    json={
                        "text": chunk,
                        "voice": voice,
                        "format": "mp3",
                        "return_base64": True,
                        "speed": 1.0,
                        "max_rerolls": 1,
                    },
                )
                if r.status_code == 200:
                    data = r.json()
                    if data.get("success") and data.get("audio_base64"):
                        parts.append(base64.b64decode(str(data["audio_base64"])))
    except Exception as exc:
        logger.debug("Voice dispatch skipped: %s", exc)
        return b""
    return b"".join(parts)


def _sync_expedition_globe_pins() -> dict[str, Any]:
    """Project active and delivered expeditions onto ShadowBroker's AI Intel globe layer."""
    try:
        from services import ai_pin_store

        layers = ai_pin_store.get_layers()
        layer = next((l for l in layers if l.get("name") == _GLOBE_LAYER_NAME), None)
        if layer is None:
            layer = ai_pin_store.create_layer(
                name=_GLOBE_LAYER_NAME,
                description="Autonomous AitherNet World Agent Expeditions & delivered field reports",
                source="shadowbroker.expeditions",
                color=_GLOBE_LAYER_COLOR,
            )
        layer_id = layer["id"]
        with _LOCK:
            idx = _load_index()
            items = list((idx.get("expeditions") or {}).values())

        pins: list[dict[str, Any]] = []
        for meta in items[:40]:
            for st in meta.get("stops_preview") or []:
                lat = st.get("lat")
                lng = st.get("lng")
                if lat is None or lng is None:
                    continue
                pins.append({
                    "lat": float(lat),
                    "lng": float(lng),
                    "label": f"[{meta.get('agent_name', 'Aither')}] {st.get('display_name') or st.get('query')}"[:80],
                    "category": "expedition",
                    "color": str(meta.get("agent_color") or _GLOBE_LAYER_COLOR),
                    "description": (
                        f"{meta.get('headline') or meta.get('title')} | "
                        f"Status: {str(meta.get('status', '')).upper()} ({meta.get('progress_pct', 0)}%) | "
                        f"Weather: {st.get('weather_condition') or 'checked'}"
                    )[:1500],
                    "source": "shadowbroker.expeditions",
                    "confidence": 0.92,
                    "metadata": {
                        "expedition_id": meta.get("expedition_id"),
                        "status": meta.get("status"),
                        "field_verdict": meta.get("field_verdict"),
                    },
                })
        count = ai_pin_store.replace_layer_pins(layer_id, pins)
        return {"synced": True, "layer_id": layer_id, "pin_count": count}
    except Exception as exc:
        logger.debug("Expedition globe pin sync skipped: %s", exc)
        return {"synced": False, "error": str(exc)}


def _emit_flux_sync(event_type: str, payload: dict[str, Any]) -> None:
    flux_url = str(os.environ.get("AITHER_FLUX_URL", "http://aither-flux:8117") or "").strip().rstrip("/")
    if not flux_url:
        return
    try:
        with httpx.Client(timeout=2.0) as client:
            client.post(
                f"{flux_url}/emit",
                json={"source": "shadowbroker.expeditions", "event_type": event_type, "payload": payload},
            )
    except Exception:
        pass


def _build_expedition_geojson_single(doc: dict[str, Any]) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    origin = doc.get("origin") or _ORIGIN_HQ
    stops = doc.get("stops") or []
    prev_lat, prev_lng = float(origin["lat"]), float(origin["lng"])
    color = str(doc.get("agent_color") or _GLOBE_LAYER_COLOR)

    for idx, st in enumerate(stops):
        if st.get("lat") is None or st.get("lng") is None:
            continue
        lat, lng = float(st["lat"]), float(st["lng"])
        arc = _great_circle_points(prev_lat, prev_lng, lat, lng, steps=28)
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": arc},
            "properties": {
                "kind": "expedition_route",
                "expedition_id": doc.get("expedition_id"),
                "stop_index": idx,
                "status": doc.get("status"),
                "color": color,
                "label": st.get("display_name") or st.get("query") or "",
            },
        })
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lng, lat]},
            "properties": {
                "kind": "expedition_stop",
                "expedition_id": doc.get("expedition_id"),
                "title": doc.get("title"),
                "stop_index": idx,
                "label": st.get("display_name") or st.get("query") or "",
                "status": st.get("status") or doc.get("status"),
                "progress_pct": doc.get("progress_pct", 0),
                "agent_name": doc.get("agent_name"),
                "color": color,
                "weather_hold": bool((st.get("weather") or {}).get("weather_hold_triggered")),
                "field_verdict": (doc.get("report") or {}).get("field_verdict") or "",
            },
        })
        prev_lat, prev_lng = lat, lng

    pos = doc.get("current_position")
    if isinstance(pos, dict) and pos.get("lat") is not None and pos.get("lng") is not None:
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(pos["lng"]), float(pos["lat"])]},
            "properties": {
                "kind": "expedition_agent",
                "expedition_id": doc.get("expedition_id"),
                "title": doc.get("title"),
                "agent_name": doc.get("agent_name"),
                "status": doc.get("status"),
                "phase": doc.get("phase"),
                "progress_pct": doc.get("progress_pct", 0),
                "mode": pos.get("mode") or "transit",
                "bearing_deg": pos.get("bearing_deg", 0),
                "status_label": pos.get("status_label") or "",
                "color": color,
            },
        })

    return {"type": "FeatureCollection", "features": features}


# ---------------------------------------------------------------------------
# Expedition Execution Pipeline (Runs in Background Thread, Streams Live SSE)
# ---------------------------------------------------------------------------

def _seal_and_package_expedition(doc: dict[str, Any], *, public_base_url: str, audio_bytes: bytes) -> dict[str, Any]:
    exp_id = str(doc["expedition_id"])
    exp_dir = _data_root() / exp_id
    exp_dir.mkdir(parents=True, exist_ok=True)

    md_text = render_expedition_markdown(doc)
    html_text = render_expedition_html(doc, public_base_url=public_base_url)
    geojson_obj = _build_expedition_geojson_single(doc)

    files_to_seal: list[tuple[str, bytes]] = [
        ("REPORT.md", md_text.encode("utf-8")),
        ("report.html", html_text.encode("utf-8")),
        ("telemetry.geojson", json.dumps(geojson_obj, indent=2, ensure_ascii=False).encode("utf-8")),
    ]
    if audio_bytes:
        files_to_seal.append(("field_dispatch.mp3", audio_bytes))
        _atomic_write_bytes(exp_dir / "field_dispatch.mp3", audio_bytes)

    _atomic_write_bytes(exp_dir / "REPORT.md", md_text.encode("utf-8"))
    _atomic_write_bytes(exp_dir / "report.html", html_text.encode("utf-8"))
    _atomic_write_bytes(exp_dir / "telemetry.geojson", files_to_seal[2][1])

    manifest_entries: list[dict[str, Any]] = []
    hashes: list[str] = []
    manifest_lines: list[str] = []
    for fname, raw in files_to_seal:
        h = _sha256_bytes(raw)
        hashes.append(h)
        manifest_entries.append({"path": fname, "bytes": len(raw), "sha256": h})
        manifest_lines.append(f"{h}  {fname}")

    merkle_root = _compute_merkle_root(hashes)
    seal_payload = {
        "schema": "aither.shadowbroker.expedition/v1",
        "expedition_id": exp_id,
        "title": doc.get("title"),
        "agent_persona": doc.get("agent_persona"),
        "completed_at": doc.get("completed_at") or _utc_iso(),
        "merkle_root": merkle_root,
        "files": manifest_entries,
    }
    signature = _sign_envelope(seal_payload)
    awseal_doc = {"payload": seal_payload, "signature": signature}
    awseal_bytes = json.dumps(awseal_doc, indent=2, ensure_ascii=False).encode("utf-8")
    manifest_bytes = ("\n".join(manifest_lines) + "\n").encode("utf-8")

    _atomic_write_bytes(exp_dir / "awseal.json", awseal_bytes)
    _atomic_write_bytes(exp_dir / "MANIFEST.sha256", manifest_bytes)

    # Write final JSON snapshot and seal into downloadable ZIP
    seal_summary = {
        "alg": signature.get("alg", "ed25519"),
        "scheme": signature.get("scheme", "awseal-v1"),
        "key_id": signature.get("key_id"),
        "public_key": signature.get("public_key"),
        "merkle_root": merkle_root,
        "files_sealed": len(manifest_entries),
        "verified": bool(signature.get("sig")),
    }
    doc["awseal"] = seal_summary

    # Re-render MD & HTML with finalized Merkle root & signer key
    md_final = render_expedition_markdown(doc).encode("utf-8")
    html_final = render_expedition_html(doc, public_base_url=public_base_url).encode("utf-8")
    _atomic_write_bytes(exp_dir / "REPORT.md", md_final)
    _atomic_write_bytes(exp_dir / "report.html", html_final)

    # Re-hash finalized artifacts so offline verify matches exact ZIP contents
    final_files: list[tuple[str, bytes]] = [
        ("REPORT.md", md_final),
        ("report.html", html_final),
        ("telemetry.geojson", files_to_seal[2][1]),
        ("expedition.json", json.dumps(doc, indent=2, ensure_ascii=False).encode("utf-8")),
    ]
    if audio_bytes:
        final_files.append(("field_dispatch.mp3", audio_bytes))

    f_entries = []
    f_hashes = []
    f_lines = []
    for fname, raw in final_files:
        h = _sha256_bytes(raw)
        f_hashes.append(h)
        f_entries.append({"path": fname, "bytes": len(raw), "sha256": h})
        f_lines.append(f"{h}  {fname}")
    final_merkle = _compute_merkle_root(f_hashes)
    seal_payload["merkle_root"] = final_merkle
    seal_payload["files"] = f_entries
    signature = _sign_envelope(seal_payload)
    awseal_doc = {"payload": seal_payload, "signature": signature}
    awseal_bytes = json.dumps(awseal_doc, indent=2, ensure_ascii=False).encode("utf-8")
    manifest_bytes = ("\n".join(f_lines) + "\n").encode("utf-8")
    _atomic_write_bytes(exp_dir / "awseal.json", awseal_bytes)
    _atomic_write_bytes(exp_dir / "MANIFEST.sha256", manifest_bytes)
    doc["awseal"]["merkle_root"] = final_merkle
    doc["awseal"]["files_sealed"] = len(f_entries)

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, raw in final_files:
            zf.writestr(fname, raw)
        zf.writestr("MANIFEST.sha256", manifest_bytes)
        zf.writestr("awseal.json", awseal_bytes)
    zip_bytes = zip_buf.getvalue()
    _atomic_write_bytes(exp_dir / "package.zip", zip_bytes)
    doc["package_zip_bytes"] = len(zip_bytes)
    return doc["awseal"]


def _execute_expedition_worker(expedition_id: str, *, public_base_url: str, is_retry_pass: bool = False) -> None:
    doc = get_expedition(expedition_id)
    if not doc:
        return
    try:
        stops = doc.get("stops") or []
        origin = doc.get("origin") or _ORIGIN_HQ
        prev_lat, prev_lng = float(origin["lat"]), float(origin["lng"])
        n_stops = max(1, len(stops))
        focus = str(doc.get("focus") or "impossible_places")
        radius_km = float(doc.get("radius_km") or 120.0)
        force_weather_retry = bool(doc.get("force_weather_retry"))

        _emit_step(
            doc,
            event_type="phase_started",
            phase="dispatch",
            progress_pct=4,
            status="running",
            message=(
                f"{'Return Pass dispatched' if is_retry_pass else 'Expedition launched'}: "
                f"{doc['agent_name']} departing {origin['name']} for {n_stops} destination(s)."
            ),
            position={
                "lat": prev_lat,
                "lng": prev_lng,
                "bearing_deg": 0.0,
                "mode": "dispatch",
                "status_label": "Departing Command HQ",
            },
        )
        _emit_flux_sync("expedition.started", {"expedition_id": expedition_id, "title": doc.get("title"), "stops": n_stops})

        # Allocate 5% -> 82% across all stops
        span_per_stop = 77.0 / n_stops

        for idx, st in enumerate(stops):
            base_pct = 5.0 + idx * span_per_stop
            st["index"] = idx
            st["status"] = "geocoding"
            if is_retry_pass:
                st["pass_count"] = int(st.get("pass_count") or 1) + 1
            else:
                st.setdefault("pass_count", 1)

            # 1) Geocode destination
            _emit_step(
                doc,
                event_type="phase_started",
                phase="geocode",
                progress_pct=int(base_pct + span_per_stop * 0.06),
                stop_index=idx,
                message=f"Stop {idx + 1}/{n_stops}: Locking exact coordinates for {st.get('query') or 'selected point'}…",
            )
            geo = _geocode_place(str(st.get("query") or ""), st.get("lat"), st.get("lng"))
            st.update({
                "display_name": geo["display_name"],
                "lat": geo["lat"],
                "lng": geo["lng"],
                "country": geo["country"],
                "region": geo["region"],
                "place_type": geo["place_type"],
            })
            transit_km = round(_haversine_km(prev_lat, prev_lng, geo["lat"], geo["lng"]), 1)
            bearing = round(_bearing_deg(prev_lat, prev_lng, geo["lat"], geo["lng"]), 1)
            st["transit_km"] = transit_km
            st["radius_km"] = radius_km
            st["status"] = "in_transit"

            if idx == 0 and (not doc.get("destination_label") or doc["destination_label"].startswith("Coord ")):
                doc["destination_label"] = geo["display_name"]
                if not doc.get("title") or doc["title"].startswith("Expedition to Coord"):
                    doc["title"] = f"Expedition: {geo['display_name'].split(',')[0]}"

            # 2) Stream smooth great-circle agent transit waypoints so the user watches the agent travel!
            arc = _great_circle_points(prev_lat, prev_lng, geo["lat"], geo["lng"], steps=12)
            for step_i, frac in ((3, 0.25), (6, 0.50), (9, 0.75), (12, 1.0)):
                pt = arc[step_i]
                _emit_step(
                    doc,
                    event_type="agent_position",
                    phase="transit",
                    progress_pct=int(base_pct + span_per_stop * (0.08 + 0.14 * frac)),
                    stop_index=idx,
                    message=(
                        f"In transit to {geo['display_name'].split(',')[0]} "
                        f"({int(transit_km * frac):,} / {int(transit_km):,} km · HDG {int(bearing)}°)"
                        if frac < 1.0
                        else f"Arrived on station over {geo['display_name'].split(',')[0]} ({geo['lat']:.4f}, {geo['lng']:.4f})"
                    ),
                    position={
                        "lat": pt[1],
                        "lng": pt[0],
                        "bearing_deg": bearing,
                        "mode": "transit" if frac < 1.0 else "on_station",
                        "status_label": f"En route to {geo['display_name'].split(',')[0]}" if frac < 1.0 else f"On station · {geo['display_name'].split(',')[0]}",
                    },
                    persist=(frac == 1.0),
                )
                time.sleep(0.28)

            # 3) Live Weather Check + Authentic Weather Hold / Return Pass
            st["status"] = "weather_check"
            _emit_step(
                doc,
                event_type="phase_started",
                phase="weather_recon",
                progress_pct=int(base_pct + span_per_stop * 0.26),
                stop_index=idx,
                message=f"Checking live local meteorology & optical visibility at {geo['display_name'].split(',')[0]}…",
                position={
                    "lat": geo["lat"],
                    "lng": geo["lng"],
                    "bearing_deg": bearing,
                    "mode": "scanning",
                    "status_label": "Checking live weather & visibility",
                },
            )
            weather = _collect_live_weather(geo["lat"], geo["lng"], force_weather_retry=force_weather_retry)
            st["weather"] = weather
            st["elevation_m"] = weather.get("elevation_m")

            if weather.get("weather_hold_triggered"):
                st["pass_count"] = max(2, int(st.get("pass_count") or 1) + 1)
                _emit_step(
                    doc,
                    event_type="weather_hold",
                    phase="weather_hold",
                    progress_pct=int(base_pct + span_per_stop * 0.32),
                    stop_index=idx,
                    message=(
                        f"WEATHER HOLD (Pass 1): {weather.get('weather_hold_reason')} — "
                        f"re-routing agent for Pass {st['pass_count']} with multi-sensor + archival compensation"
                        + (f" (next clear window {weather['next_clear_window']})" if weather.get("next_clear_window") else "")
                    ),
                    detail={"weather": weather, "pass_count": st["pass_count"]},
                    position={
                        "lat": geo["lat"],
                        "lng": geo["lng"],
                        "bearing_deg": (bearing + 180.0) % 360.0,
                        "mode": "weather_hold",
                        "status_label": f"Weather Hold -> Executing Pass {st['pass_count']}",
                    },
                )
                time.sleep(0.35)
                _emit_step(
                    doc,
                    event_type="return_pass",
                    phase="return_pass",
                    progress_pct=int(base_pct + span_per_stop * 0.38),
                    stop_index=idx,
                    message=f"PASS {st['pass_count']} ACTIVE: Switching to live ground CCTV + orbital sensors + clear-sky visual archives.",
                    position={
                        "lat": geo["lat"],
                        "lng": geo["lng"],
                        "bearing_deg": bearing,
                        "mode": "scanning",
                        "status_label": f"Pass {st['pass_count']} multi-sensor recon",
                    },
                )
            else:
                _emit_step(
                    doc,
                    event_type="discovery",
                    phase="weather_recon",
                    progress_pct=int(base_pct + span_per_stop * 0.36),
                    stop_index=idx,
                    message=(
                        f"Weather clear for recon: {weather.get('condition')} · {weather.get('temp_c')}°C · "
                        f"Cloud {weather.get('cloud_cover_pct')}% · Visibility {weather.get('visibility_km')} km"
                    ),
                    detail={"weather": weather},
                )

            # 4) ShadowBroker Live Geospatial Sensor Sweep
            st["status"] = "sensor_sweep"
            _emit_step(
                doc,
                event_type="phase_started",
                phase="shadowbroker_sensors",
                progress_pct=int(base_pct + span_per_stop * 0.44),
                stop_index=idx,
                message=f"Sweeping ShadowBroker live sensors within {int(radius_km)} km (CCTV, flights, satellites, power, events)…",
                position={
                    "lat": geo["lat"],
                    "lng": geo["lng"],
                    "bearing_deg": bearing,
                    "mode": "scanning",
                    "status_label": "Scanning live CCTV, flights & satellites",
                },
            )
            sensors = _collect_shadowbroker_sensors(geo["lat"], geo["lng"], radius_km=radius_km)
            st["sensors"] = sensors
            c = sensors.get("counts") or {}
            _emit_step(
                doc,
                event_type="discovery",
                phase="shadowbroker_sensors",
                progress_pct=int(base_pct + span_per_stop * 0.56),
                stop_index=idx,
                message=(
                    f"Sensors locked: {c.get('commercial_flights', 0)} flights ({c.get('military_flights', 0)} mil), "
                    f"{c.get('cctv', 0)} CCTV, {c.get('satellites', 0)} satellites, {c.get('power_plants', 0)} power plants "
                    f"({sensors.get('total_capacity_mw', 0)} MW), {c.get('news', 0) + c.get('gdelt', 0)} news/GDELT signals."
                ),
                detail={"counts": c},
            )

            # 5) Ground Recon: Wikipedia + Wikimedia Commons + OSM Overpass + AitherSearch (Parallel!)
            st["status"] = "ground_recon"
            _emit_step(
                doc,
                event_type="phase_started",
                phase="ground_recon",
                progress_pct=int(base_pct + span_per_stop * 0.62),
                stop_index=idx,
                message=f"Deploying ground scouts: OSM Overpass structures, Wikipedia/Commons imagery & sovereign AitherSearch…",
                position={
                    "lat": geo["lat"],
                    "lng": geo["lng"],
                    "bearing_deg": bearing,
                    "mode": "ground_recon",
                    "status_label": "Mapping ground landmarks & capturing photos",
                },
            )
            place_search_term = str(st.get("query") or geo["display_name"].split(",")[0])
            with ThreadPoolExecutor(max_workers=3) as sub_pool:
                f_wiki = sub_pool.submit(_collect_wikipedia_and_photos, place_search_term, geo["lat"], geo["lng"])
                f_osm = sub_pool.submit(_collect_osm_landmarks, geo["lat"], geo["lng"], 8000)
                f_web = sub_pool.submit(_collect_aither_search, place_search_term, focus)

                wiki_articles, wiki_photos = f_wiki.result()
                landmarks = f_osm.result()
                web_intel, search_photos = f_web.result()

            # Merge unique photos
            seen_urls = {p["url"] for p in wiki_photos if p.get("url")}
            merged_photos = list(wiki_photos)
            for sp in search_photos:
                if sp.get("url") and sp["url"] not in seen_urls and len(merged_photos) < 10:
                    seen_urls.add(sp["url"])
                    merged_photos.append(sp)

            # If OSM Overpass was rate-limited/empty, supplement landmarks with Wikipedia geo-tagged sites
            if not landmarks and wiki_articles:
                for wa in wiki_articles[:6]:
                    landmarks.append({
                        "name": str(wa.get("title") or "Site")[:100],
                        "category": str(wa.get("description") or "wiki-geo")[:32],
                        "lat": geo["lat"],
                        "lng": geo["lng"],
                        "dist_km": wa.get("dist_km"),
                    })

            st["wikipedia"] = wiki_articles
            st["landmarks"] = landmarks
            st["web_intel"] = web_intel
            st["photos"] = merged_photos

            _emit_step(
                doc,
                event_type="discovery",
                phase="ground_recon",
                progress_pct=int(base_pct + span_per_stop * 0.84),
                stop_index=idx,
                message=(
                    f"Ground intel gathered: {len(landmarks)} OSM landmarks, {len(wiki_articles)} encyclopedic records, "
                    f"{len(merged_photos)} photographs, {len(web_intel)} web eyewitness sources."
                ),
                detail={
                    "landmarks_count": len(landmarks),
                    "photos_count": len(merged_photos),
                    "web_count": len(web_intel),
                    "top_photo": merged_photos[0]["thumb_url"] if merged_photos else "",
                },
            )

            # 6) Zero-Libc Tactical Verification
            microsec_res = _run_microsec_field_check(st, expedition_id)
            st["microsec"] = microsec_res
            st["status"] = "completed"
            _emit_step(
                doc,
                event_type="phase_completed",
                phase="microsec_tactical",
                progress_pct=int(base_pct + span_per_stop * 0.96),
                stop_index=idx,
                message=(
                    f"Stop {idx + 1}/{n_stops} complete · awzeal_microsec risk={microsec_res.get('risk_score', 'n/a')} "
                    f"({microsec_res.get('exec_us', 0)} µs)."
                ),
            )
            prev_lat, prev_lng = geo["lat"], geo["lng"]

        # 7) Sovereign Local LLM Field Report Synthesis ($0 local aitherzeal-35b)
        _emit_step(
            doc,
            event_type="phase_started",
            phase="synthesis",
            progress_pct=85,
            message="Synthesizing documentary Field Report via sovereign local aitherzeal-35b ($0 local silicon)…",
            position={
                "lat": prev_lat,
                "lng": prev_lng,
                "bearing_deg": 0.0,
                "mode": "synthesizing",
                "status_label": "Writing Field Report (aitherzeal-35b)",
            },
        )
        report = _synthesize_expedition_report(doc)
        doc["report"] = report
        if report.get("headline"):
            doc["title"] = str(report["headline"])[:140]

        _emit_step(
            doc,
            event_type="phase_completed",
            phase="synthesis",
            progress_pct=93,
            message=f"Field Report compiled by {report.get('synthesis_model')}: [{report.get('field_verdict')}] Wonder Index {report.get('scores', {}).get('overall_wonder', '—')}/100.",
            detail={"field_verdict": report.get("field_verdict"), "scores": report.get("scores")},
        )

        # 8) Optional Chatterbox-Turbo Voice Dispatch + Ed25519 awseal-v1 Sealing
        audio_bytes = b""
        if doc.get("synthesize_voice") and report.get("voice_script"):
            _emit_step(
                doc,
                event_type="phase_started",
                phase="voice_dispatch",
                progress_pct=95,
                message="Recording spoken field dispatch via chatterbox:aither…",
            )
            audio_bytes = _synthesize_voice_dispatch(
                str(report.get("voice_script") or ""),
                voice=AGENT_PERSONAS.get(str(doc.get("agent_persona") or "aither"), {}).get("voice", "chatterbox:aither"),
            )
            doc["has_audio"] = bool(audio_bytes)

        doc["completed_at"] = _utc_iso()
        seal_info = _seal_and_package_expedition(doc, public_base_url=public_base_url, audio_bytes=audio_bytes)
        globe_sync = _sync_expedition_globe_pins()
        doc["globe_sync"] = globe_sync

        _emit_step(
            doc,
            event_type="report_ready",
            phase="delivered",
            progress_pct=100,
            status="completed",
            message=(
                f"EXPEDITION REPORT DELIVERED & SEALED · Ed25519 key={seal_info.get('key_id')} · "
                f"Merkle {str(seal_info.get('merkle_root', ''))[:16]}… · Package {doc.get('package_zip_bytes', 0):,} bytes."
            ),
            detail={
                "merkle_root": seal_info.get("merkle_root"),
                "key_id": seal_info.get("key_id"),
                "has_audio": doc.get("has_audio", False),
                "report_url": f"/expeditions/{expedition_id}",
                "report_html_url": f"/api/expeditions/{expedition_id}/report.html",
                "report_md_url": f"/api/expeditions/{expedition_id}/report.md",
                "package_zip_url": f"/api/expeditions/{expedition_id}/package.zip",
            },
            position={
                "lat": prev_lat,
                "lng": prev_lng,
                "bearing_deg": 0.0,
                "mode": "delivered",
                "status_label": f"Report Delivered · {report.get('field_verdict', 'VERIFIED')}",
            },
        )
        _emit_flux_sync(
            "expedition.completed",
            {
                "expedition_id": expedition_id,
                "title": doc.get("title"),
                "field_verdict": report.get("field_verdict"),
                "overall_wonder": (report.get("scores") or {}).get("overall_wonder"),
                "merkle_root": seal_info.get("merkle_root"),
            },
        )
    except Exception as exc:
        logger.exception("Expedition %s failed: %s", expedition_id, exc)
        doc["error"] = f"{type(exc).__name__}: {exc}"
        _emit_step(
            doc,
            event_type="error",
            phase="failed",
            progress_pct=int(doc.get("progress_pct") or 0),
            status="failed",
            message=f"Expedition aborted: {doc['error']}",
        )


# ---------------------------------------------------------------------------
# Public Service API
# ---------------------------------------------------------------------------

def dispatch_expedition(
    *,
    destination: str = "",
    lat: float | None = None,
    lng: float | None = None,
    stops: list[dict[str, Any]] | None = None,
    title: str = "",
    mission_brief: str = "",
    agent_persona: str = "aither",
    focus: str = "human_vs_nature",
    radius_km: float = 120.0,
    synthesize_voice: bool = False,
    force_weather_retry: bool = False,
    public_base_url: str = "",
) -> dict[str, Any]:
    """Create and launch a new asynchronous World Agent Expedition."""
    persona_key = str(agent_persona or "aither").strip().lower()
    persona = AGENT_PERSONAS.get(persona_key, AGENT_PERSONAS["aither"])

    normalized_stops: list[dict[str, Any]] = []
    if stops:
        for raw in stops[:6]:
            q = str(raw.get("query") or raw.get("place") or "").strip()
            s_lat = raw.get("lat")
            s_lng = raw.get("lng")
            if not q and s_lat is not None and s_lng is not None:
                q = f"Coord {float(s_lat):.4f}, {float(s_lng):.4f}"
            if q or (s_lat is not None and s_lng is not None):
                normalized_stops.append({
                    "query": q,
                    "display_name": q,
                    "lat": float(s_lat) if s_lat is not None else None,
                    "lng": float(s_lng) if s_lng is not None else None,
                    "note": str(raw.get("note") or "")[:300],
                    "status": "pending",
                    "pass_count": 1,
                })
    else:
        q = destination.strip()
        if not q and lat is not None and lng is not None:
            q = f"Coord {float(lat):.4f}, {float(lng):.4f}"
        if not q:
            raise ValueError("Provide a destination place name, lat/lng coordinates, or stops list.")
        normalized_stops.append({
            "query": q,
            "display_name": q,
            "lat": float(lat) if lat is not None else None,
            "lng": float(lng) if lng is not None else None,
            "note": "",
            "status": "pending",
            "pass_count": 1,
        })

    if not normalized_stops:
        raise ValueError("At least one valid destination stop is required.")

    slug_base = _SAFE_SLUG_RE.sub("-", (title or normalized_stops[0]["query"]).lower()).strip("-")[:24] or "world"
    exp_id = f"exp-{slug_base}-{secrets.token_hex(4)}"
    now = _utc_iso()
    dest_label = (
        normalized_stops[0]["query"]
        if len(normalized_stops) == 1
        else f"{normalized_stops[0]['query'].split(',')[0]} + {len(normalized_stops) - 1} more"
    )
    resolved_title = title.strip() or f"Expedition: {dest_label}"

    doc: dict[str, Any] = {
        "expedition_id": exp_id,
        "title": resolved_title,
        "destination_label": dest_label,
        "mission_brief": mission_brief.strip() or (
            f"Explore {dest_label}, verify real-world conditions & live ShadowBroker sensors, "
            "compare human engineering vs. nature, and deliver a sealed field report."
        ),
        "agent_persona": persona["id"],
        "agent_name": persona["name"],
        "agent_role": persona["role"],
        "agent_color": persona["color"],
        "focus": str(focus or "human_vs_nature").strip().lower(),
        "radius_km": max(15.0, min(500.0, float(radius_km or 120.0))),
        "synthesize_voice": bool(synthesize_voice),
        "force_weather_retry": bool(force_weather_retry),
        "status": "queued",
        "phase": "queued",
        "progress_pct": 1,
        "created_at": now,
        "updated_at": now,
        "completed_at": "",
        "origin": dict(_ORIGIN_HQ),
        "current_position": {
            "lat": _ORIGIN_HQ["lat"],
            "lng": _ORIGIN_HQ["lng"],
            "bearing_deg": 0.0,
            "mode": "queued",
            "status_label": "Queued for launch",
        },
        "stops": normalized_stops,
        "events": [
            {
                "seq": 1,
                "ts": now,
                "event_type": "queued",
                "phase": "queued",
                "progress_pct": 1,
                "status": "queued",
                "stop_index": None,
                "message": f"Mission accepted: sending {persona['name']} to {dest_label}.",
                "detail": {"stops": len(normalized_stops)},
                "position": {
                    "lat": _ORIGIN_HQ["lat"],
                    "lng": _ORIGIN_HQ["lng"],
                    "bearing_deg": 0.0,
                    "mode": "queued",
                    "status_label": "Queued for launch",
                },
            }
        ],
        "report": {},
        "awseal": {},
        "has_audio": False,
        "package_zip_bytes": 0,
        "error": "",
    }
    _save_expedition_doc(doc)
    _EXECUTOR.submit(_execute_expedition_worker, exp_id, public_base_url=public_base_url, is_retry_pass=False)
    return {
        "ok": True,
        "expedition_id": exp_id,
        "status": "queued",
        "title": resolved_title,
        "agent_persona": persona["id"],
        "agent_name": persona["name"],
        "stream_url": f"/api/expeditions/{exp_id}/stream",
        "detail_url": f"/api/expeditions/{exp_id}",
        "tracker_url": f"/expeditions/{exp_id}",
        "report_html_url": f"/api/expeditions/{exp_id}/report.html",
        "report_md_url": f"/api/expeditions/{exp_id}/report.md",
        "package_zip_url": f"/api/expeditions/{exp_id}/package.zip",
    }


def trigger_return_pass(expedition_id: str, *, public_base_url: str = "") -> dict[str, Any]:
    """Re-fly the agent back to an expedition's destination(s) for a fresh Pass N comparison."""
    doc = get_expedition(expedition_id)
    if not doc:
        return {"ok": False, "error": "not_found"}
    if doc.get("status") == "running":
        return {"ok": False, "error": "already_running"}
    doc["status"] = "queued"
    doc["phase"] = "return_pass_queued"
    doc["progress_pct"] = 2
    doc["error"] = ""
    _save_expedition_doc(doc)
    _EXECUTOR.submit(_execute_expedition_worker, expedition_id, public_base_url=public_base_url, is_retry_pass=True)
    return {"ok": True, "expedition_id": expedition_id, "status": "queued", "mode": "return_pass"}


def list_expeditions(*, limit: int = 50) -> dict[str, Any]:
    with _LOCK:
        idx = _load_index()
        items = list((idx.get("expeditions") or {}).values())
    items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    items = items[: max(1, min(200, int(limit)))]
    active_count = sum(1 for x in items if x.get("status") in ("queued", "running"))
    completed_count = sum(1 for x in items if x.get("status") == "completed")
    return {
        "ok": True,
        "count": len(items),
        "active_count": active_count,
        "completed_count": completed_count,
        "expeditions": items,
    }


def get_expedition(expedition_id: str) -> dict[str, Any] | None:
    safe_id = _SAFE_SLUG_RE.sub("", str(expedition_id or ""))
    if not safe_id:
        return None
    p = _data_root() / safe_id / "expedition.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def get_expedition_file(expedition_id: str, filename: str) -> bytes | None:
    safe_id = _SAFE_SLUG_RE.sub("", str(expedition_id or ""))
    if not safe_id or "/" in filename or "\\" in filename or ".." in filename:
        return None
    p = _data_root() / safe_id / filename
    if not p.is_file():
        return None
    return p.read_bytes()


def delete_expedition(expedition_id: str) -> dict[str, Any]:
    safe_id = _SAFE_SLUG_RE.sub("", str(expedition_id or ""))
    with _LOCK:
        idx = _load_index()
        existed = safe_id in (idx.get("expeditions") or {})
        if existed:
            idx["expeditions"].pop(safe_id, None)
            _save_index(idx)
    exp_dir = _data_root() / safe_id
    if exp_dir.exists():
        shutil.rmtree(exp_dir, ignore_errors=True)
    if existed:
        _sync_expedition_globe_pins()
    return {"ok": existed, "deleted": existed, "expedition_id": safe_id}


def get_expeditions_status() -> dict[str, Any]:
    listing = list_expeditions(limit=200)
    items = listing["expeditions"]
    weather_holds = sum(int(x.get("weather_hold_count") or 0) for x in items)
    return {
        "ok": True,
        "subsystem": "shadowbroker.expeditions",
        "total_expeditions": listing["count"],
        "active_expeditions": listing["active_count"],
        "completed_expeditions": listing["completed_count"],
        "weather_hold_return_passes": weather_holds,
        "personas": list(AGENT_PERSONAS.values()),
    }


def build_expeditions_geojson() -> dict[str, Any]:
    """Return combined RFC 7946 GeoJSON of all active & recent expeditions for MapLibre."""
    with _LOCK:
        idx = _load_index()
        items = list((idx.get("expeditions") or {}).values())
    items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    features: list[dict[str, Any]] = []
    for meta in items[:25]:
        origin = meta.get("origin") or _ORIGIN_HQ
        prev_lat, prev_lng = float(origin["lat"]), float(origin["lng"])
        color = str(meta.get("agent_color") or _GLOBE_LAYER_COLOR)
        for s_idx, st in enumerate(meta.get("stops_preview") or []):
            lat = st.get("lat")
            lng = st.get("lng")
            if lat is None or lng is None:
                continue
            arc = _great_circle_points(prev_lat, prev_lng, float(lat), float(lng), steps=24)
            features.append({
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": arc},
                "properties": {
                    "kind": "expedition_route",
                    "expedition_id": meta.get("expedition_id"),
                    "title": meta.get("title"),
                    "stop_index": s_idx,
                    "status": meta.get("status"),
                    "progress_pct": meta.get("progress_pct", 0),
                    "agent_name": meta.get("agent_name"),
                    "color": color,
                },
            })
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [float(lng), float(lat)]},
                "properties": {
                    "kind": "expedition_stop",
                    "expedition_id": meta.get("expedition_id"),
                    "title": meta.get("title"),
                    "label": st.get("display_name") or st.get("query") or "",
                    "stop_index": s_idx,
                    "status": st.get("status") or meta.get("status"),
                    "progress_pct": meta.get("progress_pct", 0),
                    "agent_name": meta.get("agent_name"),
                    "color": color,
                    "weather_hold": bool(st.get("weather_hold")),
                    "field_verdict": meta.get("field_verdict") or "",
                    "overall_wonder": meta.get("overall_wonder"),
                },
            })
            prev_lat, prev_lng = float(lat), float(lng)

        pos = meta.get("current_position")
        if isinstance(pos, dict) and pos.get("lat") is not None and pos.get("lng") is not None:
            features.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [float(pos["lng"]), float(pos["lat"])]},
                "properties": {
                    "kind": "expedition_agent",
                    "expedition_id": meta.get("expedition_id"),
                    "title": meta.get("title"),
                    "agent_name": meta.get("agent_name"),
                    "status": meta.get("status"),
                    "phase": meta.get("phase"),
                    "progress_pct": meta.get("progress_pct", 0),
                    "mode": pos.get("mode") or "transit",
                    "bearing_deg": pos.get("bearing_deg", 0),
                    "status_label": pos.get("status_label") or "",
                    "color": color,
                },
            })
    return {"type": "FeatureCollection", "features": features}


def promote_expedition_to_dossier(expedition_id: str, *, public_base_url: str = "") -> dict[str, Any]:
    """Promote a delivered World Expedition into a sealed ShadowBroker IMF Dead-Drop Dossier."""
    doc = get_expedition(expedition_id)
    if not doc:
        return {"ok": False, "error": "not_found"}
    from services.dossier_service import compile_and_seal_dossier

    report = doc.get("report") or {}
    stops = doc.get("stops") or []
    geo_targets = [
        {
            "label": (st.get("display_name") or st.get("query") or "Stop")[:60],
            "lat": st["lat"],
            "lng": st["lng"],
            "note": f"Weather: {(st.get('weather') or {}).get('condition', 'checked')} · Landmarks: {len(st.get('landmarks') or [])}",
            "color": doc.get("agent_color") or "#22d3ee",
        }
        for st in stops
        if st.get("lat") is not None and st.get("lng") is not None
    ]
    findings = [
        {
            "category": h.get("category", "FIELD"),
            "severity": "MEDIUM",
            "title": h.get("title", "Field Finding"),
            "detail": h.get("detail", ""),
            "source": h.get("evidence_source", "AitherNet Expedition"),
        }
        for h in (report.get("field_highlights") or [])
    ]
    scores = report.get("scores") or {}
    scorecard = [
        {"criterion": k.replace("_", " ").title(), "score": v, "note": "Measured live by AitherNet Expedition"}
        for k, v in scores.items()
    ]
    codename = f"EXP-{str(expedition_id).split('-')[-1].upper()}"
    return compile_and_seal_dossier(
        codename=codename,
        title=str(report.get("headline") or doc.get("title") or expedition_id),
        subtitle=str(report.get("subtitle") or "AitherNet World Agent Expedition Dossier"),
        recipients=["Operators"],
        verdict=str(report.get("field_verdict") or "VERIFIED"),
        confidence=int(scores.get("overall_wonder") or 85),
        mission_directive=str(doc.get("mission_brief") or ""),
        executive_summary=f"{report.get('executive_dispatch', '')}\n\n{report.get('human_vs_nature', '')}\n\n{report.get('weather_story', '')}".strip(),
        target={"name": doc.get("destination_label", ""), "location": doc.get("destination_label", "")},
        geo_targets=geo_targets,
        findings=findings,
        scorecard=scorecard,
        voice_script=str(report.get("voice_script") or ""),
        synthesize_voice=bool(doc.get("synthesize_voice")),
        auto_synthesize_analysis=False,
        run_live_collectors=False,
        sync_globe=True,
        public_base_url=public_base_url or "https://aithernet.aitherium.com",
    )
