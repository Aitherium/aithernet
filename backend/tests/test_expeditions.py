"""Tests for the AitherNet / ShadowBroker World Agent Expedition Engine."""

from __future__ import annotations

import json
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest

from services import expedition_service as svc
from services.expedition_renderer import render_expedition_html, render_expedition_markdown


def test_expedition_presets_and_personas_nonempty() -> None:
    assert len(svc.EXPEDITION_PRESETS) >= 6
    assert any(p["id"] == "bailong-elevator" for p in svc.EXPEDITION_PRESETS)
    assert any(len(p["stops"]) >= 3 for p in svc.EXPEDITION_PRESETS)
    assert "aither" in svc.AGENT_PERSONAS
    assert "squad" in svc.AGENT_PERSONAS


def test_great_circle_and_haversine() -> None:
    dist = svc._haversine_km(41.7637, -72.6851, 29.3547, 110.4337)
    assert 11_000 < dist < 13_000
    pts = svc._great_circle_points(41.7637, -72.6851, 29.3547, 110.4337, steps=10)
    assert len(pts) == 11
    assert abs(pts[0][1] - 41.7637) < 0.01
    assert abs(pts[-1][1] - 29.3547) < 0.01


def test_full_expedition_pipeline_weather_hold_and_seal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOWBROKER_EXPEDITIONS_DIR", str(tmp_path / "exp"))

    monkeypatch.setattr(
        svc,
        "_geocode_place",
        lambda q, lat=None, lng=None: {
            "query": q,
            "display_name": "Bailong Elevator, Wulingyuan, Zhangjiajie, Hunan, China",
            "lat": 29.3547,
            "lng": 110.4337,
            "country": "China",
            "region": "Hunan",
            "place_type": "attraction",
            "osm_id": 12345,
            "source": "mock",
        },
    )
    monkeypatch.setattr(
        svc,
        "_collect_live_weather",
        lambda lat, lng, force_weather_retry=False: {
            "source": "open-meteo",
            "available": True,
            "temp_c": 14.2,
            "wind_kmh": 18.0,
            "cloud_cover_pct": 94,
            "precipitation_mm": 1.2,
            "visibility_km": 2.4,
            "weather_code": 61,
            "condition": "Slight rain",
            "is_day": True,
            "elevation_m": 1080.0,
            "timezone": "Asia/Shanghai",
            "weather_hold_triggered": True,
            "weather_hold_reason": "heavy cloud deck (94%), active precipitation (1.2 mm)",
            "next_clear_window": "2026-12-25T09:00",
        },
    )
    monkeypatch.setattr(
        svc,
        "_collect_shadowbroker_sensors",
        lambda lat, lng, radius_km=120.0: {
            "radius_km": radius_km,
            "counts": {"commercial_flights": 4, "military_flights": 0, "cctv": 2, "satellites": 5, "power_plants": 1, "datacenters": 0, "news": 1, "gdelt": 2},
            "total_capacity_mw": 450.0,
            "nearest_cctv": [{"name": "Wulingyuan Gate Cam", "dist_km": 3.2, "source": "cctv", "url": "https://example.test/cam"}],
            "nearest_flights": [{"callsign": "CSN321", "model": "A320", "alt_ft": 34000, "dist_km": 22.0, "military": False}],
            "nearest_power": [{"name": "Hunan Hydro", "fuel_type": "Hydro", "capacity_mw": 450.0, "dist_km": 38.0}],
            "nearest_events": [],
        },
    )
    monkeypatch.setattr(
        svc,
        "_collect_wikipedia_and_photos",
        lambda q, lat, lng: (
            [{"title": "Bailong Elevator", "description": "Glass elevator in China", "extract": "326m tall outdoor glass elevator.", "url": "https://en.wikipedia.org/wiki/Bailong_Elevator", "dist_km": 0.1}],
            [{"title": "Bailong Cliff", "url": "https://upload.wikimedia.org/bailong.jpg", "thumb_url": "https://upload.wikimedia.org/bailong.jpg", "source": "Wikimedia Commons"}],
        ),
    )
    monkeypatch.setattr(
        svc,
        "_collect_osm_landmarks",
        lambda lat, lng, radius_m=8000: [
            {"name": "Bailong Elevator", "category": "tower", "lat": 29.3547, "lng": 110.4337, "dist_km": 0.05},
            {"name": "Yuanjiajie Cliff Platform", "category": "viewpoint", "lat": 29.358, "lng": 110.431, "dist_km": 0.45},
        ],
    )
    monkeypatch.setattr(
        svc,
        "_collect_aither_search",
        lambda q, focus: (
            [{"title": "Guinness World Records", "url": "https://guinnessworldrecords.com/bailong", "snippet": "326m outdoor glass elevator.", "source": "AitherSearch"}],
            [],
        ),
    )
    monkeypatch.setattr(
        svc,
        "_run_microsec_field_check",
        lambda stop, exp_id: {"available": True, "risk_score": 12, "severity": "low", "exec_us": 420, "proof_sha256": "abc123"},
    )
    monkeypatch.setattr(svc, "_synthesize_expedition_report", lambda doc: svc._deterministic_report_fallback(doc, engine_label="mock-aitherzeal"))
    monkeypatch.setattr(svc, "_sync_expedition_globe_pins", lambda: {"synced": True, "pin_count": 1})
    monkeypatch.setattr(svc, "_emit_flux_sync", lambda *a, **k: None)

    res = svc.dispatch_expedition(
        destination="Bailong Elevator, Zhangjiajie, China",
        agent_persona="aither",
        focus="human_vs_nature",
        synthesize_voice=False,
        public_base_url="https://aithernet.aitherium.com",
    )
    assert res["ok"] is True
    exp_id = res["expedition_id"]

    # Wait for background worker to finish
    deadline = time.time() + 15.0
    doc: dict[str, Any] | None = None
    while time.time() < deadline:
        doc = svc.get_expedition(exp_id)
        if doc and doc.get("status") in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert doc is not None
    assert doc["status"] == "completed", doc.get("error")
    assert doc["progress_pct"] == 100
    assert doc["stops"][0]["pass_count"] >= 2
    assert any(ev["event_type"] == "weather_hold" for ev in doc["events"])
    assert any(ev["event_type"] == "return_pass" for ev in doc["events"])

    # Verify Markdown, HTML, GeoJSON, and ZIP artifacts
    md = render_expedition_markdown(doc)
    assert "Bailong Elevator" in md
    assert "WEATHER HOLD" in md
    html_out = render_expedition_html(doc)
    assert "WEATHER HOLD" in html_out
    assert "Bailong Elevator" in html_out

    gj = svc.build_expeditions_geojson()
    kinds = {f["properties"]["kind"] for f in gj["features"]}
    assert {"expedition_route", "expedition_stop", "expedition_agent"} <= kinds

    zip_bytes = svc.get_expedition_file(exp_id, "package.zip")
    assert zip_bytes is not None
    with zipfile.ZipFile(Path(tmp_path / "exp" / exp_id / "package.zip"), "r") as zf:
        names = set(zf.namelist())
        assert {"REPORT.md", "report.html", "telemetry.geojson", "expedition.json", "MANIFEST.sha256", "awseal.json"} <= names
        awseal = json.loads(zf.read("awseal.json"))
        assert awseal["payload"]["expedition_id"] == exp_id
        assert awseal["payload"]["merkle_root"] == doc["awseal"]["merkle_root"]
