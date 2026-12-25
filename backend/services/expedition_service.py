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
import urllib.parse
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
_CHUNK_LOCK = threading.RLock()
_CHUNK_INFLIGHT: dict[str, threading.Lock] = {}
_WEATHER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_WEATHER_INFLIGHT: dict[str, threading.Lock] = {}
_ANCHOR_ELEV_CACHE: dict[str, tuple[float, float]] = {}
_ELEV_SEM = threading.Semaphore(2)
_OVERPASS_SEM = threading.Semaphore(3)
_CANCEL_LOCK = threading.RLock()
_CANCEL_FLAGS: set[str] = set()

_OVERPASS_MIRRORS: tuple[str, ...] = (
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
_OSM_MAP_API_URL = "https://api.openstreetmap.org/api/0.6/map.json"
_CHUNK_CACHE_TTL_S = 86400.0
_WEATHER_CACHE_TTL_S = 600.0
_ORPHAN_MAX_AGE_MIN = 10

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
        "id": "times-square-holiday",
        "title": "Times Square NYC — Christmas Eve & NYE Live",
        "category": "Live Holiday 3D",
        "tagline": "Walk Times Square in real-time 3D: neon jumbotrons, One Times Square Crystal Ball Drop, TKTS red steps, falling snow & NYC yellow cabs.",
        "focus": "urban_marvel",
        "agent_persona": "aither",
        "event": "auto",
        "stops": [
            {
                "query": "Times Square, Manhattan, New York City, USA",
                "lat": 40.7580,
                "lng": -73.9855,
                "note": "Live Christmas Eve snowfall & New Year's Eve 2027 Crystal Ball Drop in Midtown Manhattan.",
            }
        ],
    },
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


def _is_cancelled(expedition_id: str) -> bool:
    with _CANCEL_LOCK:
        if expedition_id in _CANCEL_FLAGS:
            return True
    disk = get_expedition(expedition_id)
    if disk and (disk.get("cancel_requested") or disk.get("status") == "cancelled"):
        with _CANCEL_LOCK:
            _CANCEL_FLAGS.add(expedition_id)
        return True
    return False


def _merge_external_doc_updates(doc: dict[str, Any]) -> None:
    """Preserve concurrently written steering_directives, qa_history, and cancel flags from disk."""
    exp_id = str(doc.get("expedition_id") or "")
    if not exp_id:
        return
    disk = get_expedition(exp_id)
    if not disk:
        return
    # Merge steering directives by id
    disk_steers = disk.get("steering_directives") or []
    cur_steers = doc.setdefault("steering_directives", [])
    seen_s = {s.get("id") for s in cur_steers if isinstance(s, dict) and s.get("id")}
    for s in disk_steers:
        if isinstance(s, dict) and s.get("id") and s.get("id") not in seen_s:
            cur_steers.append(s)
            seen_s.add(s.get("id"))
    # Merge Q&A history by id
    disk_qa = disk.get("qa_history") or []
    cur_qa = doc.setdefault("qa_history", [])
    seen_q = {q.get("id") for q in cur_qa if isinstance(q, dict) and q.get("id")}
    for q in disk_qa:
        if isinstance(q, dict) and q.get("id") and q.get("id") not in seen_q:
            cur_qa.append(q)
            seen_q.add(q.get("id"))
    with _CANCEL_LOCK:
        is_flagged_cancel = exp_id in _CANCEL_FLAGS
    if is_flagged_cancel and disk.get("cancel_requested"):
        doc["cancel_requested"] = True


def _save_expedition_doc(doc: dict[str, Any]) -> None:
    exp_id = str(doc["expedition_id"])
    exp_dir = _data_root() / exp_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        _merge_external_doc_updates(doc)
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
        "steering_count": len(doc.get("steering_directives") or []),
        "qa_count": len(doc.get("qa_history") or []),
        "vision_notes_count": sum(len(s.get("vision_notes") or []) for s in stops),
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
    for mirror in _OVERPASS_MIRRORS:
        try:
            with httpx.Client(
                timeout=8.0,
                headers={"User-Agent": "AitherNet-ShadowBroker-Expedition/1.0"},
            ) as client:
                r = client.post(mirror, data={"data": q})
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
                    break
        except Exception as exc:
            logger.debug("OSM Overpass recon mirror %s partial for %.4f,%.4f: %s", mirror, lat, lng, exc)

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
# Visual Eyes: ESRI World Imagery Satellite Tiles + Sovereign aither-vision AI
# ---------------------------------------------------------------------------

def _esri_satellite_urls(lat: float, lng: float) -> dict[str, Any]:
    """Compute exact ESRI World Imagery Web Mercator satellite tile URLs (z16 detail & z14 wide)."""
    clamped_lat = max(-85.0511, min(85.0511, float(lat)))
    lat_rad = math.radians(clamped_lat)

    def _tile_xy(zoom: int) -> tuple[int, int]:
        n = 1 << zoom
        x = int((float(lng) + 180.0) / 360.0 * n) % n
        y_float = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n
        y = max(0, min(n - 1, int(y_float)))
        return x, y

    x16, y16 = _tile_xy(16)
    x14, y14 = _tile_xy(14)
    base = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile"
    return {
        "provider": "ESRI World Imagery",
        "zoom": 16,
        "x": x16,
        "y": y16,
        "tile_url": f"{base}/16/{y16}/{x16}",
        "wide_url": f"{base}/14/{y14}/{x14}",
    }


def _fetch_image_as_data_url(url: str, *, max_bytes: int = 650_000, timeout: float = 6.5) -> str | None:
    if not url or not url.startswith(("http://", "https://")):
        return None
    try:
        headers = {"User-Agent": "AitherNet-ShadowBroker-Expedition/1.0 (https://aithernet.aitherium.com)"}
        with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True, verify=False) as client:
            r = client.get(url)
            if r.status_code != 200:
                return None
            ctype = str(r.headers.get("content-type") or "").split(";")[0].strip().lower()
            if not ctype.startswith("image/") or "svg" in ctype or "gif" in ctype:
                return None
            raw = r.content
            if len(raw) < 512 or len(raw) > max_bytes:
                return None
            b64 = base64.b64encode(raw).decode("ascii")
            return f"data:{ctype};base64,{b64}"
    except Exception as exc:
        logger.debug("Visual image fetch skipped for %s: %s", url[:80], exc)
        return None


def _strip_think_blocks(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.DOTALL | re.IGNORECASE)
    return cleaned.strip()


def _analyze_image_with_aither_vision(data_url: str, prompt_text: str) -> tuple[str | None, str]:
    """Call sovereign local aither-vision via MicroScheduler with X-Priority: critical."""
    micro_url = os.environ.get("AITHER_MICROSCHEDULER_URL", "https://aitheros-microscheduler:8150").strip().rstrip("/")
    vision_model = os.environ.get("SHADOWBROKER_EXPEDITION_VISION_MODEL", "aither-vision").strip() or "aither-vision"
    try:
        with httpx.Client(timeout=22.0, verify=False) as client:
            r = client.post(
                f"{micro_url}/v1/chat/completions",
                headers={
                    "X-Priority": "critical",
                    "X-Caller-Priority": "0",
                },
                json={
                    "model": vision_model,
                    "priority": "interactive",
                    "temperature": 0.2,
                    "max_tokens": 180,
                    "chat_template_kwargs": {"enable_thinking": False},
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt_text},
                                {"type": "image_url", "image_url": {"url": data_url}},
                            ],
                        }
                    ],
                },
            )
            if r.status_code == 200:
                body = r.json()
                content = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
                cleaned = _strip_think_blocks(content)
                if cleaned:
                    served = str((body.get("aither_route") or {}).get("requested") or vision_model)
                    return cleaned[:480], served
    except Exception as exc:
        logger.debug("aither-vision inference fallback: %s", exc)
    return None, vision_model


