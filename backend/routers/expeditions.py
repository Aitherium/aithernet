"""expeditions.py — AitherNet / ShadowBroker Global Agent Expedition Router.

Public-read safe tracking, live SSE streaming, and delivered report routes:
  - GET    /api/expeditions/presets               Curated "Impossible Places" & World Tour missions
  - GET    /api/expeditions/status                Aggregate expedition counts & available agent personas
  - GET    /api/expeditions                       List active & completed expeditions
  - GET    /api/expeditions/geojson               Live RFC 7946 GeoJSON (routes, waypoints, moving agents)
  - GET    /api/expeditions/{id}                  Full live expedition state, discoveries & delivered report
  - GET    /api/expeditions/{id}/stream           Real-time SSE event stream with full history replay
  - GET    /api/expeditions/{id}/report.md        Downloadable Markdown Field Report
  - GET    /api/expeditions/{id}/report.html      Standalone Aitherium Obsidian HTML Field Report
  - GET    /api/expeditions/{id}/package.zip      Cryptographically sealed Ed25519 awseal-v1 offline ZIP
  - GET    /api/expeditions/{id}/audio            Spoken field dispatch MP3 (chatterbox:aither)

Operator-gated dispatch & lifecycle routes (fail-closed 403 via require_dossier_operator):
  - POST   /api/expeditions                       Dispatch an agent (or squad) to explore any place(s) on Earth
  - POST   /api/expeditions/{id}/retry-pass       Re-fly agent for a fresh Return Pass (weather/change check)
  - POST   /api/expeditions/{id}/promote-dossier  Promote delivered expedition into an IMF Dead-Drop Dossier
  - DELETE /api/expeditions/{id}                  Delete an expedition record and artifacts
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any, AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from auth import _public_read_routes_enabled, require_public_read_or_local_operator
from limiter import limiter
from routers.dossiers import require_dossier_operator
from services.expedition_renderer import render_expedition_html, render_expedition_markdown
from services.expedition_service import (
    AGENT_PERSONAS,
    EXPEDITION_PRESETS,
    ask_expedition,
    build_expeditions_geojson,
    cancel_expedition,
    delete_expedition,
    dispatch_expedition,
    get_expedition,
    get_expedition_file,
    get_expedition_world_chunk,
    get_expeditions_status,
    get_world_chunk,
    list_expeditions,
    promote_expedition_to_dossier,
    publish_expedition_to_openaw,
    steer_expedition,
    subscribe_expedition,
    trigger_return_pass,
)

logger = logging.getLogger("routers.expeditions")

router = APIRouter(prefix="/api/expeditions", tags=["world-expeditions"])

_REPORT_HTML_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https:; "
    "media-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'self' https://aitherium.com https://*.aitherium.com; "
    "base-uri 'self'"
)


def _public_base_url(request: Request) -> str:
    env_base = os.environ.get("SHADOWBROKER_PUBLIC_URL", "").strip().rstrip("/")
    if env_base:
        return env_base
    fwd_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    fwd_proto = (request.headers.get("x-forwarded-proto") or "https").split(",")[0].strip()
    if fwd_host and ("aithernet" in fwd_host or "shadowbroker" in fwd_host):
        return f"{fwd_proto}://{fwd_host}"
    return "https://aithernet.aitherium.com"


class ExpeditionStopInput(BaseModel):
    query: str = Field(default="", max_length=160)
    place: str = Field(default="", max_length=160)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    note: str = Field(default="", max_length=300)


class ExpeditionDispatchRequest(BaseModel):
    destination: str = Field(default="", max_length=180)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    stops: list[ExpeditionStopInput] | None = Field(default=None, max_length=6)
    title: str = Field(default="", max_length=160)
    mission_brief: str = Field(default="", max_length=1200)
    agent_persona: str = Field(default="aither", max_length=32)
    focus: str = Field(default="human_vs_nature", max_length=40)
    radius_km: float = Field(default=120.0, ge=15.0, le=500.0)
    synthesize_voice: bool = Field(default=False)
    force_weather_retry: bool = Field(default=False)


class ExpeditionSteerRequest(BaseModel):
    instruction: str = Field(default="", max_length=600)
    directive: str = Field(default="", max_length=600)
    message: str = Field(default="", max_length=600)
    priority: str = Field(default="high", max_length=16)


class ExpeditionAskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=600)


class ExpeditionPublishOpenAWRequest(BaseModel):
    project_slug: str = Field(default="world-expeditions", max_length=64)
    channel: str = Field(default="expeditions", max_length=48)
    openaw_token: str = Field(default="", max_length=256)


async def _require_public_ask_or_operator(request: Request) -> None:
    """Allow public expedition Q&A when SHADOWBROKER_PUBLIC_READ_ROUTES is enabled, else operator auth."""
    if _public_read_routes_enabled():
        return
    await require_dossier_operator(request)


# ---------------------------------------------------------------------------
# Public read-safe routes
# ---------------------------------------------------------------------------

@router.get("/presets", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("60/minute")
async def expeditions_presets(request: Request) -> dict[str, Any]:
    return {
        "ok": True,
        "presets": EXPEDITION_PRESETS,
        "personas": list(AGENT_PERSONAS.values()),
    }


@router.get("/status", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("60/minute")
async def expeditions_status(request: Request) -> dict[str, Any]:
    return await asyncio.to_thread(get_expeditions_status)


@router.get("/geojson", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("60/minute")
async def expeditions_geojson(request: Request) -> dict[str, Any]:
    return await asyncio.to_thread(build_expeditions_geojson)


@router.get("/world-chunk", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("120/minute")
async def expeditions_world_chunk(
    request: Request,
    lat: float = Query(..., ge=-85.0, le=85.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    cx: int = Query(default=0, ge=-500, le=500),
    cz: int = Query(default=0, ge=-500, le=500),
    chunk_m: int = Query(default=240, ge=80, le=600),
) -> dict[str, Any]:
    """Real-world 3D procedural chunk (OSM buildings/roads/water/parks/POIs + 9x9 elevation + weather)."""
    return await asyncio.to_thread(
        get_world_chunk,
        lat=lat,
        lng=lng,
        cx=cx,
        cz=cz,
        chunk_m=chunk_m,
    )


@router.get("", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("60/minute")
async def expeditions_list(
    request: Request,
    limit: int = Query(default=40, ge=1, le=200),
) -> dict[str, Any]:
    return await asyncio.to_thread(list_expeditions, limit=limit)


@router.get("/{expedition_id}/world-chunk", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("120/minute")
async def expedition_world_chunk(
    request: Request,
    expedition_id: str,
    cx: int = Query(default=0, ge=-500, le=500),
    cz: int = Query(default=0, ge=-500, le=500),
    chunk_m: int = Query(default=240, ge=80, le=600),
    stop_index: int = Query(default=0, ge=0, le=10),
) -> dict[str, Any]:
    """Real-world 3D procedural chunk anchored to an expedition's destination coordinates."""
    chunk = await asyncio.to_thread(
        get_expedition_world_chunk,
        expedition_id,
        cx=cx,
        cz=cz,
        chunk_m=chunk_m,
        stop_index=stop_index,
    )
    if not chunk:
        raise HTTPException(status_code=404, detail="Expedition not found")
    return chunk


