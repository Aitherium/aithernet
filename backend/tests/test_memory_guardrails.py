"""Regression tests for ShadowBroker backend memory-cap & arena-hygiene fixes."""
from __future__ import annotations

from pathlib import Path
from cachetools import TTLCache


def test_live_data_bytes_cache_evicts_stale_versions_for_same_prefix():
    from routers import data as data_router

    with data_router._LIVE_DATA_BYTES_CACHE_LOCK:
        data_router._LIVE_DATA_BYTES_CACHE.clear()

    data_router._cached_live_data_bytes("fast|full|v1-l1", lambda: {"v": 1})
    data_router._cached_live_data_bytes("slow|full|v1-l1", lambda: {"s": 1})
    data_router._cached_live_data_bytes("fast|full|v2-l1", lambda: {"v": 2})
    data_router._cached_live_data_bytes("fast|full|v3-l1", lambda: {"v": 3})

    with data_router._LIVE_DATA_BYTES_CACHE_LOCK:
        keys = set(data_router._LIVE_DATA_BYTES_CACHE.keys())

    assert "fast|full|v3-l1" in keys
    assert "slow|full|v1-l1" in keys
    assert "fast|full|v1-l1" not in keys
    assert "fast|full|v2-l1" not in keys
    assert data_router._LIVE_DATA_BYTES_CACHE_MAX <= 8


def test_static_infrastructure_loaders_skip_unchanged_reparse(tmp_path, monkeypatch):
    import json
    from services.fetchers import _store, infrastructure

    sample = [{"name": "Plant A", "country": "US", "fuel_type": "Solar", "capacity_mw": 50, "owner": "Test", "lat": 35.0, "lng": -100.0}]
    p = tmp_path / "power_plants.json"
    p.write_text(json.dumps(sample), encoding="utf-8")

    monkeypatch.setattr(infrastructure, "_POWER_PLANTS_PATH", p)
    infrastructure._STATIC_FILE_SIGS.pop("power_plants", None)
    _store.latest_data["power_plants"] = []

    reads = {"n": 0}
    orig_loads = infrastructure.json.loads

    def _counting_loads(text):
        reads["n"] += 1
        return orig_loads(text)

    monkeypatch.setattr(infrastructure.json, "loads", _counting_loads)

    infrastructure.fetch_power_plants()
    assert reads["n"] == 1
    assert len(_store.latest_data["power_plants"]) == 1

    # Second call with unchanged file and populated store skips re-parsing
    infrastructure.fetch_power_plants()
    assert reads["n"] == 1

    # Emptying the store forces reload
    _store.latest_data["power_plants"] = []
    infrastructure.fetch_power_plants()
    assert reads["n"] == 2
    assert len(_store.latest_data["power_plants"]) == 1


def test_timemachine_enforces_per_profile_and_global_caps(monkeypatch):
    from routers import ai_intel

    monkeypatch.setattr(ai_intel, "_snapshot_max", 10)
    monkeypatch.setitem(ai_intel._timemachine_config["profiles"]["high_freq"], "max_snapshots", 4)
    monkeypatch.setitem(ai_intel._timemachine_config["profiles"]["standard"], "max_snapshots", 2)

    with ai_intel._snapshots_lock:
        ai_intel._snapshots.clear()
        for i in range(7):
            ai_intel._snapshots.append({"id": f"hf-{i}", "profile": "auto_high_freq", "unix_ts": i})
        for i in range(5):
            ai_intel._snapshots.append({"id": f"std-{i}", "profile": "auto_standard", "unix_ts": 100 + i})
        ai_intel._prune_snapshots_locked()
        hf = [s["id"] for s in ai_intel._snapshots if s["profile"] == "auto_high_freq"]
        std = [s["id"] for s in ai_intel._snapshots if s["profile"] == "auto_standard"]
        total = len(ai_intel._snapshots)

    assert hf == ["hf-3", "hf-4", "hf-5", "hf-6"]
    assert std == ["std-3", "std-4"]
    assert total <= 10


def test_geopolitics_snippet_cache_is_bounded_ttl_cache():
    from services import geopolitics

    assert isinstance(geopolitics._article_snippet_cache, TTLCache)
    assert geopolitics._article_snippet_cache.maxsize <= 5000


def test_reclaim_process_memory_runs_cleanly():
    from services.data_fetcher import reclaim_process_memory

    res = reclaim_process_memory()
    assert isinstance(res, bool)


def test_allocator_env_guards_present_in_dockerfile_and_entrypoint():
    backend_dir = Path(__file__).resolve().parents[1]
    dockerfile = (backend_dir / "Dockerfile").read_text(encoding="utf-8")
    entrypoint = (backend_dir / "docker-entrypoint.sh").read_text(encoding="utf-8")
    for var in ("MALLOC_ARENA_MAX", "MALLOC_MMAP_THRESHOLD_", "MALLOC_TRIM_THRESHOLD_"):
        assert var in dockerfile, f"{var} missing from backend/Dockerfile"
        assert var in entrypoint, f"{var} missing from backend/docker-entrypoint.sh"
