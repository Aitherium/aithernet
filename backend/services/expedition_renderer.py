"""expedition_renderer.py — Aitherium Obsidian Field Report Renderers (Markdown + Standalone HTML).

Produces publication-grade World Expedition Field Reports from real collected telemetry,
weather journals (including bad-weather Return Passes), Wikimedia/AitherSearch imagery,
OSM landmarks, ShadowBroker live sensor snapshots, local-LLM narrative chapters,
and Ed25519 awseal-v1 cryptographic provenance.
"""

from __future__ import annotations

import html
from typing import Any


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_num(val: Any, suffix: str = "") -> str:
    if val is None or val == "":
        return "—"
    try:
        f = float(val)
        if f.is_integer():
            return f"{int(f):,}{suffix}"
        return f"{f:,.1f}{suffix}"
    except (TypeError, ValueError):
        return f"{val}{suffix}"


def render_expedition_markdown(exp: dict[str, Any]) -> str:
    """Render a clean, portable Markdown Field Expedition Report."""
    report = exp.get("report") or {}
    stops = exp.get("stops") or []
    seal = exp.get("awseal") or {}
    scores = report.get("scores") or {}
    lines: list[str] = []

    headline = report.get("headline") or exp.get("title") or exp.get("destination_label") or "World Expedition Report"
    verdict = report.get("field_verdict") or "FIELD REPORT DELIVERED"
    lines.append(f"# {headline}")
    lines.append("")
    lines.append(
        f"> **Expedition ID:** `{exp.get('expedition_id', '')}` · "
        f"**Agent:** `{exp.get('agent_persona', 'Aither')}` · "
        f"**Verdict:** `{verdict}` · "
        f"**Status:** `{str(exp.get('status', '')).upper()}` · "
        f"**Completed:** `{exp.get('completed_at') or exp.get('updated_at') or ''}`"
    )
    lines.append("")

    if report.get("subtitle"):
        lines.append(f"*{report['subtitle']}*")
        lines.append("")

    if exp.get("mission_brief"):
        lines.append("## Mission Directive")
        lines.append("")
        lines.append(str(exp["mission_brief"]))
        lines.append("")

    if report.get("executive_dispatch"):
        lines.append("## Executive Field Dispatch")
        lines.append("")
        lines.append(str(report["executive_dispatch"]))
        lines.append("")

    if report.get("human_vs_nature"):
        lines.append("## Human Engineering vs. Nature")
        lines.append("")
        lines.append(str(report["human_vs_nature"]))
        lines.append("")

    if report.get("weather_story"):
        lines.append("## Weather & Return-Pass Journal")
        lines.append("")
        lines.append(str(report["weather_story"]))
        lines.append("")

    if scores:
        lines.append("## Field Scorecard (0–100)")
        lines.append("")
        lines.append("| Metric | Score |")
        lines.append("| --- | ---: |")
        for key, label in (
            ("overall_wonder", "Overall Wonder Index"),
            ("engineering_audacity", "Engineering Audacity"),
            ("natural_drama", "Natural Drama"),
            ("remoteness", "Remoteness & Access Challenge"),
            ("live_activity", "Live Sensor & Airspace Activity"),
        ):
            if key in scores:
                lines.append(f"| {label} | **{scores[key]} / 100** |")
        lines.append("")

    chapters = report.get("chapters") or []
    if chapters:
        lines.append("## Field Chapters")
        lines.append("")
        for ch in chapters:
            lines.append(f"### {ch.get('title', 'Field Note')}")
            lines.append("")
            lines.append(str(ch.get("body", "")))
            lines.append("")

    for idx, stop in enumerate(stops, start=1):
        lines.append(f"## Stop {idx}: {stop.get('display_name') or stop.get('query') or 'Destination'}")
        lines.append("")
        lines.append(
            f"- **Coordinates:** `{stop.get('lat', 0):.5f}, {stop.get('lng', 0):.5f}` "
            f"({stop.get('country') or 'Earth'}) · **Elevation:** {_fmt_num(stop.get('elevation_m'), ' m')} · "
            f"**Transit Distance:** {_fmt_num(stop.get('transit_km'), ' km')} · "
            f"**Passes:** {stop.get('pass_count', 1)}"
        )
        w = stop.get("weather") or {}
        if w:
            lines.append(
                f"- **Live Weather:** {w.get('condition', 'Unknown')} · "
                f"{_fmt_num(w.get('temp_c'), '°C')} · Wind {_fmt_num(w.get('wind_kmh'), ' km/h')} · "
                f"Cloud Cover {_fmt_num(w.get('cloud_cover_pct'), '%')} · "
                f"Visibility {_fmt_num(w.get('visibility_km'), ' km')}"
                + (" · **WEATHER HOLD -> RETURN PASS EXECUTED**" if w.get("weather_hold_triggered") else "")
            )
        sensors = stop.get("sensors") or {}
        counts = sensors.get("counts") or {}
        if counts:
            lines.append(
                f"- **ShadowBroker Live Sensors ({_fmt_num(stop.get('radius_km'), ' km')} radius):** "
                f"Flights `{counts.get('commercial_flights', 0)}` (Mil `{counts.get('military_flights', 0)}`) · "
                f"CCTV `{counts.get('cctv', 0)}` · Satellites `{counts.get('satellites', 0)}` · "
                f"Ships `{counts.get('ships', 0)}` · Power Plants `{counts.get('power_plants', 0)}` "
                f"({_fmt_num(sensors.get('total_capacity_mw'), ' MW')}) · "
                f"Datacenters `{counts.get('datacenters', 0)}` · Earthquakes `{counts.get('earthquakes', 0)}` · "
                f"Thermal/Fires `{counts.get('firms_fires', 0)}` · News/GDELT `{counts.get('news', 0) + counts.get('gdelt', 0)}`"
            )
        lines.append("")

        landmarks = stop.get("landmarks") or []
        if landmarks:
            lines.append("### Ground Landmarks & Structures Discovered")
            lines.append("")
            for lm in landmarks[:10]:
                dist_txt = f" ({lm['dist_km']:.1f} km)" if lm.get("dist_km") is not None else ""
                lines.append(f"- **{lm.get('name', 'Landmark')}** [{lm.get('category', 'poi')}]{dist_txt}")
            lines.append("")

        wiki = stop.get("wikipedia") or []
        if wiki:
            lines.append("### Verified Encyclopedic Context")
            lines.append("")
            for art in wiki[:4]:
                url = art.get("url") or ""
                title = art.get("title") or "Article"
                extract = (art.get("extract") or "")[:360]
                if url:
                    lines.append(f"- **[{title}]({url})** — {extract}")
                else:
                    lines.append(f"- **{title}** — {extract}")
            lines.append("")

        web = stop.get("web_intel") or []
        if web:
            lines.append("### Live Web & Eyewitness Sources")
            lines.append("")
            for item in web[:6]:
                url = item.get("url") or ""
                title = item.get("title") or "Source"
                snip = (item.get("snippet") or "")[:240]
                if url:
                    lines.append(f"- [{title}]({url}) — {snip}")
                else:
                    lines.append(f"- **{title}** — {snip}")
            lines.append("")

        photos = stop.get("photos") or []
        if photos:
            lines.append("### Visual Evidence Gallery")
            lines.append("")
            for ph in photos[:6]:
                cap = ph.get("title") or "Field capture"
                src = ph.get("source") or "web"
                lines.append(f"- {cap} ({src}): {ph.get('url', '')}")
            lines.append("")

        satellite = stop.get("satellite") or {}
        vision_notes = stop.get("vision_notes") or []
        if satellite.get("tile_url") or vision_notes:
            lines.append("### Visual Eyes & Aither-Vision AI Observations")
            lines.append("")
            if satellite.get("tile_url"):
                lines.append(
                    f"- **ESRI World Imagery Satellite Tile (z{satellite.get('zoom', 16)}):** "
                    f"[View Satellite Tile]({satellite.get('tile_url')})"
                )
            for vn in vision_notes[:6]:
                src_type = str(vn.get("source_type") or "visual").upper()
                v_tag = "verified" if vn.get("verified") else "fallback"
                lines.append(
                    f"- **[{src_type}] {vn.get('title', 'Visual Frame')}** "
                    f"*({vn.get('model', 'aither-vision')}, {v_tag})* — {vn.get('observation', '')}"
                )
            lines.append("")

    steers = exp.get("steering_directives") or []
    if steers:
        lines.append("## Operator Steering Directives")
        lines.append("")
        for sd in steers:
            lines.append(f"- `{sd.get('ts', '')}` — **{sd.get('instruction', '')}**")
        lines.append("")

    qa_hist = exp.get("qa_history") or []
    if qa_hist:
        lines.append("## Grounded Field Q&A")
        lines.append("")
        for qa in qa_hist:
            lines.append(f"### Q: {qa.get('question', '')}")
            lines.append("")
            lines.append(str(qa.get("answer", "")))
            cites = ", ".join(str(c) for c in (qa.get("citations") or []))
            if cites:
                lines.append(f"\n*Model: `{qa.get('model', 'aitherzeal-35b')}` · Sources: {cites}*")
            lines.append("")

    highlights = report.get("field_highlights") or []
    if highlights:
        lines.append("## Key Findings")
        lines.append("")
        for h in highlights:
            lines.append(
                f"- **[{h.get('category', 'FINDING')}] {h.get('title', '')}** — "
                f"{h.get('detail', '')} *(source: {h.get('evidence_source', 'live recon')})*"
            )
        lines.append("")

    events = exp.get("events") or []
    if events:
        lines.append("## Agent Chronological Telemetry Log")
        lines.append("")
        for ev in events[-40:]:
            lines.append(
                f"- `{ev.get('ts', '')}` **[{ev.get('phase', 'expedition')}]** "
                f"({ev.get('progress_pct', 0)}%) {ev.get('message', '')}"
            )
        lines.append("")

    lines.append("## Cryptographic Provenance (`awseal-v1`)")
    lines.append("")
    lines.append(f"- **Merkle Root:** `{seal.get('merkle_root', 'pending')}`")
    lines.append(f"- **Signer Key ID:** `{seal.get('key_id', 'pending')}` (`{seal.get('alg', 'ed25519')}`)")
    lines.append(f"- **Synthesis Engine:** `{report.get('synthesis_model', 'deterministic')}`")
    lines.append("")
    return "\n".join(lines)


