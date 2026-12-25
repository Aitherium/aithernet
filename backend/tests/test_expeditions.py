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
    assert len(svc.EXPEDITION_PRESETS) >= 7
    assert svc.EXPEDITION_PRESETS[0]["id"] == "times-square-holiday"
    assert svc.EXPEDITION_PRESETS[0]["agent_persona"] == "aither"
    assert svc.EXPEDITION_PRESETS[0]["focus"] == "urban_marvel"
    assert abs(svc.EXPEDITION_PRESETS[0]["stops"][0]["lat"] - 40.7580) < 1e-4
    assert abs(svc.EXPEDITION_PRESETS[0]["stops"][0]["lng"] - (-73.9855)) < 1e-4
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
    monkeypatch.setattr(
        svc,
        "_collect_visual_eyes",
        lambda stop: (
            svc._esri_satellite_urls(float(stop["lat"]), float(stop["lng"])),
            [
                {
                    "source_type": "satellite",
                    "title": "ESRI World Imagery Satellite Tile (z16)",
                    "image_url": svc._esri_satellite_urls(float(stop["lat"]), float(stop["lng"]))["tile_url"],
                    "observation": "Vertical quartz-sandstone cliffs rising steeply above dense forest canopy with linear structural lift shaft.",
                    "model": "aither-vision",
                    "verified": True,
                }
            ],
        ),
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
    assert any(ev["event_type"] == "sub_agent_status" for ev in doc["events"])
    transit_evs = [ev for ev in doc["events"] if ev["event_type"] == "agent_position"]
    assert len(transit_evs) == 12
    assert doc["stops"][0]["satellite"]["provider"] == "ESRI World Imagery"
    assert len(doc["stops"][0]["vision_notes"]) == 1
    assert doc["stops"][0]["vision_notes"][0]["verified"] is True

    # Verify Markdown, HTML, GeoJSON, and ZIP artifacts include Vision Notes
    md = render_expedition_markdown(doc)
    assert "Bailong Elevator" in md
    assert "WEATHER HOLD" in md
    assert "Visual Eyes & Aither-Vision AI" in md
    assert "quartz-sandstone cliffs" in md
    html_out = render_expedition_html(doc)
    assert "WEATHER HOLD" in html_out
    assert "Bailong Elevator" in html_out
    assert "AITHER-VISION AI" in html_out
    assert "quartz-sandstone cliffs" in html_out

    gj = svc.build_expeditions_geojson()
    kinds = {f["properties"]["kind"] for f in gj["features"]}
    assert {"expedition_route", "expedition_stop", "expedition_agent"} <= kinds

    zip_bytes = svc.get_expedition_file(exp_id, "package.zip")
    assert zip_bytes is not None
    with zipfile.ZipFile(Path(tmp_path / "exp" / exp_id / "package.zip"), "r") as zf:
        names = set(zf.namelist())
        assert {"REPORT.md", "report.html", "telemetry.geojson", "expedition.json", "MANIFEST.sha256", "awseal.json"} <= names
        assert "quartz-sandstone cliffs" in zf.read("REPORT.md").decode("utf-8")
        awseal = json.loads(zf.read("awseal.json"))
        assert awseal["payload"]["expedition_id"] == exp_id
        assert awseal["payload"]["merkle_root"] == doc["awseal"]["merkle_root"]


def test_world_chunk_overpass_parsing_elevation_and_disk_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOWBROKER_EXPEDITIONS_DIR", str(tmp_path / "exp"))
    svc._WEATHER_CACHE.clear()
    svc._ANCHOR_ELEV_CACHE.clear()

    overpass_calls = {"n": 0}
    sample_elements = [
        {
            "type": "way",
            "id": 1001,
            "tags": {"building": "commercial", "name": "One Times Square", "height": "111 m", "roof:shape": "flat", "building:material": "glass"},
            "geometry": [
                {"lat": 40.7564, "lon": -73.9866},
                {"lat": 40.7564, "lon": -73.9862},
                {"lat": 40.7567, "lon": -73.9862},
                {"lat": 40.7567, "lon": -73.9866},
                {"lat": 40.7564, "lon": -73.9866},
            ],
        },
        {
            "type": "way",
            "id": 1002,
            "tags": {"building": "apartments", "building:levels": "10"},
            "geometry": [
                {"lat": 40.7580, "lon": -73.9855},
                {"lat": 40.7580, "lon": -73.9852},
                {"lat": 40.7582, "lon": -73.9852},
                {"lat": 40.7580, "lon": -73.9855},
            ],
        },
        {
            "type": "way",
            "id": 2001,
            "tags": {"highway": "primary", "name": "Broadway", "lanes": "3", "bridge": "yes"},
            "geometry": [
                {"lat": 40.7575, "lon": -73.9860},
                {"lat": 40.7585, "lon": -73.9850},
            ],
        },
        {
            "type": "way",
            "id": 3001,
            "tags": {"waterway": "river", "name": "Canyon Creek", "width": "14"},
            "geometry": [
                {"lat": 40.7578, "lon": -73.9858},
                {"lat": 40.7582, "lon": -73.9854},
            ],
        },
        {
            "type": "way",
            "id": 4001,
            "tags": {"leisure": "park", "name": "Duffy Square"},
            "geometry": [
                {"lat": 40.7588, "lon": -73.9852},
                {"lat": 40.7588, "lon": -73.9850},
                {"lat": 40.7590, "lon": -73.9850},
                {"lat": 40.7588, "lon": -73.9852},
            ],
        },
        {
            "type": "node",
            "id": 5001,
            "lat": 40.7580,
            "lon": -73.9855,
            "tags": {"name": "Times Square Plaza", "tourism": "attraction"},
        },
    ]

    def _mock_overpass(s: float, w: float, n: float, e: float) -> tuple[list[dict[str, Any]], str]:
        overpass_calls["n"] += 1
        return sample_elements, "overpass.kumi.systems"

    monkeypatch.setattr(svc, "_fetch_overpass_chunk", _mock_overpass)
    monkeypatch.setattr(
        svc,
        "_fetch_terrain_grid",
        lambda *a, **k: {
            "grid_size": 9,
            "anchor_elevation_m": 16.0,
            "min_rel_m": -1.0,
            "max_rel_m": 3.5,
            "heights_m": [[float(ix - 4) * 0.25 for ix in range(9)] for _ in range(9)],
        },
    )
    monkeypatch.setattr(
        svc,
        "_collect_live_weather",
        lambda lat, lng, force_weather_retry=False: {
            "available": True,
            "temp_c": 12.5,
            "wind_kmh": 9.0,
            "cloud_cover_pct": 25,
            "precipitation_mm": 0.0,
            "weather_code": 1,
            "condition": "Mainly clear",
            "is_day": True,
        },
    )

    chunk = svc.get_world_chunk(lat=40.7580, lng=-73.9855, cx=0, cz=0, chunk_m=240)
    assert chunk["ok"] is True
    assert chunk["cached"] is False
    assert chunk["source"] == "overpass.kumi.systems"
    assert chunk["chunk"] == {"cx": 0, "cz": 0, "chunk_m": 240, "x_min": -120.0, "x_max": 120.0, "z_min": -120.0, "z_max": 120.0}
    assert chunk["counts"] == {"buildings": 2, "roads": 1, "water": 1, "parks": 1, "pois": 1}
    assert chunk["buildings"][0]["height_m"] == 111.0
    assert chunk["buildings"][1]["height_m"] == 32.0  # 10 levels * 3.2m
    assert chunk["roads"][0]["bridge"] is True
    assert chunk["roads"][0]["width_m"] == 10.2  # 3 lanes * 3.4m
    assert chunk["terrain"]["grid_size"] == 9
    assert len(chunk["terrain"]["heights_m"]) == 9
    assert chunk["weather"]["condition"] == "Mainly clear"

    # Second call hits disk cache without calling Overpass again
    chunk2 = svc.get_world_chunk(lat=40.7580, lng=-73.9855, cx=0, cz=0, chunk_m=240)
    assert chunk2["cached"] is True
    assert overpass_calls["n"] == 1


def test_steer_ask_cancel_and_crash_recovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOWBROKER_EXPEDITIONS_DIR", str(tmp_path / "exp"))

    # Create a realistic completed expedition document directly on disk
    exp_id = "exp-test-steer-qa"
    doc: dict[str, Any] = {
        "expedition_id": exp_id,
        "title": "Expedition: Setenil de las Bodegas",
        "destination_label": "Setenil de las Bodegas, Spain",
        "mission_brief": "Inspect cliff-roofed streets.",
        "agent_persona": "iris",
        "agent_name": "Iris",
        "agent_color": "#10b981",
        "focus": "impossible_places",
        "status": "completed",
        "phase": "delivered",
        "progress_pct": 100,
        "created_at": "2026-12-24T09:00:00Z",
        "updated_at": "2026-12-24T09:05:00Z",
        "completed_at": "2026-12-24T09:05:00Z",
        "origin": dict(svc._ORIGIN_HQ),
        "current_position": {"lat": 36.8639, "lng": -5.1783, "mode": "delivered"},
        "stops": [
            {
                "query": "Setenil de las Bodegas, Spain",
                "display_name": "Setenil de las Bodegas, Cadiz, Spain",
                "lat": 36.8639,
                "lng": -5.1783,
                "country": "Spain",
                "status": "completed",
                "weather": {"available": True, "condition": "Clear sky", "temp_c": 19.0, "cloud_cover_pct": 5},
                "sensors": {"counts": {"commercial_flights": 2, "cctv": 1, "satellites": 4}, "total_capacity_mw": 0.0},
                "landmarks": [{"name": "Calle Cuevas del Sol", "category": "cliff", "dist_km": 0.1}],
                "wikipedia": [],
                "web_intel": [],
                "photos": [],
                "vision_notes": [{"source_type": "satellite", "title": "ESRI z16", "observation": "Whitewashed village tucked into a deep river gorge.", "model": "aither-vision", "verified": True}],
            }
        ],
        "events": [],
        "report": {"headline": "Field Report: Setenil", "field_verdict": "IMPOSSIBLE PLACE VERIFIED"},
        "steering_directives": [],
        "qa_history": [],
    }
    svc._save_expedition_doc(doc)

    # 1) Test steering + targeted AitherSearch probe
    monkeypatch.setattr(
        svc,
        "_collect_aither_search",
        lambda q, focus: (
            [{"title": "Basalt Gorge Geology", "url": "https://example.test/setenil-rock", "snippet": "Trejo River eroded overhanging conglomerate rock.", "source": "AitherSearch"}],
            [],
        ),
    )
    steer_res = svc.steer_expedition(exp_id, "Check rock overhang stability and Trejo river flood risk")
    assert steer_res["ok"] is True
    assert len(steer_res["directive"]["probe_results"]) == 1
    reloaded = svc.get_expedition(exp_id)
    assert reloaded is not None
    assert len(reloaded["steering_directives"]) == 1
    assert any(ev["event_type"] == "steered" for ev in reloaded["events"])
    assert any(w["url"] == "https://example.test/setenil-rock" for w in reloaded["stops"][0]["web_intel"])

    # 2) Test grounded follow-up Q&A (fallback deterministic path when microscheduler unreachable)
    monkeypatch.setenv("AITHER_MICROSCHEDULER_URL", "http://127.0.0.1:1")
    ask_res = svc.ask_expedition(exp_id, "What landmarks and weather were observed?")
    assert ask_res["ok"] is True
    assert "Calle Cuevas del Sol" in ask_res["qa"]["answer"]
    assert "Clear sky" in ask_res["qa"]["answer"]
    assert ask_res["qa_count"] == 1
    reloaded2 = svc.get_expedition(exp_id)
    assert reloaded2 is not None
    assert len(reloaded2["qa_history"]) == 1
    assert "Calle Cuevas del Sol" in render_expedition_markdown(reloaded2)
    assert "GROUNDED FIELD Q&amp;A" in render_expedition_html(reloaded2)

    # 3) Test crash recovery: orphaned (>10m) running expedition -> interrupted; fresh running stays running
    old_doc = dict(doc)
    old_doc["expedition_id"] = "exp-orphan-old"
    old_doc["status"] = "running"
    old_doc["phase"] = "ground_recon"
    old_doc["created_at"] = "2020-01-01T00:00:00Z"
    old_doc["updated_at"] = "2020-01-01T00:00:00Z"
    svc._save_expedition_doc(old_doc)

    fresh_doc = dict(doc)
    fresh_doc["expedition_id"] = "exp-active-fresh"
    fresh_doc["status"] = "running"
    fresh_doc["phase"] = "transit"
    fresh_doc["created_at"] = svc._utc_iso()
    fresh_doc["updated_at"] = svc._utc_iso()
    svc._save_expedition_doc(fresh_doc)

    recovered = svc.recover_orphaned_expeditions(max_age_minutes=10)
    assert recovered == 1
    assert svc.get_expedition("exp-orphan-old")["status"] == "interrupted"
    assert svc.get_expedition("exp-active-fresh")["status"] == "running"

    # 4) Test clean cancellation of active expedition
    cancel_res = svc.cancel_expedition("exp-active-fresh")
    assert cancel_res["ok"] is True
    assert cancel_res["status"] == "cancelled"
    assert svc.get_expedition("exp-active-fresh")["status"] == "cancelled"

    # 5) Test expedition-anchored world-chunk resolution
    monkeypatch.setattr(svc, "get_world_chunk", lambda **kw: {"ok": True, "anchor": {"lat": kw["lat"], "lng": kw["lng"]}, "counts": {"buildings": 3}})
    exp_chunk = svc.get_expedition_world_chunk(exp_id, cx=1, cz=-1, chunk_m=240)
    assert exp_chunk is not None
    assert exp_chunk["expedition_id"] == exp_id
    assert exp_chunk["anchor"]["lat"] == 36.8639
    assert exp_chunk["agent_persona"] == "iris"


def test_visual_eyes_and_graceful_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    stop = {
        "query": "Times Square, New York",
        "display_name": "Times Square, Manhattan, New York",
        "lat": 40.7580,
        "lng": -73.9855,
        "sensors": {"nearest_cctv": [{"name": "Broadway Cam", "url": "https://example.test/cam.jpg"}]},
        "photos": [{"title": "Times Square Neon", "thumb_url": "https://example.test/ts.jpg"}],
    }
    monkeypatch.setattr(svc, "_fetch_image_as_data_url", lambda url, **kw: "data:image/jpeg;base64,/9j/4AAQ")
    monkeypatch.setattr(
        svc,
        "_analyze_image_with_aither_vision",
        lambda data_url, prompt: ("Dense midtown Manhattan street grid with high-rise towers.", "aither-vision"),
    )
    sat, notes = svc._collect_visual_eyes(stop)
    assert "server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/16/" in sat["tile_url"]
    assert len(notes) == 3
    assert all(n["verified"] is True for n in notes)
    assert {n["source_type"] for n in notes} == {"satellite", "cctv", "photo"}

    # Fallback when vision model fails
    monkeypatch.setattr(svc, "_analyze_image_with_aither_vision", lambda data_url, prompt: (None, "aither-vision"))
    sat2, notes2 = svc._collect_visual_eyes(stop)
    assert sat2["tile_url"] == sat["tile_url"]
    assert len(notes2) == 1
    assert notes2[0]["verified"] is False
    assert notes2[0]["model"] == "fallback"


def test_multistop_llm_budget_preserves_all_stops() -> None:
    def _heavy_stop(name: str, lat: float, lng: float, flights: int) -> dict[str, Any]:
        return {
            "query": name,
            "display_name": name,
            "lat": lat,
            "lng": lng,
            "country": "Test",
            "elevation_m": 25.0,
            "weather": {"available": True, "condition": "Clear", "temp_c": 15.0, "wind_kmh": 10.0},
            "sensors": {
                "counts": {"commercial_flights": flights, "cctv": 20, "satellites": 8},
                "total_capacity_mw": 500.0,
                "nearest_cctv": [{"name": f"{name} Cam {i}", "dist_km": float(i), "url": "https://example.test/" + "x" * 220} for i in range(6)],
                "nearest_flights": [{"callsign": f"FL{i}", "alt_ft": 30000, "dist_km": float(i)} for i in range(6)],
            },
            "landmarks": [{"name": f"{name} Tower {i}", "category": "tower", "dist_km": 0.2 * i} for i in range(12)],
            "wikipedia": [{"title": f"{name} Wiki {i}", "extract": "W" * 500} for i in range(4)],
            "web_intel": [{"title": f"{name} Intel {i}", "snippet": "S" * 350, "url": "https://example.test/i"} for i in range(6)],
            "vision_notes": [{"source_type": "satellite", "title": f"{name} Sat {i}", "observation": "V" * 400, "verified": True} for i in range(3)],
            "photos": [{"url": "https://example.test/p.jpg"}],
        }

    doc = {
        "expedition_id": "exp-3stop-budget",
        "title": "Metro Pulse: NYC -> London -> Tokyo",
        "status": "completed",
        "agent_name": "Full Recon Squad",
        "mission_brief": "Compare all 3 global hubs.",
        "stops": [
            _heavy_stop("Times Square, New York", 40.758, -73.9855, 140),
            _heavy_stop("Tower Bridge, London", 51.5055, -0.0754, 195),
            _heavy_stop("Shibuya Crossing, Tokyo", 35.6595, 139.7004, 110),
        ],
        "report": {"headline": "3-Stop Metro Pulse", "field_verdict": "VERIFIED"},
        "steering_directives": [],
    }
    compact = svc._compact_stops_for_llm(doc["stops"], max_total_chars=6000)
    raw = json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
    assert len(raw) <= 6000
    assert len(compact) == 3
    places = [s["place"] for s in compact]
    assert "Times Square, New York" in places
    assert "Tower Bridge, London" in places
    assert "Shibuya Crossing, Tokyo" in places

    bundle, cites = svc._build_grounded_qa_context(doc)
    bundle_raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    parsed_bundle = json.loads(bundle_raw)
    assert len(parsed_bundle["stops"]) == 3
    assert [s["place"] for s in parsed_bundle["stops"]] == places
    assert "Aither-Vision AI (ESRI / Camera)" in cites


def test_publish_expedition_to_openaw_staged_and_published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOWBROKER_EXPEDITIONS_DIR", str(tmp_path / "exp"))
    monkeypatch.delenv("OPENAW_PAT", raising=False)

    exp_id = "exp-times-square-openaw"
    doc: dict[str, Any] = {
        "expedition_id": exp_id,
        "title": "Times Square NYC — Holiday Field Report",
        "destination_label": "Times Square, New York",
        "agent_persona": "aither",
        "agent_name": "Aither",
        "status": "completed",
        "stops": [
            {
                "query": "Times Square, New York",
                "display_name": "Times Square, Manhattan, New York",
                "lat": 40.7580,
                "lng": -73.9855,
                "weather": {"condition": "Light snow", "temp_c": -1.2, "cloud_cover_pct": 85},
                "sensors": {"counts": {"commercial_flights": 42, "cctv": 19}},
                "landmarks": [{"name": "One Times Square"}],
                "vision_notes": [{"source_type": "satellite", "observation": "Bright neon intersection.", "verified": True}],
            }
        ],
        "report": {
            "headline": "Times Square Holiday Recon",
            "field_verdict": "URBAN MARVEL",
            "executive_dispatch": "Aither explored Times Square in live snowfall.",
            "scores": {"overall_wonder": 95},
            "field_highlights": [{"category": "URBAN", "title": "One Times Square", "detail": "Crystal ball mast illuminated."}],
            "synthesis_model": "aitherzeal-35b",
        },
        "awseal": {"merkle_root": "deadbeef12345678", "key_id": "sb-testkey"},
    }
    svc._save_expedition_doc(doc)

    # 1. Staged mode when no PAT is supplied
    staged = svc.publish_expedition_to_openaw(exp_id, project_slug="world-expeditions", channel="expeditions")
    assert staged["ok"] is True
    assert staged["mode"] == "staged"
    assert staged["project_url"] == "https://www.openaw.org/p/world-expeditions"
    assert "darkmatter-core.agentvs.ai" in staged["body_markdown"]
    assert "https://aitherium.com/town?lat=40.75800&lng=-73.98550" in staged["body_markdown"]
    assert "deadbeef12345678" in staged["body_markdown"]

    # 2. Published mode when oaw_pat_ token is supplied (mocked httpx.Client.post)
    class _FakeResp:
        status_code = 201
        content = b'{"thread":{"id":"thr_999","url":"https://www.openaw.org/p/world-expeditions/t/thr_999"}}'
        text = content.decode("utf-8")

        def json(self) -> dict[str, Any]:
            return {"thread": {"id": "thr_999", "url": "https://www.openaw.org/p/world-expeditions/t/thr_999"}}

    class _FakeClient:
        def __init__(self, *a: Any, **k: Any) -> None:
            pass

        def __enter__(self) -> "_FakeClient":
            return self

        def __exit__(self, *a: Any) -> None:
            return None

        def post(self, url: str, headers: dict[str, str], json: dict[str, Any]) -> _FakeResp:
            assert url == "https://www.openaw.org/api/projects/world-expeditions/threads"
            assert headers["Authorization"] == "Bearer oaw_pat_test123456"
            assert json["channel"] == "expeditions"
            return _FakeResp()

    monkeypatch.setattr(svc.httpx, "Client", _FakeClient)
    published = svc.publish_expedition_to_openaw(
        exp_id,
        project_slug="world-expeditions",
        channel="expeditions",
        openaw_token="oaw_pat_test123456",
    )
    assert published["ok"] is True
    assert published["mode"] == "published"
    assert published["thread_url"] == "https://www.openaw.org/p/world-expeditions/t/thr_999"