@router.get("/{expedition_id}", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("60/minute")
async def expedition_detail(request: Request, expedition_id: str) -> dict[str, Any]:
    doc = await asyncio.to_thread(get_expedition, expedition_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Expedition not found")
    return {"ok": True, "expedition": doc}


@router.get("/{expedition_id}/stream", dependencies=[Depends(require_public_read_or_local_operator)])
async def expedition_stream(request: Request, expedition_id: str) -> StreamingResponse:
    """Real-time Server-Sent Events stream with full history replay for late-joining viewers."""
    doc = await asyncio.to_thread(get_expedition, expedition_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Expedition not found")

    async def _gen() -> AsyncIterator[str]:
        q, unsub = subscribe_expedition(expedition_id)
        try:
            # 1) Replay full event history so UI never misses an earlier step
            latest = await asyncio.to_thread(get_expedition, expedition_id)
            sent_seq = 0
            if latest:
                snapshot_ev = {
                    "event_type": "snapshot",
                    "expedition_id": expedition_id,
                    "status": latest.get("status"),
                    "phase": latest.get("phase"),
                    "progress_pct": latest.get("progress_pct", 0),
                    "current_position": latest.get("current_position"),
                }
                yield f"event: snapshot\ndata: {json.dumps(snapshot_ev, ensure_ascii=False)}\n\n"
                for ev in latest.get("events") or []:
                    seq = int(ev.get("seq") or 0)
                    if seq > sent_seq:
                        sent_seq = seq
                        yield f"event: {ev.get('event_type', 'step')}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
                if latest.get("status") in ("completed", "failed", "cancelled", "interrupted"):
                    yield f"event: done\ndata: {json.dumps({'status': latest.get('status'), 'expedition_id': expedition_id})}\n\n"
                    return

            # 2) Live stream until completed/failed/cancelled/interrupted or client disconnects
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=12.0)
                    seq = int(ev.get("seq") or 0)
                    if seq > sent_seq or seq == 0:
                        if seq > sent_seq:
                            sent_seq = seq
                        ev_type = str(ev.get("event_type") or "step")
                        yield f"event: {ev_type}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
                        if ev_type in ("report_ready", "error", "cancelled", "interrupted") or ev.get("status") in ("completed", "failed", "cancelled", "interrupted"):
                            yield f"event: done\ndata: {json.dumps({'status': ev.get('status'), 'expedition_id': expedition_id})}\n\n"
                            break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    chk = await asyncio.to_thread(get_expedition, expedition_id)
                    if chk and chk.get("status") in ("completed", "failed", "cancelled", "interrupted"):
                        yield f"event: done\ndata: {json.dumps({'status': chk.get('status'), 'expedition_id': expedition_id})}\n\n"
                        break
        finally:
            unsub()

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{expedition_id}/report.md", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("60/minute")
async def expedition_report_markdown(request: Request, expedition_id: str) -> PlainTextResponse:
    raw = await asyncio.to_thread(get_expedition_file, expedition_id, "REPORT.md")
    if raw is not None:
        text = raw.decode("utf-8", errors="replace")
    else:
        doc = await asyncio.to_thread(get_expedition, expedition_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Expedition not found")
        text = render_expedition_markdown(doc)
    return PlainTextResponse(
        content=text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'inline; filename="{expedition_id}-report.md"'},
    )


@router.get("/{expedition_id}/report.html", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("60/minute")
async def expedition_report_html(request: Request, expedition_id: str) -> HTMLResponse:
    raw = await asyncio.to_thread(get_expedition_file, expedition_id, "report.html")
    if raw is not None:
        html_doc = raw.decode("utf-8", errors="replace")
    else:
        doc = await asyncio.to_thread(get_expedition, expedition_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Expedition not found")
        html_doc = render_expedition_html(doc, public_base_url=_public_base_url(request))
    return HTMLResponse(
        content=html_doc,
        status_code=200,
        headers={
            "Cache-Control": "no-store, max-age=0",
            "Content-Security-Policy": _REPORT_HTML_CSP,
        },
    )


@router.get("/{expedition_id}/package.zip", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("30/minute")
async def expedition_package_zip(request: Request, expedition_id: str) -> Response:
    raw = await asyncio.to_thread(get_expedition_file, expedition_id, "package.zip")
    if raw is None:
        raise HTTPException(status_code=404, detail="Expedition ZIP package not yet sealed")
    return Response(
        content=raw,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{expedition_id}-expedition.zip"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/{expedition_id}/audio", dependencies=[Depends(require_public_read_or_local_operator)])
@limiter.limit("30/minute")
async def expedition_audio(request: Request, expedition_id: str) -> Response:
    raw = await asyncio.to_thread(get_expedition_file, expedition_id, "field_dispatch.mp3")
    if raw is None:
        raise HTTPException(status_code=404, detail="No spoken field dispatch recorded for this expedition")
    return Response(
        content=raw,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )


# ---------------------------------------------------------------------------
# Operator-gated dispatch & lifecycle routes
# ---------------------------------------------------------------------------

@router.post("", dependencies=[Depends(require_dossier_operator)])
@limiter.limit("20/minute")
async def launch_expedition(request: Request, body: ExpeditionDispatchRequest) -> dict[str, Any]:
    stops_dicts = (
        [s.model_dump() for s in body.stops]
        if body.stops
        else None
    )
    try:
        return await asyncio.to_thread(
            dispatch_expedition,
            destination=body.destination,
            lat=body.lat,
            lng=body.lng,
            stops=stops_dicts,
            title=body.title,
            mission_brief=body.mission_brief,
            agent_persona=body.agent_persona,
            focus=body.focus,
            radius_km=body.radius_km,
            synthesize_voice=body.synthesize_voice,
            force_weather_retry=body.force_weather_retry,
            public_base_url=_public_base_url(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{expedition_id}/ask", dependencies=[Depends(_require_public_ask_or_operator)])
@limiter.limit("20/minute")
async def expedition_ask(request: Request, expedition_id: str, body: ExpeditionAskRequest) -> dict[str, Any]:
    """Answer a follow-up question strictly grounded in the expedition's collected evidence."""
    try:
        res = await asyncio.to_thread(ask_expedition, expedition_id, body.question)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="Expedition not found")
    return res


@router.post("/{expedition_id}/publish-openaw", dependencies=[Depends(_require_public_ask_or_operator)])
@limiter.limit("15/minute")
async def expedition_publish_openaw(
    request: Request,
    expedition_id: str,
    body: ExpeditionPublishOpenAWRequest = ExpeditionPublishOpenAWRequest(),
) -> dict[str, Any]:
    """Publish (with oaw_pat_ token) or stage a verified expedition report for openaw.org."""
    tok = (body.openaw_token or request.headers.get("x-openaw-token") or "").strip()
    if not tok:
        auth_hdr = (request.headers.get("authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer oaw_pat_"):
            tok = auth_hdr[7:].strip()
    res = await asyncio.to_thread(
        publish_expedition_to_openaw,
        expedition_id,
        project_slug=body.project_slug,
        channel=body.channel,
        openaw_token=tok,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="Expedition not found")
    return res


@router.post("/{expedition_id}/steer", dependencies=[Depends(require_dossier_operator)])
@limiter.limit("20/minute")
async def expedition_steer(request: Request, expedition_id: str, body: ExpeditionSteerRequest) -> dict[str, Any]:
    """Inject a live steering directive into a running expedition + trigger targeted AitherSearch probe."""
    instr = (body.instruction or body.directive or body.message or "").strip()
    if not instr:
        raise HTTPException(status_code=400, detail="Provide a non-empty steering instruction")
    try:
        res = await asyncio.to_thread(steer_expedition, expedition_id, instr, priority=body.priority)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="Expedition not found")
    return res


@router.post("/{expedition_id}/cancel", dependencies=[Depends(require_dossier_operator)])
@limiter.limit("20/minute")
async def expedition_cancel(request: Request, expedition_id: str) -> dict[str, Any]:
    """Cancel a queued or running expedition cleanly."""
    res = await asyncio.to_thread(cancel_expedition, expedition_id)
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="Expedition not found")
    return res


@router.post("/{expedition_id}/retry-pass", dependencies=[Depends(require_dossier_operator)])
@limiter.limit("12/minute")
async def expedition_retry_pass(request: Request, expedition_id: str) -> dict[str, Any]:
    res = await asyncio.to_thread(
        trigger_return_pass,
        expedition_id,
        public_base_url=_public_base_url(request),
    )
    if not res.get("ok"):
        code = 404 if res.get("error") == "not_found" else 409
        raise HTTPException(status_code=code, detail=res.get("error", "retry failed"))
    return res


@router.post("/{expedition_id}/promote-dossier", dependencies=[Depends(require_dossier_operator)])
@limiter.limit("12/minute")
async def expedition_promote_dossier(request: Request, expedition_id: str) -> dict[str, Any]:
    res = await asyncio.to_thread(
        promote_expedition_to_dossier,
        expedition_id,
        public_base_url=_public_base_url(request),
    )
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail=res.get("error", "promote failed"))
    return res


@router.delete("/{expedition_id}", dependencies=[Depends(require_dossier_operator)])
@limiter.limit("20/minute")
async def expedition_delete(request: Request, expedition_id: str) -> dict[str, Any]:
    res = await asyncio.to_thread(delete_expedition, expedition_id)
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="Expedition not found")
    return res