def render_expedition_html(exp: dict[str, Any], *, public_base_url: str = "") -> str:
    """Render a standalone Aitherium Obsidian interactive HTML Field Report."""
    exp_id = str(exp.get("expedition_id") or "")
    report = exp.get("report") or {}
    stops = exp.get("stops") or []
    seal = exp.get("awseal") or {}
    scores = report.get("scores") or {}
    events = exp.get("events") or []
    has_audio = bool(exp.get("has_audio"))

    headline = report.get("headline") or exp.get("title") or exp.get("destination_label") or "World Expedition Report"
    subtitle = report.get("subtitle") or "Autonomous AitherNet / ShadowBroker Global Field Reconnaissance"
    verdict = report.get("field_verdict") or "DELIVERED"
    base = public_base_url.rstrip("/")
    api_prefix = f"{base}/api/expeditions/{_esc(exp_id)}" if base else f"/api/expeditions/{_esc(exp_id)}"

    # Gather hero photos across stops
    all_photos: list[dict[str, Any]] = []
    for st in stops:
        for ph in st.get("photos") or []:
            if ph.get("url"):
                all_photos.append({**ph, "stop_name": st.get("display_name") or st.get("query") or ""})

    score_cards_html = ""
    for key, label, color in (
        ("overall_wonder", "WONDER INDEX", "#22d3ee"),
        ("engineering_audacity", "ENGINEERING", "#f59e0b"),
        ("natural_drama", "NATURE DRAMA", "#10b981"),
        ("remoteness", "REMOTENESS", "#a78bfa"),
        ("live_activity", "LIVE SENSORS", "#38bdf8"),
    ):
        val = int(scores.get(key, 0) or 0)
        score_cards_html += f"""
        <div class="score-card">
          <div class="score-head"><span>{label}</span><strong style="color:{color}">{val}/100</strong></div>
          <div class="score-track"><div class="score-fill" style="width:{max(0, min(100, val))}%;background:{color}"></div></div>
        </div>
        """

    photos_html = ""
    if all_photos:
        cards = []
        for ph in all_photos[:8]:
            cards.append(
                f"""<figure class="photo-card">
                  <a href="{_esc(ph.get('url'))}" target="_blank" rel="noopener noreferrer">
                    <img src="{_esc(ph.get('thumb_url') or ph.get('url'))}" alt="{_esc(ph.get('title') or 'Field photo')}" loading="lazy" />
                  </a>
                  <figcaption>
                    <span class="photo-title">{_esc((ph.get('title') or 'Field Evidence')[:80])}</span>
                    <span class="photo-meta">{_esc(ph.get('source') or 'OSINT')} · {_esc(ph.get('stop_name') or '')}</span>
                  </figcaption>
                </figure>"""
            )
        photos_html = f"""<section class="panel">
          <div class="panel-title">VISUAL FIELD EVIDENCE ({len(all_photos)} CAPTURED)</div>
          <div class="photo-grid">{''.join(cards)}</div>
        </section>"""

    chapters_html = ""
    for ch in report.get("chapters") or []:
        chapters_html += f"""
        <div class="chapter">
          <h3>{_esc(ch.get('title') or 'Chapter')}</h3>
          <p>{_esc(ch.get('body') or '')}</p>
        </div>
        """

    highlights_html = ""
    for h in report.get("field_highlights") or []:
        highlights_html += f"""
        <div class="finding">
          <span class="badge">{_esc(h.get('category') or 'FIELD')}</span>
          <div>
            <div class="finding-title">{_esc(h.get('title') or '')}</div>
            <div class="finding-detail">{_esc(h.get('detail') or '')}</div>
            <div class="finding-src">Source: {_esc(h.get('evidence_source') or 'Live Recon')}</div>
          </div>
        </div>
        """

    stops_html = ""
    for idx, st in enumerate(stops, start=1):
        w = st.get("weather") or {}
        sensors = st.get("sensors") or {}
        counts = sensors.get("counts") or {}
        hold_badge = (
            '<span class="hold-badge">WEATHER HOLD → PASS 2 EXECUTED</span>'
            if w.get("weather_hold_triggered")
            else '<span class="clear-badge">PASS 1 CLEAR</span>'
        )
        lm_items: list[str] = []
        for lm in (st.get("landmarks") or [])[:8]:
            d_val = lm.get("dist_km")
            dist_part = f" · {float(d_val):.1f} km" if d_val is not None else ""
            lm_items.append(
                f"<li><strong>{_esc(lm.get('name'))}</strong> <span>{_esc(lm.get('category'))}{dist_part}</span></li>"
            )
        lm_rows = "".join(lm_items) or "<li><span>No named Overpass POIs returned in radius</span></li>"
        cctv_rows = "".join(
            f"<li><strong>{_esc(c.get('name') or 'Live Cam')}</strong> <span>{c.get('dist_km', 0):.1f} km</span></li>"
            for c in (sensors.get("nearest_cctv") or [])[:5]
        ) or "<li><span>No public CCTV nodes within scan radius</span></li>"
        web_rows = "".join(
            f"<li><a href='{_esc(item.get('url'))}' target='_blank' rel='noopener noreferrer'>{_esc(item.get('title') or item.get('url'))}</a>"
            f"<div class='snip'>{_esc((item.get('snippet') or '')[:200])}</div></li>"
            for item in (st.get("web_intel") or [])[:5]
        )
        sat = st.get("satellite") or {}
        v_notes = st.get("vision_notes") or []
        vision_cards: list[str] = []
        for vn in v_notes[:4]:
            v_img = vn.get("image_url") or ""
            v_thumb = (
                f"<a href='{_esc(v_img)}' target='_blank' rel='noopener noreferrer'>"
                f"<img class='vision-thumb' src='{_esc(v_img)}' alt='{_esc(vn.get('title') or 'Visual')}' loading='lazy' /></a>"
                if v_img
                else ""
            )
            v_state = "VERIFIED" if vn.get("verified") else "STAGED"
            vision_cards.append(
                f"<div class='vision-card'>{v_thumb}"
                f"<div class='vision-body'>"
                f"<div class='vision-head'><span class='badge'>{_esc(str(vn.get('source_type') or 'VISION').upper())}</span>"
                f"<span class='mono-chip'>{_esc(vn.get('model') or 'aither-vision')} · {v_state}</span></div>"
                f"<div class='finding-title'>{_esc(vn.get('title') or 'Visual Frame')}</div>"
                f"<div class='finding-detail'>{_esc(vn.get('observation') or '')}</div>"
                f"</div></div>"
            )
        sat_link_html = ""
        if sat.get("tile_url"):
            sat_link_html = (
                f"<div style='margin-bottom:8px;font-family:JetBrains Mono,monospace;font-size:11px;color:var(--muted)'>"
                f"ESRI World Imagery z{int(sat.get('zoom') or 16)} · "
                f"<a style='color:var(--cyan)' href='{_esc(sat.get('tile_url'))}' target='_blank' rel='noopener noreferrer'>Open Satellite Tile</a>"
                f"</div>"
            )
        vision_block = (
            f"<div class='subhead' style='margin-top:14px'>VISUAL EYES · SATELLITE &amp; AITHER-VISION AI</div>"
            f"{sat_link_html}<div class='vision-grid'>{''.join(vision_cards)}</div>"
            if (vision_cards or sat_link_html)
            else ""
        )
        stops_html += f"""
        <section class="panel stop-panel">
          <div class="stop-header">
            <div>
              <div class="eyebrow">STOP {idx:02d} · {_esc(st.get('country') or 'EARTH')} · {_esc(f"{st.get('lat', 0):.4f}, {st.get('lng', 0):.4f}")}</div>
              <h2>{_esc(st.get('display_name') or st.get('query'))}</h2>
            </div>
            <div class="stop-badges">
              {hold_badge}
              <span class="mono-chip">ELEV {_esc(_fmt_num(st.get('elevation_m'), 'm'))}</span>
              <span class="mono-chip">TRANSIT {_esc(_fmt_num(st.get('transit_km'), 'km'))}</span>
            </div>
          </div>
          <div class="telemetry-strip">
            <div><label>WEATHER</label><strong>{_esc(w.get('condition') or '—')}</strong></div>
            <div><label>TEMP</label><strong>{_esc(_fmt_num(w.get('temp_c'), '°C'))}</strong></div>
            <div><label>CLOUDS</label><strong>{_esc(_fmt_num(w.get('cloud_cover_pct'), '%'))}</strong></div>
            <div><label>VISIBILITY</label><strong>{_esc(_fmt_num(w.get('visibility_km'), ' km'))}</strong></div>
            <div><label>WIND</label><strong>{_esc(_fmt_num(w.get('wind_kmh'), ' km/h'))}</strong></div>
            <div><label>FLIGHTS</label><strong>{int(counts.get('commercial_flights', 0)) + int(counts.get('military_flights', 0))}</strong></div>
            <div><label>CCTV</label><strong>{int(counts.get('cctv', 0))}</strong></div>
            <div><label>SATELLITES</label><strong>{int(counts.get('satellites', 0))}</strong></div>
            <div><label>POWER MW</label><strong>{_esc(_fmt_num(sensors.get('total_capacity_mw'), ' MW'))}</strong></div>
          </div>
          <div class="two-col">
            <div>
              <div class="subhead">GROUND LANDMARKS (OSM OVERPASS)</div>
              <ul class="clean-list">{lm_rows}</ul>
            </div>
            <div>
              <div class="subhead">NEAREST LIVE CCTV & SENSORS</div>
              <ul class="clean-list">{cctv_rows}</ul>
            </div>
          </div>
          {vision_block}
          {f"<div class='subhead' style='margin-top:14px'>WEB & EYEWITNESS SOURCES</div><ul class='source-list'>{web_rows}</ul>" if web_rows else ""}
        </section>
        """

    log_rows = "".join(
        f"<div class='log-row'><span class='log-ts'>{_esc(ev.get('ts', ''))}</span>"
        f"<span class='log-phase'>{_esc(ev.get('phase', 'step'))}</span>"
        f"<span class='log-pct'>{int(ev.get('progress_pct', 0))}%</span>"
        f"<span class='log-msg'>{_esc(ev.get('message', ''))}</span></div>"
        for ev in events[-60:]
    )

    audio_block = (
        f"""<section class="panel audio-panel">
          <div class="panel-title">SPOKEN FIELD DISPATCH (chatterbox:aither)</div>
          <audio controls preload="none" src="{api_prefix}/audio" style="width:100%;margin-top:8px;"></audio>
        </section>"""
        if has_audio
        else ""
    )

    steer_items = "".join(
        f"<div class='finding'><span class='badge'>STEER</span><div>"
        f"<div class='finding-title'>{_esc(sd.get('instruction') or '')}</div>"
        f"<div class='finding-src'>{_esc(sd.get('ts') or '')} · {len(sd.get('probe_results') or [])} targeted probe hits</div>"
        f"</div></div>"
        for sd in (exp.get("steering_directives") or [])
    )
    steer_block = (
        f"<section class='panel'><div class='panel-title'>OPERATOR STEERING DIRECTIVES</div>{steer_items}</section>"
        if steer_items
        else ""
    )

    qa_items = "".join(
        f"<div class='chapter'><h3>Q: {_esc(qa.get('question') or '')}</h3>"
        f"<p>{_esc(qa.get('answer') or '')}</p>"
        f"<div class='finding-src'>Model: {_esc(qa.get('model') or 'aitherzeal-35b')} · Sources: {_esc(', '.join(qa.get('citations') or []))}</div></div>"
        for qa in (exp.get("qa_history") or [])
    )
    qa_block = (
        f"<section class='panel'><div class='panel-title'>GROUNDED FIELD Q&amp;A</div>{qa_items}</section>"
        if qa_items
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{_esc(headline)} — AitherNet Expedition Report</title>
  <style>
    :root {{
      --bg: #07080B;
      --surface: #0C0E13;
      --border: rgba(255,255,255,0.09);
      --cyan: #22d3ee;
      --emerald: #10b981;
      --amber: #f59e0b;
      --text: #e4e4e7;
      --muted: #9ca3af;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Inter, system-ui, -apple-system, sans-serif;
      line-height: 1.55;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; padding: 28px 20px 64px; }}
    .hero {{
      border: 1px solid var(--border);
      background: linear-gradient(180deg, rgba(34,211,238,0.08), rgba(12,14,19,0.96) 55%);
      border-radius: 10px;
      padding: 24px 26px;
      margin-bottom: 18px;
    }}
    .eyebrow {{
      font-family: 'JetBrains Mono', ui-monospace, monospace;
      font-size: 11px;
      letter-spacing: 0.16em;
      text-transform: uppercase;
      color: var(--cyan);
    }}
    h1 {{ margin: 8px 0 6px; font-size: 28px; line-height: 1.2; color: #fff; }}
    h2 {{ margin: 4px 0 0; font-size: 18px; color: #fff; }}
    h3 {{ margin: 0 0 6px; font-size: 14px; color: var(--cyan); font-family: 'JetBrains Mono', monospace; }}
    .subtitle {{ color: var(--muted); font-size: 14px; margin: 0 0 16px; }}
    .meta-bar {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    .chip, .mono-chip {{
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      padding: 4px 9px;
      border-radius: 5px;
      border: 1px solid var(--border);
      background: rgba(255,255,255,0.03);
      color: #d4d4d8;
    }}
    .verdict-chip {{
      border-color: rgba(16,185,129,0.45);
      background: rgba(16,185,129,0.14);
      color: #6ee7b7;
      font-weight: 700;
    }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }}
    .btn {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      text-decoration: none;
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      font-weight: 600;
      letter-spacing: 0.08em;
      padding: 7px 12px;
      border-radius: 6px;
      border: 1px solid rgba(34,211,238,0.35);
      color: #cffafe;
      background: rgba(34,211,238,0.1);
    }}
    .btn:hover {{ background: rgba(34,211,238,0.2); }}
    .panel {{
      border: 1px solid var(--border);
      background: var(--surface);
      border-radius: 10px;
      padding: 18px 20px;
      margin-bottom: 16px;
    }}
    .panel-title, .subhead {{
      font-family: 'JetBrains Mono', monospace;
      font-size: 11px;
      letter-spacing: 0.16em;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 10px;
    }}
    .score-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 10px; }}
    .score-card {{ background: rgba(255,255,255,0.02); border: 1px solid var(--border); border-radius: 7px; padding: 10px 12px; }}
    .score-head {{ display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace; font-size: 11px; margin-bottom: 6px; }}
    .score-track {{ height: 6px; background: rgba(255,255,255,0.06); border-radius: 99px; overflow: hidden; }}
    .score-fill {{ height: 100%; border-radius: 99px; }}
    .photo-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }}
    .photo-card {{ margin: 0; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; background: #07080B; }}
    .photo-card img {{ width: 100%; height: 150px; object-fit: cover; display: block; }}
    .photo-card figcaption {{ padding: 8px 10px; display: flex; flex-direction: column; gap: 2px; }}
    .photo-title {{ font-size: 12px; color: #f4f4f5; }}
    .photo-meta {{ font-family: 'JetBrains Mono', monospace; font-size: 10px; color: var(--muted); }}
    .narrative-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }}
    .narrative-box {{ background: rgba(255,255,255,0.02); border: 1px solid var(--border); border-radius: 8px; padding: 14px; }}
    .narrative-box p {{ margin: 6px 0 0; font-size: 13.5px; color: #d4d4d8; white-space: pre-line; }}
    .chapter {{ border-left: 2px solid rgba(34,211,238,0.45); padding-left: 14px; margin-bottom: 14px; }}
    .chapter p {{ margin: 0; font-size: 13.5px; color: #d4d4d8; white-space: pre-line; }}
    .finding {{ display: flex; gap: 10px; padding: 10px 0; border-bottom: 1px solid rgba(255,255,255,0.06); }}
    .finding:last-child {{ border-bottom: none; }}
    .badge {{
      flex-shrink: 0;
      height: fit-content;
      font-family: 'JetBrains Mono', monospace;
      font-size: 10px;
      padding: 3px 7px;
      border-radius: 4px;
      background: rgba(34,211,238,0.12);
      border: 1px solid rgba(34,211,238,0.35);
      color: var(--cyan);
    }}
    .finding-title {{ font-weight: 600; color: #fff; font-size: 13.5px; }}
    .finding-detail {{ font-size: 13px; color: #d4d4d8; margin-top: 2px; }}
    .finding-src {{ font-family: 'JetBrains Mono', monospace; font-size: 10px; color: var(--muted); margin-top: 4px; }}
    .stop-header {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; align-items: flex-start; margin-bottom: 14px; }}
    .stop-badges {{ display: flex; flex-wrap: wrap; gap: 6px; }}
    .hold-badge {{
      font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 700; padding: 4px 8px;
      border-radius: 5px; background: rgba(245,158,11,0.16); border: 1px solid rgba(245,158,11,0.5); color: #fcd34d;
    }}
    .clear-badge {{
      font-family: 'JetBrains Mono', monospace; font-size: 10px; font-weight: 700; padding: 4px 8px;
      border-radius: 5px; background: rgba(16,185,129,0.14); border: 1px solid rgba(16,185,129,0.45); color: #6ee7b7;
    }}
    .telemetry-strip {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(100px, 1fr)); gap: 8px;
      background: #07080B; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; margin-bottom: 14px;
    }}
    .telemetry-strip label {{ display: block; font-family: 'JetBrains Mono', monospace; font-size: 9px; color: var(--muted); }}
    .telemetry-strip strong {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #fff; }}
    .two-col {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }}
    .clean-list, .source-list {{ list-style: none; padding: 0; margin: 0; }}
    .clean-list li {{ display: flex; justify-content: space-between; gap: 10px; padding: 5px 0; border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 12.5px; }}
    .clean-list li span {{ color: var(--muted); font-family: 'JetBrains Mono', monospace; font-size: 11px; }}
    .source-list li {{ padding: 6px 0; border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 12.5px; }}
    .source-list a {{ color: var(--cyan); text-decoration: none; font-weight: 500; }}
    .source-list a:hover {{ text-decoration: underline; }}
    .snip {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
    .vision-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 10px; }}
    .vision-card {{ display: flex; gap: 10px; padding: 10px; border: 1px solid var(--border); border-radius: 8px; background: #07080B; }}
    .vision-thumb {{ width: 92px; height: 92px; object-fit: cover; border-radius: 6px; border: 1px solid var(--border); flex-shrink: 0; }}
    .vision-body {{ flex: 1; min-width: 0; }}
    .vision-head {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 5px; }}
    .log-box {{ max-height: 280px; overflow-y: auto; font-family: 'JetBrains Mono', monospace; font-size: 11px; }}
    .log-row {{ display: grid; grid-template-columns: 155px 120px 44px 1fr; gap: 8px; padding: 4px 0; border-bottom: 1px solid rgba(255,255,255,0.04); }}
    .log-ts {{ color: var(--muted); }}
    .log-phase {{ color: var(--cyan); }}
    .log-pct {{ color: var(--emerald); text-align: right; }}
    .log-msg {{ color: #e4e4e7; }}
    .seal-bar {{ font-family: 'JetBrains Mono', monospace; font-size: 11px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 12px; }}
    @media (max-width: 680px) {{
      .log-row {{ grid-template-columns: 1fr; gap: 2px; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div class="eyebrow">AITHERNET // SHADOWBROKER AUTONOMOUS FIELD EXPEDITION REPORT</div>
      <h1>{_esc(headline)}</h1>
      <p class="subtitle">{_esc(subtitle)}</p>
      <div class="meta-bar">
        <span class="chip verdict-chip">{_esc(verdict)}</span>
        <span class="chip">ID: {_esc(exp_id)}</span>
        <span class="chip">AGENT: {_esc(exp.get('agent_persona') or 'Aither')}</span>
        <span class="chip">STOPS: {len(stops)}</span>
        <span class="chip">ENGINE: {_esc(report.get('synthesis_model') or 'deterministic')}</span>
        <span class="chip">COMPLETED: {_esc(exp.get('completed_at') or exp.get('updated_at') or '')}</span>
      </div>
      <div class="actions">
        <a class="btn" href="{api_prefix}/report.md" download="{_esc(exp_id)}-report.md">DOWNLOAD MARKDOWN (.md)</a>
        <a class="btn" href="{api_prefix}/package.zip" download="{_esc(exp_id)}-expedition.zip">DOWNLOAD SEALED PACKAGE (.zip)</a>
        <a class="btn" href="{api_prefix}" target="_blank" rel="noopener noreferrer">RAW TELEMETRY JSON</a>
        <a class="btn" href="/expeditions/{_esc(exp_id)}">OPEN LIVE TRACKER VIEW</a>
      </div>
    </header>

    <section class="panel">
      <div class="panel-title">EXPEDITION SCORECARD</div>
      <div class="score-grid">{score_cards_html}</div>
    </section>

    {audio_block}

    <section class="panel">
      <div class="panel-title">FIELD BRIEFING & HUMAN VS. NATURE ANALYSIS</div>
      <div class="narrative-grid">
        <div class="narrative-box">
          <h3>EXECUTIVE FIELD DISPATCH</h3>
          <p>{_esc(report.get('executive_dispatch') or '')}</p>
        </div>
        <div class="narrative-box">
          <h3>HUMAN ENGINEERING VS. NATURE</h3>
          <p>{_esc(report.get('human_vs_nature') or '')}</p>
        </div>
        <div class="narrative-box">
          <h3>WEATHER & RETURN-PASS JOURNAL</h3>
          <p>{_esc(report.get('weather_story') or '')}</p>
        </div>
      </div>
    </section>

    {photos_html}

    {f"<section class='panel'><div class='panel-title'>FIELD CHAPTERS</div>{chapters_html}</section>" if chapters_html else ""}

    {f"<section class='panel'><div class='panel-title'>KEY VERIFIED FINDINGS</div>{highlights_html}</section>" if highlights_html else ""}

    {stops_html}

    {steer_block}

    {qa_block}

    <section class="panel">
      <div class="panel-title">AGENT CHRONOLOGICAL TELEMETRY LOG ({len(events)} EVENTS)</div>
      <div class="log-box">{log_rows}</div>
    </section>

    <footer class="panel">
      <div class="panel-title">CRYPTOGRAPHIC CUSTODY SEAL (awseal-v1)</div>
      <div class="seal-bar">
        <span>ALG: {_esc(seal.get('alg') or 'ed25519')}</span>
        <span>KEY_ID: {_esc(seal.get('key_id') or 'pending')}</span>
        <span>MERKLE: {_esc(seal.get('merkle_root') or 'pending')}</span>
      </div>
    </footer>
  </div>
</body>
</html>
"""