def _collect_visual_eyes(stop: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Capture ESRI World Imagery tile + CCTV/photo frames and analyze via sovereign aither-vision."""
    lat = float(stop.get("lat") or 0.0)
    lng = float(stop.get("lng") or 0.0)
    place_label = str(stop.get("display_name") or stop.get("query") or f"{lat:.4f}, {lng:.4f}")
    satellite = _esri_satellite_urls(lat, lng)

    candidates: list[dict[str, str]] = [
        {
            "source_type": "satellite",
            "title": f"ESRI World Imagery Satellite Tile (z16 · {lat:.4f}, {lng:.4f})",
            "image_url": satellite["tile_url"],
            "prompt": (
                f"You are an autonomous reconnaissance visual scout inspecting a zoom-16 aerial satellite tile "
                f"centered on {place_label}. In 1-2 crisp factual sentences, describe only what is directly visible: "
                "terrain/relief, built density/roads/structures, vegetation/water, and any human-vs-nature features."
            ),
        }
    ]

    # Add up to 1 live CCTV image URL if available
    nearest_cctv = ((stop.get("sensors") or {}).get("nearest_cctv") or [])
    for cam in nearest_cctv[:3]:
        u = str(cam.get("url") or "").strip()
        if u.startswith("http") and not any(bad in u.lower() for bad in (".m3u8", ".mp4", "youtube.com", "youtu.be")):
            candidates.append({
                "source_type": "cctv",
                "title": f"Live CCTV: {str(cam.get('name') or 'Public Camera')[:70]}",
                "image_url": u,
                "prompt": (
                    f"Inspect this live public camera frame near {place_label}. In 1-2 crisp factual sentences, "
                    "describe visible weather, lighting/visibility, roadway or terrain conditions, and structures."
                ),
            })
            break

    # Add up to 2 top captured photos (thumb_url preferred for speed)
    for ph in (stop.get("photos") or [])[:4]:
        if len(candidates) >= 3:
            break
        u = str(ph.get("thumb_url") or ph.get("url") or "").strip()
        if u.startswith("http"):
            candidates.append({
                "source_type": "photo",
                "title": str(ph.get("title") or "Captured Field Photo")[:80],
                "image_url": u,
                "prompt": (
                    f"Inspect this field photograph of {place_label}. In 1-2 crisp factual sentences, "
                    "describe the visible architecture, engineering features, and surrounding natural landscape."
                ),
            })

    vision_notes: list[dict[str, Any]] = []
    for cand in candidates[:3]:
        data_url = _fetch_image_as_data_url(cand["image_url"])
        if not data_url:
            continue
        obs, model_name = _analyze_image_with_aither_vision(data_url, cand["prompt"])
        if obs:
            vision_notes.append({
                "source_type": cand["source_type"],
                "title": cand["title"],
                "image_url": cand["image_url"],
                "observation": obs,
                "model": model_name,
                "verified": True,
            })

    if not vision_notes:
        vision_notes.append({
            "source_type": "satellite",
            "title": f"ESRI World Imagery Satellite Tile (z16 · {lat:.4f}, {lng:.4f})",
            "image_url": satellite["tile_url"],
            "observation": (
                f"ESRI World Imagery z16 orbital tile staged at ({lat:.4f}, {lng:.4f}); "
                "local aither-vision inference unavailable or image fetch timed out."
            ),
            "model": "fallback",
            "verified": False,
        })

    return satellite, vision_notes


# ---------------------------------------------------------------------------
# Real-World Procedural Chunk API for DarkMatter 3D Streaming
# ---------------------------------------------------------------------------

def _chunks_dir() -> Path:
    d = _data_root() / "chunks"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _local_meters_factors(anchor_lat: float) -> tuple[float, float]:
    m_lat = 111320.0
    m_lng = 111320.0 * max(0.05, math.cos(math.radians(float(anchor_lat))))
    return m_lat, m_lng


def _latlng_to_local(
    lat: float,
    lng: float,
    anchor_lat: float,
    anchor_lng: float,
    m_lat: float,
    m_lng: float,
) -> list[float]:
    x = round((float(lng) - anchor_lng) * m_lng, 2)
    z = round(-(float(lat) - anchor_lat) * m_lat, 2)
    return [x, z]


def _parse_numeric_meters(raw: Any) -> float | None:
    if raw is None:
        return None
    txt = str(raw).strip().lower()
    if not txt:
        return None
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*(m|meters|metres|ft|feet|')?$", txt)
    if not m:
        m2 = re.search(r"([0-9]+(?:\.[0-9]+)?)", txt)
        if not m2:
            return None
        val = float(m2.group(1))
        unit = "ft" if ("ft" in txt or "'" in txt) else "m"
    else:
        val = float(m.group(1))
        unit = m.group(2) or "m"
    if unit in ("ft", "feet", "'"):
        val *= 0.3048
    return val


def _estimate_building_height(tags: dict[str, Any], osm_id: str) -> tuple[float, float, int | None]:
    levels: int | None = None
    raw_levels = tags.get("building:levels")
    if raw_levels is not None:
        m_lvl = re.search(r"([0-9]+(?:\.[0-9]+)?)", str(raw_levels))
        if m_lvl:
            try:
                levels = max(1, min(200, int(round(float(m_lvl.group(1))))))
            except ValueError:
                levels = None

    height_m = _parse_numeric_meters(tags.get("height") or tags.get("building:height"))
    if height_m is not None:
        height_m = max(2.5, min(850.0, height_m))
    elif levels is not None:
        roof_lvls = _parse_numeric_meters(tags.get("roof:levels")) or 0.0
        height_m = max(3.2, min(850.0, levels * 3.2 + roof_lvls * 2.2))
    else:
        btype = str(tags.get("building") or "yes").lower()
        defaults = {
            "skyscraper": 68.0,
            "tower": 54.0,
            "commercial": 22.0,
            "office": 24.0,
            "hotel": 24.0,
            "hospital": 20.0,
            "university": 18.0,
            "apartments": 16.0,
            "dormitory": 15.0,
            "residential": 13.0,
            "church": 22.0,
            "cathedral": 32.0,
            "temple": 18.0,
            "mosque": 20.0,
            "civic": 18.0,
            "public": 16.0,
            "museum": 18.0,
            "train_station": 16.0,
            "industrial": 10.5,
            "warehouse": 10.0,
            "retail": 10.0,
            "supermarket": 8.5,
            "school": 11.0,
            "house": 7.5,
            "detached": 7.5,
            "semidetached_house": 7.5,
            "terrace": 8.5,
            "bungalow": 5.5,
            "villa": 8.0,
            "cabin": 5.0,
            "hut": 4.2,
            "garage": 3.8,
            "garages": 3.8,
            "shed": 3.5,
            "kiosk": 3.6,
            "roof": 4.5,
            "greenhouse": 4.2,
        }
        if btype in defaults:
            height_m = defaults[btype]
        else:
            # Deterministic organic urban variation for untagged building=yes footprints
            h_hash = int(hashlib.md5(osm_id.encode("ascii", errors="ignore")).hexdigest()[:6], 16)
            height_m = 9.0 + (h_hash % 7) * 1.8

    min_h = _parse_numeric_meters(tags.get("min_height") or tags.get("building:min_height"))
    if min_h is None and tags.get("building:min_level") is not None:
        ml = _parse_numeric_meters(tags.get("building:min_level"))
        if ml is not None:
            min_h = ml * 3.2
    min_height_m = max(0.0, min(height_m - 1.0, float(min_h or 0.0)))
    return round(height_m, 2), round(min_height_m, 2), levels


def _estimate_road_dims(tags: dict[str, Any], highway: str) -> tuple[float, int]:
    hw = str(highway or "residential").lower()
    defaults: dict[str, tuple[float, int]] = {
        "motorway": (14.0, 4),
        "motorway_link": (9.0, 2),
        "trunk": (12.0, 3),
        "trunk_link": (8.5, 2),
        "primary": (10.5, 3),
        "primary_link": (7.5, 2),
        "secondary": (9.0, 2),
        "secondary_link": (7.0, 2),
        "tertiary": (7.5, 2),
        "tertiary_link": (6.5, 1),
        "residential": (6.5, 2),
        "unclassified": (6.2, 2),
        "living_street": (5.5, 1),
        "service": (4.2, 1),
        "track": (3.4, 1),
        "pedestrian": (5.0, 1),
        "footway": (2.2, 1),
        "cycleway": (2.4, 1),
        "path": (1.8, 1),
        "steps": (2.2, 1),
        "bridleway": (2.4, 1),
    }
    def_w, def_lanes = defaults.get(hw, (6.0, 2))
    lanes = def_lanes
    if tags.get("lanes") is not None:
        m_l = re.search(r"([0-9]+)", str(tags.get("lanes")))
        if m_l:
            lanes = max(1, min(12, int(m_l.group(1))))
    explicit_w = _parse_numeric_meters(tags.get("width"))
    if explicit_w is not None and 0.8 <= explicit_w <= 60.0:
        width_m = explicit_w
    elif tags.get("lanes") is not None:
        width_m = max(3.2, min(40.0, lanes * 3.4))
    else:
        width_m = def_w
    return round(width_m, 2), lanes


def _extract_element_coords(el: dict[str, Any]) -> list[tuple[float, float]]:
    """Extract ordered (lat, lon) points from an Overpass way or relation (outer ring)."""
    etype = el.get("type")
    if etype == "way":
        geom = el.get("geometry") or []
        return [
            (float(pt["lat"]), float(pt["lon"]))
            for pt in geom
            if pt.get("lat") is not None and pt.get("lon") is not None
        ]
    if etype == "relation":
        best: list[tuple[float, float]] = []
        for mem in el.get("members") or []:
            if mem.get("role") not in ("outer", "", None):
                continue
            geom = mem.get("geometry") or []
            pts = [
                (float(pt["lat"]), float(pt["lon"]))
                for pt in geom
                if pt.get("lat") is not None and pt.get("lon") is not None
            ]
            if len(pts) > len(best):
                best = pts
        return best
    return []


def _hydrate_osm_map_elements(raw_elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert OSM API 0.6 map.json flat node/way/relation elements into Overpass out-geom format."""
    nodes: dict[int, tuple[float, float]] = {}
    way_geoms: dict[int, list[dict[str, float]]] = {}
    out: list[dict[str, Any]] = []
    for el in raw_elements:
        if el.get("type") == "node" and el.get("id") is not None:
            lat = el.get("lat")
            lon = el.get("lon")
            if lat is not None and lon is not None:
                nodes[int(el["id"])] = (float(lat), float(lon))
                if el.get("tags"):
                    out.append(el)
    for el in raw_elements:
        if el.get("type") == "way" and el.get("id") is not None:
            geom = [
                {"lat": nodes[nid][0], "lon": nodes[nid][1]}
                for nid in (el.get("nodes") or [])
                if nid in nodes
            ]
            way_geoms[int(el["id"])] = geom
            if el.get("tags") and len(geom) >= 2:
                copy_el = dict(el)
                copy_el["geometry"] = geom
                out.append(copy_el)
    for el in raw_elements:
        if el.get("type") == "relation" and el.get("tags"):
            hydrated_members = []
            for mem in el.get("members") or []:
                if mem.get("type") == "way" and mem.get("ref") in way_geoms:
                    m_copy = dict(mem)
                    m_copy["geometry"] = way_geoms[int(mem["ref"])]
                    hydrated_members.append(m_copy)
            if hydrated_members:
                r_copy = dict(el)
                r_copy["members"] = hydrated_members
                out.append(r_copy)
    return out


def _fetch_overpass_chunk(south: float, west: float, north: float, east: float) -> tuple[list[dict[str, Any]], str]:
    """Query OpenStreetMap Overpass mirrors with retry/fallback + official OSM 0.6 map.json fallback."""
    bbox = f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"
    query = (
        "[out:json][timeout:10];\n"
        "(\n"
        f'  way["building"]({bbox});\n'
        f'  relation["building"]({bbox});\n'
        f'  way["highway"]({bbox});\n'
        f'  way["natural"~"water|wood|grassland|scrub|heath|cliff|bare_rock|sand|beach"]({bbox});\n'
        f'  relation["natural"="water"]({bbox});\n'
        f'  way["waterway"~"river|canal|stream|dock|riverbank"]({bbox});\n'
        f'  way["leisure"~"park|garden|playground|pitch|nature_reserve"]({bbox});\n'
        f'  way["landuse"~"forest|grass|meadow|recreation_ground|village_green|plaza|cemetery|reservoir|basin"]({bbox});\n'
        f'  way["place"="square"]({bbox});\n'
        f'  node["name"]["tourism"]({bbox});\n'
        f'  node["name"]["historic"]({bbox});\n'
        f'  node["name"]["man_made"]({bbox});\n'
        f'  node["name"]["amenity"~"theatre|cinema|museum|arts_centre|place_of_worship|university|townhall|library|fountain|cafe|restaurant"]({bbox});\n'
        f'  node["name"]["railway"~"station|subway_entrance|halt"]({bbox});\n'
        f'  node["name"]["natural"~"peak|cliff|waterfall|cave_entrance"]({bbox});\n'
        ");\n"
        "out body geom;"
    )
    headers = {"User-Agent": "AitherNet-ShadowBroker-WorldChunk/1.0 (https://aithernet.aitherium.com)"}
    with _OVERPASS_SEM:
        for mirror in _OVERPASS_MIRRORS:
            host_label = mirror.split("//", 1)[-1].split("/", 1)[0]
            try:
                with httpx.Client(timeout=10.0, headers=headers, follow_redirects=True) as client:
                    r = client.post(mirror, data={"data": query})
                    if r.status_code == 200:
                        payload = r.json()
                        elems = payload.get("elements")
                        if isinstance(elems, list):
                            return elems, host_label
                    logger.debug("Overpass mirror %s returned HTTP %s", host_label, r.status_code)
            except Exception as exc:
                logger.debug("Overpass mirror %s failed: %s", host_label, exc)

        # Final fallback: Official OpenStreetMap API v0.6 map.json (fast & reliable for 240m-600m chunks)
        try:
            with httpx.Client(timeout=12.0, headers=headers, follow_redirects=True) as client:
                r = client.get(
                    _OSM_MAP_API_URL,
                    params={"bbox": f"{west:.6f},{south:.6f},{east:.6f},{north:.6f}"},
                )
                if r.status_code == 200:
                    raw_elems = r.json().get("elements")
                    if isinstance(raw_elems, list):
                        return _hydrate_osm_map_elements(raw_elems), "api.openstreetmap.org"
        except Exception as exc:
            logger.debug("OSM 0.6 map.json fallback failed: %s", exc)
    return [], "overpass-unavailable"


def _fetch_terrain_grid(
    anchor_lat: float,
    anchor_lng: float,
    x_min: float,
    x_max: float,
    z_min: float,
    z_max: float,
    m_lat: float,
    m_lng: float,
    grid_size: int = 9,
) -> dict[str, Any]:
    """Fetch a 9x9 Open-Meteo elevation heightfield relative to the shared anchor elevation."""
    anchor_key = f"{anchor_lat:.4f}_{anchor_lng:.4f}"
    now = time.time()
    cached_anchor_elev: float | None = None
    with _CHUNK_LOCK:
        entry = _ANCHOR_ELEV_CACHE.get(anchor_key)
        if entry and (now - entry[0]) < _CHUNK_CACHE_TTL_S:
            cached_anchor_elev = entry[1]

    lats: list[str] = []
    lngs: list[str] = []
    span_x = x_max - x_min
    span_z = z_max - z_min
    denom = max(1, grid_size - 1)
    for iz in range(grid_size):
        z = z_min + (iz / denom) * span_z
        lat_pt = max(-85.0, min(85.0, anchor_lat - z / m_lat))
        for ix in range(grid_size):
            x = x_min + (ix / denom) * span_x
            lng_pt = anchor_lng + x / m_lng
            lats.append(f"{lat_pt:.5f}")
            lngs.append(f"{lng_pt:.5f}")

    need_anchor = cached_anchor_elev is None
    if need_anchor:
        lats.append(f"{anchor_lat:.5f}")
        lngs.append(f"{anchor_lng:.5f}")

    anchor_elev = float(cached_anchor_elev or 0.0)
    heights: list[list[float]] = [[0.0 for _ in range(grid_size)] for _ in range(grid_size)]
    min_rel = 0.0
    max_rel = 0.0
    terrain_ok = False

    with _ELEV_SEM:
        for attempt in range(2):
            try:
                with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                    r = client.get(
                        "https://api.open-meteo.com/v1/elevation",
                        params={"latitude": ",".join(lats), "longitude": ",".join(lngs)},
                    )
                    if r.status_code == 200:
                        elevs = r.json().get("elevation") or []
                        expected = grid_size * grid_size + (1 if need_anchor else 0)
                        if len(elevs) >= expected:
                            if need_anchor:
                                anchor_elev = float(elevs[grid_size * grid_size] or 0.0)
                                with _CHUNK_LOCK:
                                    _ANCHOR_ELEV_CACHE[anchor_key] = (now, anchor_elev)
                            rels: list[float] = []
                            for iz in range(grid_size):
                                row: list[float] = []
                                for ix in range(grid_size):
                                    v = float(elevs[iz * grid_size + ix] or anchor_elev) - anchor_elev
                                    vr = round(v, 2)
                                    row.append(vr)
                                    rels.append(vr)
                                heights[iz] = row
                            if rels:
                                min_rel = min(rels)
                                max_rel = max(rels)
                            terrain_ok = True
                            break
            except Exception as exc:
                logger.debug("Open-Meteo elevation grid attempt %d fallback: %s", attempt + 1, exc)
            if attempt == 0:
                time.sleep(0.35)

    return {
        "available": terrain_ok,
        "grid_size": grid_size,
        "anchor_elevation_m": round(anchor_elev, 2),
        "min_rel_m": round(min_rel, 2),
        "max_rel_m": round(max_rel, 2),
        "heights_m": heights,
    }


def _get_cached_chunk_weather(lat: float, lng: float) -> dict[str, Any]:
    key = f"{round(lat, 2):.2f}_{round(lng, 2):.2f}"
    now = time.time()
    with _CHUNK_LOCK:
        hit = _WEATHER_CACHE.get(key)
        if hit and (now - hit[0]) < _WEATHER_CACHE_TTL_S:
            return dict(hit[1])
        wx_lock = _WEATHER_INFLIGHT.setdefault(key, threading.Lock())
    with wx_lock:
        now2 = time.time()
        with _CHUNK_LOCK:
            hit2 = _WEATHER_CACHE.get(key)
            if hit2 and (now2 - hit2[0]) < _WEATHER_CACHE_TTL_S:
                return dict(hit2[1])
        full = _collect_live_weather(lat, lng, force_weather_retry=False)
        snap = {
            "available": bool(full.get("available")),
            "temp_c": full.get("temp_c"),
            "wind_kmh": full.get("wind_kmh"),
            "cloud_cover_pct": full.get("cloud_cover_pct"),
            "precipitation_mm": full.get("precipitation_mm"),
            "weather_code": full.get("weather_code"),
            "condition": full.get("condition") or "Unknown",
            "is_day": full.get("is_day"),
        }
        if snap["available"]:
            with _CHUNK_LOCK:
                _WEATHER_CACHE[key] = (now2, snap)
        return dict(snap)


def _parse_overpass_elements_to_chunk(
    elements: list[dict[str, Any]],
    anchor_lat: float,
    anchor_lng: float,
    m_lat: float,
    m_lng: float,
) -> dict[str, list[dict[str, Any]]]:
    buildings: list[dict[str, Any]] = []
    roads: list[dict[str, Any]] = []
    water: list[dict[str, Any]] = []
    parks: list[dict[str, Any]] = []
    pois: list[dict[str, Any]] = []

    seen_ids: set[str] = set()
    for el in elements:
        etype = str(el.get("type") or "")
        eid = el.get("id")
        if eid is None:
            continue
        osm_id = f"{etype}/{eid}"
        if osm_id in seen_ids:
            continue
        seen_ids.add(osm_id)
        tags = el.get("tags") or {}
        if not isinstance(tags, dict) or not tags:
            continue

        name = str(tags.get("name:en") or tags.get("name") or "").strip()[:100]

        if etype == "node":
            n_lat = el.get("lat")
            n_lng = el.get("lon")
            if n_lat is None or n_lng is None or not name:
                continue
            pt = _latlng_to_local(float(n_lat), float(n_lng), anchor_lat, anchor_lng, m_lat, m_lng)
            cat = str(
                tags.get("tourism")
                or tags.get("historic")
                or tags.get("man_made")
                or tags.get("natural")
                or tags.get("railway")
                or tags.get("amenity")
                or "poi"
            )
            pois.append({
                "osm_id": osm_id,
                "name": name,
                "category": cat,
                "x": pt[0],
                "z": pt[1],
                "lat": round(float(n_lat), 6),
                "lng": round(float(n_lng), 6),
            })
            continue

        raw_coords = _extract_element_coords(el)
        if len(raw_coords) < 2:
            continue
        local_pts = [_latlng_to_local(la, lo, anchor_lat, anchor_lng, m_lat, m_lng) for la, lo in raw_coords]
        is_closed = len(local_pts) >= 4 and local_pts[0] == local_pts[-1]

        # 1) Buildings
        if tags.get("building") and str(tags.get("building")).lower() != "no":
            ring = local_pts[:-1] if is_closed else local_pts
            if len(ring) >= 3:
                height_m, min_height_m, levels = _estimate_building_height(tags, osm_id)
                cx_m = round(sum(p[0] for p in ring) / len(ring), 2)
                cz_m = round(sum(p[1] for p in ring) / len(ring), 2)
                is_lm = bool(
                    name
                    or tags.get("tourism")
                    or tags.get("historic")
                    or tags.get("amenity") in ("theatre", "museum", "place_of_worship", "townhall", "university")
                )
                buildings.append({
                    "osm_id": osm_id,
                    "name": name,
                    "building_type": str(tags.get("building") or "yes"),
                    "height_m": height_m,
                    "min_height_m": min_height_m,
                    "levels": levels,
                    "roof_shape": str(tags.get("roof:shape") or "flat"),
                    "material": str(tags.get("building:material") or tags.get("material") or ""),
                    "color": str(tags.get("building:colour") or tags.get("colour") or ""),
                    "is_landmark": is_lm,
                    "center": [cx_m, cz_m],
                    "footprint": ring,
                })
            continue

        # 2) Water (polygons and rivers/canals)
        is_water = (
            tags.get("natural") == "water"
            or bool(tags.get("waterway"))
            or tags.get("landuse") in ("reservoir", "basin")
        )
        if is_water:
            wtype = str(tags.get("waterway") or tags.get("natural") or tags.get("landuse") or "water")
            kind = "polygon" if (is_closed and wtype not in ("river", "canal", "stream")) else "polyline"
            pts_out = local_pts[:-1] if (kind == "polygon" and is_closed) else local_pts
            if len(pts_out) >= (3 if kind == "polygon" else 2):
                def_w = {"river": 18.0, "canal": 10.0, "stream": 3.5, "dock": 24.0}.get(wtype, 12.0)
                w_m = _parse_numeric_meters(tags.get("width")) or def_w
                water.append({
                    "osm_id": osm_id,
                    "name": name,
                    "kind": kind,
                    "water_type": wtype,
                    "width_m": round(float(w_m), 2),
                    "points": pts_out,
                })
            continue

        # 3) Parks / Landuse / Natural terrain overlays (including pedestrian plazas)
        is_park_or_land = (
            bool(tags.get("leisure"))
            or tags.get("landuse") in ("forest", "grass", "meadow", "recreation_ground", "village_green", "plaza", "cemetery")
            or tags.get("natural") in ("wood", "grassland", "scrub", "heath", "cliff", "bare_rock", "sand", "beach")
            or tags.get("place") == "square"
            or (tags.get("highway") == "pedestrian" and tags.get("area") == "yes")
        )
        if is_park_or_land:
            cat = str(
                tags.get("leisure")
                or tags.get("natural")
                or tags.get("landuse")
                or ("plaza" if tags.get("place") == "square" or tags.get("highway") == "pedestrian" else "park")
            )
            kind = "polygon" if is_closed else "polyline"
            pts_out = local_pts[:-1] if (kind == "polygon" and is_closed) else local_pts
            if len(pts_out) >= (3 if kind == "polygon" else 2):
                parks.append({
                    "osm_id": osm_id,
                    "name": name,
                    "kind": kind,
                    "category": cat,
                    "points": pts_out,
                })
            continue

        # 4) Roads / Streets
        hw = str(tags.get("highway") or "").strip()
        if hw:
            width_m, lanes = _estimate_road_dims(tags, hw)
            bridge = str(tags.get("bridge") or "").lower() not in ("", "no", "false")
            tunnel = str(tags.get("tunnel") or "").lower() not in ("", "no", "false")
            try:
                layer = int(tags.get("layer") or 0)
            except (TypeError, ValueError):
                layer = 1 if bridge else (-1 if tunnel else 0)
            roads.append({
                "osm_id": osm_id,
                "name": name,
                "highway": hw,
                "width_m": width_m,
                "lanes": lanes,
                "bridge": bridge,
                "tunnel": tunnel,
                "layer": layer,
                "surface": str(tags.get("surface") or ""),
                "points": local_pts,
            })

    return {
        "buildings": buildings[:450],
        "roads": roads[:350],
        "water": water[:80],
        "parks": parks[:120],
        "pois": pois[:50],
    }


def get_world_chunk(
    *,
    lat: float,
    lng: float,
    cx: int = 0,
    cz: int = 0,
    chunk_m: int = 240,
) -> dict[str, Any]:
    """Build or serve a cached real-world 3D procedural chunk (OSM geometry + 9x9 elevation + live weather)."""
    anchor_lat = max(-85.0, min(85.0, float(lat)))
    anchor_lng = max(-180.0, min(180.0, float(lng)))
    cx_i = int(cx)
    cz_i = int(cz)
    size_m = max(80, min(600, int(chunk_m)))

    m_lat, m_lng = _local_meters_factors(anchor_lat)
    x_min = round((cx_i - 0.5) * size_m, 2)
    x_max = round((cx_i + 0.5) * size_m, 2)
    z_min = round((cz_i - 0.5) * size_m, 2)
    z_max = round((cz_i + 0.5) * size_m, 2)

    south = max(-85.0, min(85.0, anchor_lat - z_max / m_lat))
    north = max(-85.0, min(85.0, anchor_lat - z_min / m_lat))
    west = anchor_lng + x_min / m_lng
    east = anchor_lng + x_max / m_lng

    chunk_key = _SAFE_SLUG_RE.sub("_", f"{anchor_lat:.4f}_{anchor_lng:.4f}_{cx_i}_{cz_i}_{size_m}")
    cache_path = _chunks_dir() / f"{chunk_key}.json"

    with _CHUNK_LOCK:
        key_lock = _CHUNK_INFLIGHT.setdefault(chunk_key, threading.Lock())

    with key_lock:
        if cache_path.is_file():
            try:
                age_s = time.time() - cache_path.stat().st_mtime
                if age_s < _CHUNK_CACHE_TTL_S:
                    cached_doc = json.loads(cache_path.read_text(encoding="utf-8"))
                    if isinstance(cached_doc, dict) and cached_doc.get("ok"):
                        cached_doc["cached"] = True
                        cached_doc["weather"] = _get_cached_chunk_weather(
                            (south + north) / 2.0, (west + east) / 2.0
                        )
                        return cached_doc
            except Exception as exc:
                logger.debug("Chunk cache read miss for %s: %s", chunk_key, exc)

        # Pad Overpass query slightly (+12m) so boundary buildings aren't lost
        pad_lat = 12.0 / m_lat
        pad_lng = 12.0 / m_lng
        q_south = max(-85.0, south - pad_lat)
        q_north = min(85.0, north + pad_lat)
        q_west = west - pad_lng
        q_east = east + pad_lng

        with ThreadPoolExecutor(max_workers=3) as pool:
            f_osm = pool.submit(_fetch_overpass_chunk, q_south, q_west, q_north, q_east)
            f_terr = pool.submit(
                _fetch_terrain_grid,
                anchor_lat,
                anchor_lng,
                x_min,
                x_max,
                z_min,
                z_max,
                m_lat,
                m_lng,
                9,
            )
            f_wx = pool.submit(_get_cached_chunk_weather, (south + north) / 2.0, (west + east) / 2.0)

            elements, overpass_source = f_osm.result()
            terrain = f_terr.result()
            weather = f_wx.result()

        parsed = _parse_overpass_elements_to_chunk(elements, anchor_lat, anchor_lng, m_lat, m_lng)

        # Mitigate Copernicus DSM skyscraper-roof artifacts in dense high-rise cores
        # (e.g. Midtown Manhattan where 90m DSM reflects 120m rooftops rather than street level),
        # while preserving 100% raw terrain relief on cliffs, valleys, canyons, and rural terrain.
        bldgs = parsed["buildings"]
        max_bldg_h = max((float(b.get("height_m") or 0.0) for b in bldgs), default=0.0)
        raw_relief = float(terrain.get("max_rel_m") or 0.0) - float(terrain.get("min_rel_m") or 0.0)
        if len(bldgs) >= 15 and max_bldg_h >= 45.0 and raw_relief > 35.0:
            scale = 0.12
            damped_rows = [
                [round(float(v) * scale, 2) for v in row]
                for row in (terrain.get("heights_m") or [])
            ]
            flat_vals = [v for row in damped_rows for v in row]
            terrain["heights_m"] = damped_rows
            terrain["min_rel_m"] = min(flat_vals) if flat_vals else 0.0
            terrain["max_rel_m"] = max(flat_vals) if flat_vals else 0.0
            terrain["dsm_urban_damped"] = True

        chunk_doc: dict[str, Any] = {
            "ok": True,
            "chunk_key": chunk_key,
            "cached": False,
            "source": overpass_source,
            "anchor": {
                "lat": round(anchor_lat, 6),
                "lng": round(anchor_lng, 6),
                "elevation_m": terrain.get("anchor_elevation_m", 0.0),
            },
            "chunk": {
                "cx": cx_i,
                "cz": cz_i,
                "chunk_m": size_m,
                "x_min": x_min,
                "x_max": x_max,
                "z_min": z_min,
                "z_max": z_max,
            },
            "coordinate_frame": {
                "x": "east_m",
                "y": "up_m",
                "z": "south_m",
                "meters_per_deg_lat": round(m_lat, 3),
                "meters_per_deg_lng": round(m_lng, 3),
            },
            "bbox": {
                "south": round(south, 6),
                "west": round(west, 6),
                "north": round(north, 6),
                "east": round(east, 6),
            },
            "terrain": terrain,
            "weather": weather,
            "buildings": parsed["buildings"],
            "roads": parsed["roads"],
            "water": parsed["water"],
            "parks": parsed["parks"],
            "pois": parsed["pois"],
            "counts": {
                "buildings": len(parsed["buildings"]),
                "roads": len(parsed["roads"]),
                "water": len(parsed["water"]),
                "parks": len(parsed["parks"]),
                "pois": len(parsed["pois"]),
            },
        }
        # Only persist to disk cache when Overpass succeeded AND terrain resolved (or fallback cleanly)
        if overpass_source != "overpass-unavailable" and terrain.get("available", True):
            try:
                _atomic_write_json(cache_path, chunk_doc)
            except Exception as exc:
                logger.debug("Chunk cache write skipped: %s", exc)
        return chunk_doc


def get_expedition_world_chunk(
    expedition_id: str,
    *,
    cx: int = 0,
    cz: int = 0,
    chunk_m: int = 240,
    stop_index: int = 0,
) -> dict[str, Any] | None:
    """Resolve an expedition's stop anchor coordinates and return its real-world 3D chunk."""
    doc = get_expedition(expedition_id)
    if not doc:
        return None
    stops = doc.get("stops") or []
    lat: float | None = None
    lng: float | None = None
    label = str(doc.get("destination_label") or doc.get("title") or expedition_id)
    if stops:
        idx = max(0, min(len(stops) - 1, int(stop_index)))
        st = stops[idx]
        if st.get("lat") is not None and st.get("lng") is not None:
            lat = float(st["lat"])
            lng = float(st["lng"])
            label = str(st.get("display_name") or st.get("query") or label)
    if lat is None or lng is None:
        pos = doc.get("current_position") or doc.get("origin") or _ORIGIN_HQ
        lat = float(pos.get("lat", _ORIGIN_HQ["lat"]))
        lng = float(pos.get("lng", _ORIGIN_HQ["lng"]))

    chunk = get_world_chunk(lat=lat, lng=lng, cx=cx, cz=cz, chunk_m=chunk_m)
    chunk["expedition_id"] = expedition_id
    chunk["stop_index"] = int(stop_index)
    chunk["label"] = label
    chunk["agent_persona"] = doc.get("agent_persona") or "aither"
    return chunk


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


def _compact_stops_for_llm(stops: list[dict[str, Any]], *, max_total_chars: int = 11500) -> list[dict[str, Any]]:
    """Build evenly-budgeted, valid-JSON stop summaries so ALL stops fit without ever truncating mid-JSON."""
    if not stops:
        return []
    n = len(stops)
    tiers = [
        # (landmarks, wiki, wiki_chars, web, web_chars, vision, vision_chars, flights, cctv)
        (6 if n <= 2 else 4, 3 if n <= 2 else 2, 260 if n <= 2 else 180, 4 if n <= 2 else 2, 200 if n <= 2 else 140, 3, 240, 3, 3),
        (3, 1, 160, 2, 120, 2, 180, 2, 2),
        (2, 1, 100, 1, 90, 1, 140, 1, 1),
        (1, 0, 0, 0, 0, 1, 100, 0, 0),
    ]
    built: list[dict[str, Any]] = []
    for lm_n, wk_n, wk_c, wb_n, wb_c, vn_n, vn_c, fl_n, cc_n in tiers:
        built = []
        for idx, s in enumerate(stops):
            w = s.get("weather") or {}
            sensors = s.get("sensors") or {}
            entry: dict[str, Any] = {
                "stop_index": idx,
                "place": s.get("display_name") or s.get("query"),
                "lat": s.get("lat"),
                "lng": s.get("lng"),
                "country": s.get("country"),
                "elevation_m": s.get("elevation_m"),
                "transit_km": s.get("transit_km"),
                "pass_count": s.get("pass_count", 1),
                "weather": {
                    "condition": w.get("condition"),
                    "temp_c": w.get("temp_c"),
                    "wind_kmh": w.get("wind_kmh"),
                    "wind_gusts_kmh": w.get("wind_gusts_kmh"),
                    "cloud_cover_pct": w.get("cloud_cover_pct"),
                    "visibility_km": w.get("visibility_km"),
                    "weather_hold_triggered": w.get("weather_hold_triggered"),
                    "weather_hold_reason": w.get("weather_hold_reason"),
                    "next_clear_window": w.get("next_clear_window"),
                },
                "sensor_counts": sensors.get("counts"),
                "power_mw": sensors.get("total_capacity_mw"),
                "photo_count": len(s.get("photos") or []),
            }
            if lm_n > 0:
                entry["landmarks"] = [
                    {"name": lm.get("name"), "category": lm.get("category"), "dist_km": lm.get("dist_km")}
                    for lm in (s.get("landmarks") or [])[:lm_n]
                ]
            if vn_n > 0:
                v_list = [vn for vn in (s.get("vision_notes") or []) if vn.get("verified")] or (s.get("vision_notes") or [])
                entry["vision_notes"] = [
                    {
                        "source_type": vn.get("source_type"),
                        "title": str(vn.get("title") or "")[:64],
                        "observation": str(vn.get("observation") or "")[:vn_c],
                    }
                    for vn in v_list[:vn_n]
                ]
            if wk_n > 0:
                entry["wikipedia"] = [
                    {"title": a.get("title"), "extract": str(a.get("extract") or "")[:wk_c]}
                    for a in (s.get("wikipedia") or [])[:wk_n]
                ]
            if wb_n > 0:
                entry["web_intel"] = [
                    {"title": str(wi.get("title") or "")[:80], "snippet": str(wi.get("snippet") or "")[:wb_c]}
                    for wi in (s.get("web_intel") or [])[:wb_n]
                ]
            if fl_n > 0:
                entry["nearest_flights"] = (sensors.get("nearest_flights") or [])[:fl_n]
            if cc_n > 0:
                entry["nearest_cctv"] = [
                    {"name": c.get("name"), "dist_km": c.get("dist_km")}
                    for c in (sensors.get("nearest_cctv") or [])[:cc_n]
                ]
            built.append(entry)
        if len(json.dumps(built, ensure_ascii=False, separators=(",", ":"))) <= max_total_chars:
            return built
    return built


def _synthesize_expedition_report(doc: dict[str, Any]) -> dict[str, Any]:
    """Synthesize vivid, grounded Field Report via sovereign local aitherzeal-35b ($0)."""
    micro_url = os.environ.get("AITHER_MICROSCHEDULER_URL", "https://aitheros-microscheduler:8150").strip().rstrip("/")
    model = _pick_local_model(micro_url)

    compact_stops = _compact_stops_for_llm(doc.get("stops") or [], max_total_chars=11500)

    steering_list = [
        {"ts": sd.get("ts"), "instruction": sd.get("instruction")}
        for sd in (doc.get("steering_directives") or [])[-5:]
    ]
    steering_block = (
        f"OPERATOR STEERING DIRECTIVES (address these explicitly in the report):\n"
        f"{json.dumps(steering_list, ensure_ascii=False)}\n\n"
        if steering_list
        else ""
    )

    evidence_json = json.dumps(compact_stops, ensure_ascii=False, separators=(",", ":"))
    prompt = (
        "You are an elite field correspondent and geospatial engineer writing an AitherNet / ShadowBroker "
        "Autonomous World Expedition Report inspired by documentary exploration of 'Impossible Places' "
        "and 'Human Engineering vs. Nature'.\n"
        "STRICT RULES:\n"
        "1. Use ONLY the verified live evidence provided below — NEVER invent measurements, names, or weather.\n"
        "2. Write with crisp, vivid, documentary storytelling — zero corporate fluff.\n"
        "3. Cover EVERY stop in the itinerary evenly (compare all stops when multi-stop!), highlight Human Engineering vs. Nature, incorporate any verified aither-vision satellite/camera observations, AND weave any real weather hold / return pass into the story.\n"
        "4. Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        '  "headline": "punchy documentary title",\n'
        '  "subtitle": "one-line field hook",\n'
        '  "field_verdict": "2-4 word uppercase verdict e.g. ENGINEERING MARVEL or WEATHER-TESTED DISPATCH",\n'
        '  "executive_dispatch": "2 crisp paragraphs summarizing what the agent actually found across all stops",\n'
        '  "human_vs_nature": "1-2 paragraphs answering how human engineering confronts nature here",\n'
        '  "weather_story": "1 paragraph on real conditions and any Pass 2 weather adaptation",\n'
        '  "scores": {"overall_wonder": 0-100, "engineering_audacity": 0-100, "natural_drama": 0-100, "remoteness": 0-100, "live_activity": 0-100},\n'
        '  "chapters": [{"title": "01 · ...", "body": "..."}, {"title": "02 · ...", "body": "..."}, {"title": "03 · ...", "body": "..."}, {"title": "04 · ...", "body": "..."}],\n'
        '  "field_highlights": [{"category": "ENGINEERING|NATURE|SENSOR|WEATHER|VISION|EYEWITNESS", "title": "...", "detail": "...", "evidence_source": "..."}],\n'
        '  "voice_script": "2-3 punchy spoken sentences for the audio field dispatch (plain English, no markdown)"\n'
        "}\n\n"
        f"EXPEDITION CONTEXT:\n"
        f"Title: {doc.get('title')}\n"
        f"Agent: {doc.get('agent_name')} ({doc.get('agent_persona')})\n"
        f"Stops Count: {len(compact_stops)}\n"
        f"Focus: {doc.get('focus')}\n"
        f"Mission Brief: {doc.get('mission_brief')}\n\n"
        f"{steering_block}"
        f"VERIFIED LIVE EVIDENCE ({len(compact_stops)} STOP(S)):\n{evidence_json}"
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

        def _emit_sub_agents(stop_idx: int, states: dict[str, dict[str, str]], pct: int, msg: str) -> None:
            doc["sub_agents"] = dict(states)
            _emit_step(
                doc,
                event_type="sub_agent_status",
                phase="sub_agents",
                progress_pct=pct,
                stop_index=stop_idx,
                message=msg,
                detail={"stop_index": stop_idx, "sub_agents": dict(states)},
                persist=False,
            )

        for idx, st in enumerate(stops):
            if _is_cancelled(expedition_id):
                doc["status"] = "cancelled"
                _emit_step(
                    doc,
                    event_type="cancelled",
                    phase="cancelled",
                    progress_pct=int(doc.get("progress_pct") or 0),
                    status="cancelled",
                    message="Expedition cancelled by operator directive.",
                )
                return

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
                progress_pct=int(base_pct + span_per_stop * 0.05),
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

            # 2) Stream smooth 12-step great-circle agent transit waypoints
            short_dest = geo["display_name"].split(",")[0]
            arc = _great_circle_points(prev_lat, prev_lng, geo["lat"], geo["lng"], steps=12)
            for step_i in range(1, 13):
                if _is_cancelled(expedition_id):
                    doc["status"] = "cancelled"
                    _emit_step(
                        doc,
                        event_type="cancelled",
                        phase="cancelled",
                        progress_pct=int(doc.get("progress_pct") or 0),
                        status="cancelled",
                        message="Expedition cancelled in transit by operator directive.",
                    )
                    return
                frac = step_i / 12.0
                pt = arc[min(step_i, len(arc) - 1)]
                _emit_step(
                    doc,
                    event_type="agent_position",
                    phase="transit",
                    progress_pct=int(base_pct + span_per_stop * (0.06 + 0.14 * frac)),
                    stop_index=idx,
                    message=(
                        f"In transit to {short_dest} "
                        f"({int(transit_km * frac):,} / {int(transit_km):,} km · HDG {int(bearing)}° · leg {step_i}/12)"
                        if step_i < 12
                        else f"Arrived on station over {short_dest} ({geo['lat']:.4f}, {geo['lng']:.4f})"
                    ),
                    detail={"transit_step": step_i, "transit_total": 12, "transit_frac": round(frac, 3)},
                    position={
                        "lat": pt[1],
                        "lng": pt[0],
                        "bearing_deg": bearing,
                        "mode": "transit" if step_i < 12 else "on_station",
                        "status_label": f"En route to {short_dest}" if step_i < 12 else f"On station · {short_dest}",
                    },
                    persist=(step_i == 12),
                )
                time.sleep(0.08)

            sub_states: dict[str, dict[str, str]] = {
                "weather": {"status": "active", "summary": "Querying Open-Meteo"},
                "sensors": {"status": "queued", "summary": "Standing by"},
                "landmarks": {"status": "queued", "summary": "Standing by"},
                "vision": {"status": "queued", "summary": "Standing by"},
                "microsec": {"status": "queued", "summary": "Standing by"},
            }
            _emit_sub_agents(idx, sub_states, int(base_pct + span_per_stop * 0.22), f"Sub-agent fan-out initialized at {short_dest}")

            # 3) Live Weather Check + Authentic Weather Hold / Return Pass
            st["status"] = "weather_check"
            _emit_step(
                doc,
                event_type="phase_started",
                phase="weather_recon",
                progress_pct=int(base_pct + span_per_stop * 0.24),
                stop_index=idx,
                message=f"Checking live local meteorology & optical visibility at {short_dest}…",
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
            sub_states["weather"] = {
                "status": "done",
                "summary": f"{weather.get('condition', 'Checked')} · {weather.get('temp_c', '—')}°C",
            }

            if weather.get("weather_hold_triggered"):
                st["pass_count"] = max(2, int(st.get("pass_count") or 1) + 1)
                _emit_step(
                    doc,
                    event_type="weather_hold",
                    phase="weather_hold",
                    progress_pct=int(base_pct + span_per_stop * 0.30),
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
                time.sleep(0.25)
                _emit_step(
                    doc,
                    event_type="return_pass",
                    phase="return_pass",
                    progress_pct=int(base_pct + span_per_stop * 0.35),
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
                    progress_pct=int(base_pct + span_per_stop * 0.34),
                    stop_index=idx,
                    message=(
                        f"Weather clear for recon: {weather.get('condition')} · {weather.get('temp_c')}°C · "
                        f"Cloud {weather.get('cloud_cover_pct')}% · Visibility {weather.get('visibility_km')} km"
                    ),
                    detail={"weather": weather},
                )

            # 4) ShadowBroker Live Geospatial Sensor Sweep
            st["status"] = "sensor_sweep"
            sub_states["sensors"] = {"status": "active", "summary": f"Scanning {int(radius_km)} km radius"}
            _emit_sub_agents(idx, sub_states, int(base_pct + span_per_stop * 0.38), "Sensor scout sweeping airspace, CCTV & satellites")
            _emit_step(
                doc,
                event_type="phase_started",
                phase="shadowbroker_sensors",
                progress_pct=int(base_pct + span_per_stop * 0.40),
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
            sub_states["sensors"] = {
                "status": "done",
                "summary": f"{c.get('commercial_flights', 0)} flights · {c.get('cctv', 0)} CCTV · {c.get('satellites', 0)} sats",
            }
            _emit_step(
                doc,
                event_type="discovery",
                phase="shadowbroker_sensors",
                progress_pct=int(base_pct + span_per_stop * 0.50),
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
            sub_states["landmarks"] = {"status": "active", "summary": "Overpass + Wikipedia + AitherSearch"}
            _emit_sub_agents(idx, sub_states, int(base_pct + span_per_stop * 0.54), "Ground scouts deployed in parallel")
            _emit_step(
                doc,
                event_type="phase_started",
                phase="ground_recon",
                progress_pct=int(base_pct + span_per_stop * 0.56),
                stop_index=idx,
                message="Deploying ground scouts: OSM Overpass structures, Wikipedia/Commons imagery & sovereign AitherSearch…",
                position={
                    "lat": geo["lat"],
                    "lng": geo["lng"],
                    "bearing_deg": bearing,
                    "mode": "ground_recon",
                    "status_label": "Mapping ground landmarks & capturing photos",
                },
            )
            place_search_term = str(st.get("query") or short_dest)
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
            sub_states["landmarks"] = {
                "status": "done",
                "summary": f"{len(landmarks)} landmarks · {len(merged_photos)} photos",
            }

            _emit_step(
                doc,
                event_type="discovery",
                phase="ground_recon",
                progress_pct=int(base_pct + span_per_stop * 0.72),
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

            # 5b) Visual Eyes + Sovereign aither-vision AI Analysis
            st["status"] = "vision_recon"
            sub_states["vision"] = {"status": "active", "summary": "ESRI satellite + aither-vision"}
            _emit_sub_agents(idx, sub_states, int(base_pct + span_per_stop * 0.76), "Visual scout inspecting ESRI satellite & camera imagery")
            _emit_step(
                doc,
                event_type="phase_started",
                phase="visual_eyes",
                progress_pct=int(base_pct + span_per_stop * 0.78),
                stop_index=idx,
                message=f"Activating Visual Eyes: ESRI World Imagery tile + CCTV/photos -> local aither-vision AI…",
                position={
                    "lat": geo["lat"],
                    "lng": geo["lng"],
                    "bearing_deg": bearing,
                    "mode": "vision_recon",
                    "status_label": "Analyzing satellite & camera visuals (aither-vision)",
                },
            )
            satellite_info, vision_notes = _collect_visual_eyes(st)
            st["satellite"] = satellite_info
            st["vision_notes"] = vision_notes
            verified_v = sum(1 for vn in vision_notes if vn.get("verified"))
            sub_states["vision"] = {
                "status": "done",
                "summary": f"{verified_v}/{len(vision_notes)} vision notes verified",
            }
            _emit_step(
                doc,
                event_type="discovery",
                phase="visual_eyes",
                progress_pct=int(base_pct + span_per_stop * 0.88),
                stop_index=idx,
                message=(
                    f"Visual Eyes logged {len(vision_notes)} observation(s) ({verified_v} aither-vision verified) "
                    f"from ESRI z16 satellite tile & field frames."
                ),
                detail={
                    "satellite_tile_url": satellite_info.get("tile_url"),
                    "vision_notes_count": len(vision_notes),
                    "verified_count": verified_v,
                },
            )

            # 6) Zero-Libc Tactical Verification
            sub_states["microsec"] = {"status": "active", "summary": "awzeal_microsec verify"}
            microsec_res = _run_microsec_field_check(st, expedition_id)
            st["microsec"] = microsec_res
            st["status"] = "completed"
            sub_states["microsec"] = {
                "status": "done",
                "summary": f"risk={microsec_res.get('risk_score', 'n/a')} ({microsec_res.get('exec_us', 0)} µs)",
            }
            _emit_sub_agents(idx, sub_states, int(base_pct + span_per_stop * 0.94), f"All sub-agents complete for {short_dest}")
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

        if _is_cancelled(expedition_id):
            doc["status"] = "cancelled"
            _emit_step(
                doc,
                event_type="cancelled",
                phase="cancelled",
                progress_pct=int(doc.get("progress_pct") or 0),
                status="cancelled",
                message="Expedition cancelled prior to report synthesis.",
            )
            return

        # Merge any mid-mission steering directives added while stops ran
        _merge_external_doc_updates(doc)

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
        "steering_directives": [],
        "qa_history": [],
        "sub_agents": {},
        "cancel_requested": False,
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
    with _CANCEL_LOCK:
        _CANCEL_FLAGS.discard(expedition_id)
    doc["status"] = "queued"
    doc["phase"] = "return_pass_queued"
    doc["progress_pct"] = 2
    doc["cancel_requested"] = False
    doc["error"] = ""
    _save_expedition_doc(doc)
    _EXECUTOR.submit(_execute_expedition_worker, expedition_id, public_base_url=public_base_url, is_retry_pass=True)
    return {"ok": True, "expedition_id": expedition_id, "status": "queued", "mode": "return_pass"}


def steer_expedition(
    expedition_id: str,
    instruction: str,
    *,
    priority: str = "high",
) -> dict[str, Any]:
    """Inject a live steering directive into an expedition, broadcast SSE, and run a targeted AitherSearch probe."""
    clean_instr = str(instruction or "").strip()
    if not clean_instr:
        raise ValueError("Steering instruction must not be empty.")
    doc = get_expedition(expedition_id)
    if not doc:
        return {"ok": False, "error": "not_found"}

    dest_label = str(doc.get("destination_label") or doc.get("title") or "")
    focus = str(doc.get("focus") or "human_vs_nature")
    probe_results, probe_photos = _collect_aither_search(f"{dest_label} {clean_instr[:140]}", focus)

    now = _utc_iso()
    directive = {
        "id": f"steer-{secrets.token_hex(4)}",
        "ts": now,
        "instruction": clean_instr[:600],
        "priority": str(priority or "high").lower(),
        "probe_results": probe_results[:5],
        "status": "applied",
    }

    with _LOCK:
        latest = get_expedition(expedition_id) or doc
        latest.setdefault("steering_directives", []).append(directive)
        # Attach unique probe intel to the active (or first) stop so synthesis & Q&A see it immediately
        stops = latest.get("stops") or []
        if stops and probe_results:
            target_stop = next(
                (s for s in stops if s.get("status") not in ("completed",)),
                stops[0],
            )
            existing_urls = {w.get("url") for w in (target_stop.get("web_intel") or []) if w.get("url")}
            w_list = target_stop.setdefault("web_intel", [])
            for pr in probe_results[:4]:
                if pr.get("url") and pr["url"] not in existing_urls:
                    w_list.append(pr)
                    existing_urls.add(pr["url"])
            if probe_photos:
                p_list = target_stop.setdefault("photos", [])
                seen_p = {p.get("url") for p in p_list if p.get("url")}
                for pp in probe_photos[:2]:
                    if pp.get("url") and pp["url"] not in seen_p and len(p_list) < 12:
                        p_list.append(pp)
                        seen_p.add(pp["url"])

        _emit_step(
            latest,
            event_type="steered",
            phase=str(latest.get("phase") or "steered"),
            progress_pct=int(latest.get("progress_pct") or 0),
            message=(
                f"OPERATOR STEERING APPLIED: {clean_instr[:140]} "
                f"(+{len(probe_results)} targeted AitherSearch intel hits)"
            ),
            detail={
                "directive": directive,
                "probe_count": len(probe_results),
            },
            persist=True,
        )

    _emit_flux_sync(
        "expedition.steered",
        {
            "expedition_id": expedition_id,
            "directive_id": directive["id"],
            "instruction": clean_instr[:180],
            "probe_count": len(probe_results),
        },
    )
    return {
        "ok": True,
        "expedition_id": expedition_id,
        "status": latest.get("status"),
        "directive": directive,
    }


def cancel_expedition(expedition_id: str) -> dict[str, Any]:
    """Request clean cancellation of a queued or running expedition."""
    doc = get_expedition(expedition_id)
    if not doc:
        return {"ok": False, "error": "not_found"}
    if doc.get("status") in ("completed", "failed", "cancelled", "interrupted"):
        return {"ok": True, "expedition_id": expedition_id, "status": doc.get("status"), "already_terminal": True}
    with _CANCEL_LOCK:
        _CANCEL_FLAGS.add(expedition_id)
    with _LOCK:
        latest = get_expedition(expedition_id) or doc
        latest["cancel_requested"] = True
        _emit_step(
            latest,
            event_type="cancelled",
            phase="cancelled",
            progress_pct=int(latest.get("progress_pct") or 0),
            status="cancelled",
            message="Expedition cancelled by operator.",
            persist=True,
        )
    return {"ok": True, "expedition_id": expedition_id, "status": "cancelled"}


def _build_grounded_qa_context(doc: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Build evenly-budgeted strictly-grounded evidence bundle preserving ALL stops and citation labels for Q&A."""
    citations: list[str] = []
    raw_stops = doc.get("stops") or []
    for st in raw_stops:
        w = st.get("weather") or {}
        if w.get("available"):
            citations.append("Open-Meteo Live Weather")
        sensors = st.get("sensors") or {}
        if sensors.get("counts"):
            citations.append("ShadowBroker Live Sensors")
        if st.get("landmarks"):
            citations.append("OpenStreetMap Overpass")
        if st.get("wikipedia"):
            citations.append("Wikipedia / Wikimedia Commons")
        if st.get("web_intel"):
            citations.append("AitherSearch Web Intel")
        if any(vn.get("verified") for vn in (st.get("vision_notes") or [])):
            citations.append("Aither-Vision AI (ESRI / Camera)")

    stops_ctx = _compact_stops_for_llm(raw_stops, max_total_chars=10500)
    rep = doc.get("report") or {}
    bundle = {
        "expedition_id": doc.get("expedition_id"),
        "title": doc.get("title"),
        "status": doc.get("status"),
        "agent_name": doc.get("agent_name"),
        "stop_count": len(stops_ctx),
        "mission_brief": str(doc.get("mission_brief") or "")[:400],
        "report_summary": {
            "headline": rep.get("headline"),
            "field_verdict": rep.get("field_verdict"),
            "scores": rep.get("scores"),
            "executive_dispatch": (rep.get("executive_dispatch") or "")[:700],
            "human_vs_nature": (rep.get("human_vs_nature") or "")[:450],
            "weather_story": (rep.get("weather_story") or "")[:400],
        },
        "steering_directives": [
            {"ts": sd.get("ts"), "instruction": str(sd.get("instruction") or "")[:240]}
            for sd in (doc.get("steering_directives") or [])[-5:]
        ],
        "stops": stops_ctx,
    }
    unique_cites = list(dict.fromkeys(citations)) or ["Expedition Telemetry"]
    return bundle, unique_cites


def ask_expedition(expedition_id: str, question: str) -> dict[str, Any]:
    """Answer a follow-up question strictly grounded in an expedition's collected evidence via local aitherzeal-35b."""
    clean_q = str(question or "").strip()
    if not clean_q:
        raise ValueError("Question must not be empty.")
    doc = get_expedition(expedition_id)
    if not doc:
        return {"ok": False, "error": "not_found"}

    bundle, available_citations = _build_grounded_qa_context(doc)
    micro_url = os.environ.get("AITHER_MICROSCHEDULER_URL", "https://aitheros-microscheduler:8150").strip().rstrip("/")
    model = _pick_local_model(micro_url)
    answer_text = ""
    used_model = model

    bundle_json = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    prompt = (
        "You are the AitherNet World Expedition Field Analyst answering a follow-up question from a user.\n"
        "STRICT GROUNDING RULES:\n"
        "1. Answer ONLY using the verified evidence in the JSON below (covering ALL stops in the stops array).\n"
        "2. Do NOT hallucinate measurements, dates, names, or facts not present in the evidence.\n"
        "3. If the collected evidence does not contain the answer, state plainly what is missing and cite what was collected.\n"
        "4. Be concise (2-6 crisp sentences) and mention the supporting data source(s) (e.g., Open-Meteo, ShadowBroker Sensors, OSM Overpass, Aither-Vision, Wikipedia, AitherSearch).\n\n"
        f"EXPEDITION EVIDENCE:\n{bundle_json}\n\n"
        f"USER QUESTION: {clean_q[:600]}"
    )

    try:
        with httpx.Client(timeout=35.0, verify=False) as client:
            r = client.post(
                f"{micro_url}/v1/chat/completions",
                headers={
                    "X-Priority": "critical",
                    "X-Caller-Priority": "0",
                },
                json={
                    "model": model,
                    "priority": "interactive",
                    "temperature": 0.2,
                    "max_tokens": 420,
                    "chat_template_kwargs": {"enable_thinking": False},
                    "messages": [
                        {
                            "role": "system",
                            "content": "Answer strictly from the provided expedition evidence. Never fabricate facts.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                },
            )
            if r.status_code == 200:
                raw_ans = str(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "")
                answer_text = _strip_think_blocks(raw_ans)[:1600]
    except Exception as exc:
        logger.debug("Grounded Q&A local LLM fallback for %s: %s", expedition_id, exc)

    if not answer_text:
        used_model = "deterministic-grounded-fallback"
        stops = doc.get("stops") or []
        first = stops[0] if stops else {}
        w = first.get("weather") or {}
        c = (first.get("sensors") or {}).get("counts") or {}
        vn = first.get("vision_notes") or []
        lm_names = ", ".join(str(x.get("name")) for x in (first.get("landmarks") or [])[:4] if x.get("name"))
        answer_text = (
            f"Based on collected telemetry for {doc.get('title', expedition_id)} "
            f"({first.get('display_name') or first.get('query') or 'target'}): "
            f"live weather reported {w.get('condition', 'unavailable')} ({w.get('temp_c', '—')}°C, clouds {w.get('cloud_cover_pct', '—')}%), "
            f"ShadowBroker sensors recorded {c.get('commercial_flights', 0)} flights, {c.get('cctv', 0)} CCTV feeds, and {c.get('satellites', 0)} satellites"
            + (f", mapped landmarks include {lm_names}" if lm_names else "")
            + (f", and visual scout noted: {vn[0].get('observation', '')[:160]}" if vn else "")
            + "."
        )

    qa_entry = {
        "id": f"qa-{secrets.token_hex(4)}",
        "ts": _utc_iso(),
        "question": clean_q[:600],
        "answer": answer_text,
        "model": used_model,
        "citations": available_citations,
    }

    with _LOCK:
        latest = get_expedition(expedition_id) or doc
        qa_list = latest.setdefault("qa_history", [])
        qa_list.append(qa_entry)
        if len(qa_list) > 50:
            latest["qa_history"] = qa_list[-50:]
        _emit_step(
            latest,
            event_type="qa_answered",
            phase=str(latest.get("phase") or "delivered"),
            progress_pct=int(latest.get("progress_pct") or 100),
            message=f"Grounded Q&A answered ({used_model}): {clean_q[:90]}",
            detail={"qa": qa_entry},
            persist=True,
        )
        qa_count = len(latest.get("qa_history") or [])

    return {
        "ok": True,
        "expedition_id": expedition_id,
        "qa": qa_entry,
        "qa_count": qa_count,
    }


def _parse_iso_ts(raw: Any) -> float | None:
    txt = str(raw or "").strip()
    if not txt:
        return None
    try:
        if txt.endswith("Z"):
            txt = txt[:-1] + "+00:00"
        return datetime.fromisoformat(txt).timestamp()
    except Exception:
        return None


def recover_orphaned_expeditions(*, max_age_minutes: int = _ORPHAN_MAX_AGE_MIN) -> int:
    """Scan index.json on startup and mark orphaned running/queued expeditions older than max_age_minutes as interrupted."""
    recovered = 0
    cutoff = time.time() - max(1, int(max_age_minutes)) * 60.0
    now_iso = _utc_iso()
    with _LOCK:
        idx = _load_index()
        exps = idx.get("expeditions") or {}
        changed = False
        for exp_id, meta in list(exps.items()):
            if not isinstance(meta, dict):
                continue
            if str(meta.get("status") or "") not in ("running", "queued"):
                continue
            ts = _parse_iso_ts(meta.get("updated_at")) or _parse_iso_ts(meta.get("created_at"))
            if ts is not None and ts >= cutoff:
                continue
            # Mark orphaned expedition as interrupted in both index and full doc
            meta["status"] = "interrupted"
            meta["phase"] = "interrupted"
            meta["updated_at"] = now_iso
            meta["error"] = f"Interrupted after backend restart (orphaned >{max_age_minutes}m)"
            changed = True
            recovered += 1

            doc = get_expedition(exp_id)
            if doc and doc.get("status") in ("running", "queued"):
                doc["status"] = "interrupted"
                doc["phase"] = "interrupted"
                doc["updated_at"] = now_iso
                doc["error"] = meta["error"]
                doc.setdefault("events", []).append({
                    "seq": len(doc.get("events") or []) + 1,
                    "ts": now_iso,
                    "event_type": "interrupted",
                    "phase": "interrupted",
                    "progress_pct": int(doc.get("progress_pct") or 0),
                    "status": "interrupted",
                    "stop_index": None,
                    "message": meta["error"],
                    "detail": {"recovered_on_startup": True},
                    "position": doc.get("current_position"),
                })
                try:
                    _atomic_write_json(_data_root() / exp_id / "expedition.json", doc)
                except Exception as exc:
                    logger.debug("Failed writing recovered expedition %s: %s", exp_id, exc)
        if changed:
            _save_index(idx)
    if recovered:
        logger.info("Recovered %d orphaned expedition(s) on startup -> status=interrupted", recovered)
    return recovered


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


def _build_expedition_openaw_markdown(doc: dict[str, Any]) -> tuple[str, str, str, str]:
    """Build grounded openAW thread title, markdown body, DarkMatter 3D URL, and Tagalong Town URL."""
    exp_id = str(doc.get("expedition_id") or "")
    report = doc.get("report") or {}
    stops = doc.get("stops") or []
    seal = doc.get("awseal") or {}
    scores = report.get("scores") or {}

    first = stops[0] if stops else {}
    pos = doc.get("current_position") or {}
    lat = first.get("lat") if first.get("lat") is not None else pos.get("lat", 40.7580)
    lng = first.get("lng") if first.get("lng") is not None else pos.get("lng", -73.9855)
    lat_f = float(lat if lat is not None else 40.7580)
    lng_f = float(lng if lng is not None else -73.9855)
    label = str(first.get("display_name") or first.get("query") or doc.get("destination_label") or doc.get("title") or exp_id)[:120]
    short_label = label.split(",")[0].strip() or label
    persona = str(doc.get("agent_persona") or "aither").strip().lower()
    if persona == "squad":
        persona = "aither"

    dm_qs = urllib.parse.urlencode({
        "expedition": exp_id,
        "lat": f"{lat_f:.5f}",
        "lng": f"{lng_f:.5f}",
        "twin": persona,
        "embody": "1",
        "explore": "1",
        "label": short_label,
    })
    darkmatter_url = f"https://darkmatter-core.agentvs.ai/?{dm_qs}"

    town_qs = urllib.parse.urlencode({
        "lat": f"{lat_f:.5f}",
        "lng": f"{lng_f:.5f}",
        "city": short_label,
    })
    tagalong_url = f"https://aitherium.com/town?{town_qs}"
    report_url = f"https://aithernet.aitherium.com/expeditions/{exp_id}"

    headline = str(report.get("headline") or doc.get("title") or f"World Expedition: {short_label}").strip()[:180]
    verdict = str(report.get("field_verdict") or str(doc.get("status") or "DELIVERED").upper())

    lines: list[str] = [
        f"# {headline}",
        "",
        f"> **Expedition ID:** `{exp_id}` · **Agent:** `{doc.get('agent_name') or 'Aither'}` · **Verdict:** `{verdict}` · **Wonder Index:** `{scores.get('overall_wonder', '—')}/100`",
        "",
        f"[Explore in DarkMatter 3D]({darkmatter_url}) · [Visit in Tagalong Town]({tagalong_url}) · [Full Sealed Report on AitherNet]({report_url})",
        "",
    ]
    if report.get("executive_dispatch"):
        lines.extend(["## Executive Field Dispatch", "", str(report["executive_dispatch"]).strip(), ""])
    if report.get("human_vs_nature"):
        lines.extend(["## Human Engineering vs. Nature", "", str(report["human_vs_nature"]).strip(), ""])
    if report.get("weather_story"):
        lines.extend(["## Weather & Return-Pass Journal", "", str(report["weather_story"]).strip(), ""])

    if stops:
        lines.extend(["## Stops & Live Telemetry", ""])
        for idx, st in enumerate(stops, start=1):
            w = st.get("weather") or {}
            counts = (st.get("sensors") or {}).get("counts") or {}
            st_name = st.get("display_name") or st.get("query") or f"Stop {idx}"
            st_lat = float(st.get("lat") or 0.0)
            st_lng = float(st.get("lng") or 0.0)
            hold_txt = " · Weather Hold -> Return Pass" if w.get("weather_hold_triggered") else ""
            lines.append(
                f"- **Stop {idx}: {st_name}** (`{st_lat:.4f}, {st_lng:.4f}`) — "
                f"Weather: {w.get('condition') or 'n/a'} ({w.get('temp_c', '—')}°C, clouds {w.get('cloud_cover_pct', '—')}%{hold_txt}) · "
                f"Flights `{counts.get('commercial_flights', 0)}`, CCTV `{counts.get('cctv', 0)}`, "
                f"Landmarks `{len(st.get('landmarks') or [])}`"
            )
            for vn in (st.get("vision_notes") or [])[:2]:
                if vn.get("verified") and vn.get("observation"):
                    lines.append(f"  - *Aither-Vision ({vn.get('source_type', 'visual')}):* {str(vn['observation'])[:220]}")
        lines.append("")

    highlights = report.get("field_highlights") or []
    if highlights:
        lines.extend(["## Key Verified Highlights", ""])
        for h in highlights[:6]:
            lines.append(f"- **[{h.get('category', 'FIELD')}] {h.get('title', '')}** — {h.get('detail', '')}")
        lines.append("")

    merkle = str(seal.get("merkle_root") or "pending")
    key_id = str(seal.get("key_id") or "pending")
    lines.extend([
        "## Cryptographic Custody (`awseal-v1`)",
        "",
        f"- **Manifest Merkle Root:** `{merkle}`",
        f"- **Ed25519 Signer Key ID:** `{key_id}`",
        f"- **Synthesis Model:** `{report.get('synthesis_model', 'aitherzeal-35b')}`",
        "",
    ])
    return headline, "\n".join(lines), darkmatter_url, tagalong_url


def publish_expedition_to_openaw(
    expedition_id: str,
    *,
    project_slug: str = "world-expeditions",
    channel: str = "expeditions",
    openaw_token: str = "",
) -> dict[str, Any]:
    """Publish a verified expedition report to openaw.org (live if oaw_pat_ token supplied, else staged markdown)."""
    doc = get_expedition(expedition_id)
    if not doc:
        return {"ok": False, "error": "not_found"}

    clean_slug = _SAFE_SLUG_RE.sub("-", str(project_slug or "world-expeditions").strip().lower()).strip("-")[:64] or "world-expeditions"
    clean_channel = _SAFE_SLUG_RE.sub("-", str(channel or "expeditions").strip().lower()).strip("-")[:48] or "expeditions"
    title, body_markdown, darkmatter_url, tagalong_url = _build_expedition_openaw_markdown(doc)
    openaw_base = os.environ.get("OPENAW_API_BASE", "https://www.openaw.org").strip().rstrip("/")
    project_url = f"{openaw_base}/p/{clean_slug}"

    token = str(openaw_token or os.environ.get("OPENAW_PAT", "") or "").strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    if token.startswith("oaw_pat_"):
        api_url = f"{openaw_base}/api/projects/{clean_slug}/threads"
        try:
            with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                r = client.post(
                    api_url,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "User-Agent": "AitherNet-ShadowBroker-Expeditions/1.0",
                    },
                    json={
                        "title": title,
                        "body": body_markdown,
                        "channel": clean_channel,
                        "tags": ["expedition", "aithernet", "darkmatter"],
                    },
                )
                if r.status_code in (200, 201):
                    data = r.json() if r.content else {}
                    thread_obj = data.get("thread") if isinstance(data.get("thread"), dict) else data
                    tid = str((thread_obj or {}).get("id") or (thread_obj or {}).get("slug") or "")
                    thread_url = str(
                        (thread_obj or {}).get("url")
                        or (thread_obj or {}).get("thread_url")
                        or (f"{project_url}/t/{tid}" if tid else project_url)
                    )
                    return {
                        "ok": True,
                        "mode": "published",
                        "expedition_id": expedition_id,
                        "project_slug": clean_slug,
                        "channel": clean_channel,
                        "project_url": project_url,
                        "thread_url": thread_url,
                        "title": title,
                        "body_markdown": body_markdown,
                        "darkmatter_url": darkmatter_url,
                        "tagalong_url": tagalong_url,
                    }
                publish_err = f"openAW API returned HTTP {r.status_code}: {r.text[:160]}"
        except Exception as exc:
            publish_err = f"openAW publish request failed: {type(exc).__name__}: {str(exc)[:140]}"

        return {
            "ok": True,
            "mode": "staged",
            "expedition_id": expedition_id,
            "project_slug": clean_slug,
            "channel": clean_channel,
            "project_url": project_url,
            "title": title,
            "body_markdown": body_markdown,
            "darkmatter_url": darkmatter_url,
            "tagalong_url": tagalong_url,
            "publish_error": publish_err,
            "note": "Remote openAW publish did not complete; verified markdown is staged below to copy directly to openaw.org.",
        }

    return {
        "ok": True,
        "mode": "staged",
        "expedition_id": expedition_id,
        "project_slug": clean_slug,
        "channel": clean_channel,
        "project_url": project_url,
        "title": title,
        "body_markdown": body_markdown,
        "darkmatter_url": darkmatter_url,
        "tagalong_url": tagalong_url,
        "note": "Pass an openAW PAT (oaw_pat_...) to publish directly, or copy this verified report to openaw.org.",
    }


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


# Automatic crash recovery on module load/startup (marks orphaned >10m running/queued missions as interrupted)
try:
    recover_orphaned_expeditions(max_age_minutes=_ORPHAN_MAX_AGE_MIN)
except Exception as _rec_exc:
    logger.debug("Startup expedition crash-recovery check skipped: %s", _rec_exc)
