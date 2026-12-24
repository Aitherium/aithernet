'use client';

/**
 * ExpeditionsMapLayer.tsx — Live Animated World Agent Expedition Visualizer for MapLibre Globe.
 *
 * Renders active and completed AitherNet / ShadowBroker field expeditions directly on the 3D/2D globe:
 *   1. Great-circle flight paths from Command HQ to every destination stop (dashed glowing arcs).
 *   2. Destination stop beacons (emerald when delivered, amber pulse on Weather Hold -> Return Pass).
 *   3. Live animated explorer agent markers showing current coordinates, agent persona, live progress %,
 *      and current mission phase — click any marker to open its live SSE tracker & field report!
 */

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Layer, Marker, Popup, Source } from 'react-map-gl/maplibre';
import { CloudRain, Compass, ExternalLink, FileCheck2, Navigation, Radio } from 'lucide-react';
import { API_BASE } from '@/lib/api';

const EMPTY_FC: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] };

export const EXPEDITIONS_REFRESH_EVENT = 'aithernet:expeditions:refresh';

export interface ExpeditionSummaryItem {
  expedition_id: string;
  title: string;
  destination_label: string;
  agent_persona: string;
  agent_name: string;
  agent_color: string;
  focus: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  phase: string;
  progress_pct: number;
  created_at: string;
  updated_at: string;
  completed_at?: string;
  has_audio?: boolean;
  weather_hold_count?: number;
  stop_count: number;
  stops_preview: Array<{
    query: string;
    display_name: string;
    lat: number | null;
    lng: number | null;
    country?: string;
    status: string;
    pass_count: number;
    weather_condition?: string;
    weather_hold?: boolean;
    photo_url?: string;
  }>;
  current_position?: {
    lat: number;
    lng: number;
    bearing_deg?: number;
    mode?: string;
    status_label?: string;
  } | null;
  headline?: string;
  field_verdict?: string;
  overall_wonder?: number | null;
}

interface ExpeditionsMapLayerProps {
  visible?: boolean;
  onOpenExpedition?: (expeditionId: string) => void;
}

export default function ExpeditionsMapLayer({
  visible = true,
  onOpenExpedition,
}: ExpeditionsMapLayerProps) {
  const [geojson, setGeojson] = useState<GeoJSON.FeatureCollection>(EMPTY_FC);
  const [expeditions, setExpeditions] = useState<ExpeditionSummaryItem[]>([]);
  const [selected, setSelected] = useState<{
    expedition: ExpeditionSummaryItem;
    lat: number;
    lng: number;
  } | null>(null);

  const hasActive = useMemo(
    () => expeditions.some((e) => e.status === 'queued' || e.status === 'running'),
    [expeditions],
  );

  const fetchAll = useCallback(async () => {
    try {
      const [listRes, gjRes] = await Promise.all([
        fetch(`${API_BASE}/api/expeditions?limit=25`, { cache: 'no-store' }),
        fetch(`${API_BASE}/api/expeditions/geojson`, { cache: 'no-store' }),
      ]);
      if (listRes.ok) {
        const ld = await listRes.json();
        if (Array.isArray(ld?.expeditions)) {
          setExpeditions(ld.expeditions);
        }
      }
      if (gjRes.ok) {
        const gj = await gjRes.json();
        if (gj?.type === 'FeatureCollection') {
          setGeojson(gj);
        }
      }
    } catch {
      // non-fatal poll failure
    }
  }, []);

  useEffect(() => {
    if (!visible) return;
    void fetchAll();
    const ms = hasActive ? 3000 : 25000;
    const id = window.setInterval(() => void fetchAll(), ms);
    const onRefresh = () => void fetchAll();
    window.addEventListener(EXPEDITIONS_REFRESH_EVENT, onRefresh);
    return () => {
      window.clearInterval(id);
      window.removeEventListener(EXPEDITIONS_REFRESH_EVENT, onRefresh);
    };
  }, [visible, hasActive, fetchAll]);

  const routeFeatures = useMemo<GeoJSON.FeatureCollection>(() => {
    const feats = (geojson.features || []).filter(
      (f) => f.properties?.kind === 'expedition_route',
    );
    return { type: 'FeatureCollection', features: feats };
  }, [geojson]);

  if (!visible) return null;

  return (
    <>
      <Source id="aithernet-expedition-routes" type="geojson" data={routeFeatures}>
        <Layer
          id="aithernet-expedition-routes-glow"
          type="line"
          paint={{
            'line-color': ['coalesce', ['get', 'color'], '#22d3ee'],
            'line-width': 4,
            'line-opacity': 0.22,
            'line-blur': 2,
          }}
        />
        <Layer
          id="aithernet-expedition-routes-line"
          type="line"
          paint={{
            'line-color': ['coalesce', ['get', 'color'], '#22d3ee'],
            'line-width': 1.8,
            'line-opacity': 0.85,
            'line-dasharray': [2.5, 2],
          }}
        />
      </Source>

      {/* Stop Beacons & Live Moving Explorer Agent Markers */}
      {expeditions.slice(0, 18).map((exp) => {
        const isLive = exp.status === 'running' || exp.status === 'queued';
        const color = exp.agent_color || '#22d3ee';
        const pos = exp.current_position;
        const firstStop = exp.stops_preview.find((s) => s.lat != null && s.lng != null);

        return (
          <React.Fragment key={exp.expedition_id}>
            {/* Destination Stop Pins */}
            {exp.stops_preview.map((st, idx) => {
              if (st.lat == null || st.lng == null) return null;
              return (
                <Marker
                  key={`${exp.expedition_id}-stop-${idx}`}
                  longitude={st.lng}
                  latitude={st.lat}
                  anchor="center"
                  onClick={(ev) => {
                    ev.originalEvent.stopPropagation();
                    setSelected({ expedition: exp, lat: st.lat as number, lng: st.lng as number });
                  }}
                >
                  <button
                    type="button"
                    title={`${exp.title} — ${st.display_name}`}
                    className="group relative flex items-center justify-center cursor-pointer"
                  >
                    {isLive && (
                      <span
                        className="absolute inline-flex h-8 w-8 rounded-full opacity-45 animate-ping"
                        style={{ backgroundColor: st.weather_hold ? '#f59e0b' : color }}
                      />
                    )}
                    <span
                      className="relative flex h-6 w-6 items-center justify-center rounded-full border bg-[#07080B]/92 shadow-[0_0_12px_rgba(34,211,238,0.45)] transition-transform group-hover:scale-115"
                      style={{
                        borderColor: st.weather_hold ? '#f59e0b' : exp.status === 'completed' ? '#10b981' : color,
                      }}
                    >
                      {st.weather_hold ? (
                        <CloudRain className="w-3 h-3 text-amber-400" />
                      ) : exp.status === 'completed' ? (
                        <FileCheck2 className="w-3 h-3 text-emerald-400" />
                      ) : (
                        <Compass className="w-3 h-3" style={{ color }} />
                      )}
                    </span>
                    <span className="pointer-events-none absolute top-7 left-1/2 -translate-x-1/2 whitespace-nowrap rounded border border-white/15 bg-[#07080B]/92 px-1.5 py-0.5 font-mono text-[9px] text-zinc-100 shadow-lg">
                      {st.display_name.split(',')[0].slice(0, 22)}
                      {isLive ? ` · ${exp.progress_pct}%` : ''}
                    </span>
                  </button>
                </Marker>
              );
            })}

            {/* Moving Live Agent Beacon during active flight/recon */}
            {isLive && pos && typeof pos.lat === 'number' && typeof pos.lng === 'number' && (
              <Marker
                longitude={pos.lng}
                latitude={pos.lat}
                anchor="center"
                onClick={(ev) => {
                  ev.originalEvent.stopPropagation();
                  setSelected({
                    expedition: exp,
                    lat: pos.lat,
                    lng: pos.lng,
                  });
                }}
              >
                <div className="relative flex items-center gap-1.5 rounded-full border border-cyan-400/80 bg-[#07080B]/95 px-2 py-0.5 shadow-[0_0_18px_rgba(34,211,238,0.55)] cursor-pointer">
                  <Navigation
                    className="w-3 h-3 text-cyan-300 shrink-0"
                    style={{
                      transform: `rotate(${Math.round(pos.bearing_deg || 0)}deg)`,
                    }}
                  />
                  <span className="font-mono text-[9px] font-bold tracking-wider text-cyan-200 uppercase whitespace-nowrap">
                    {exp.agent_name} · {exp.progress_pct}%
                  </span>
                </div>
              </Marker>
            )}

            {/* If active but geocoding hasn't resolved stops yet, show origin beacon */}
            {isLive && !firstStop && pos && (
              <Marker longitude={pos.lng} latitude={pos.lat} anchor="center">
                <span className="inline-flex h-4 w-4 rounded-full bg-cyan-400/75 animate-pulse border border-white" />
              </Marker>
            )}
          </React.Fragment>
        );
      })}

      {selected && (
        <Popup
          longitude={selected.lng}
          latitude={selected.lat}
          anchor="bottom"
          offset={16}
          closeOnClick={false}
          onClose={() => setSelected(null)}
          className="obsidian-expedition-popup"
        >
          <div className="min-w-[230px] max-w-[280px] rounded border border-cyan-500/35 bg-[#0C0E13] p-2.5 text-zinc-100 shadow-2xl">
            <div className="flex items-center justify-between gap-2 mb-1">
              <span className="inline-flex items-center gap-1 font-mono text-[9px] font-bold uppercase tracking-wider text-cyan-300">
                <Radio className="w-3 h-3" />
                {selected.expedition.agent_name} · {selected.expedition.status.toUpperCase()}
              </span>
              <span className="font-mono text-[10px] font-bold text-emerald-300">
                {selected.expedition.progress_pct}%
              </span>
            </div>
            <div className="text-xs font-semibold text-white leading-snug">
              {selected.expedition.headline || selected.expedition.title}
            </div>
            {selected.expedition.current_position?.status_label && (
              <div className="mt-1 font-mono text-[10px] text-zinc-400">
                {selected.expedition.current_position.status_label}
              </div>
            )}
            <div className="mt-2 h-1.5 w-full rounded-full bg-white/10 overflow-hidden">
              <div
                className="h-full rounded-full bg-cyan-400 transition-all duration-300"
                style={{ width: `${selected.expedition.progress_pct}%` }}
              />
            </div>
            <div className="mt-2.5 flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => {
                  const eid = selected.expedition.expedition_id;
                  setSelected(null);
                  onOpenExpedition?.(eid);
                }}
                className="flex-1 inline-flex items-center justify-center gap-1 rounded border border-cyan-400/50 bg-cyan-500/15 px-2 py-1 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
              >
                <Compass className="w-3 h-3" />
                {selected.expedition.status === 'completed' ? 'Open Report' : 'Watch Live'}
              </button>
              <a
                href={`/expeditions/${encodeURIComponent(selected.expedition.expedition_id)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center justify-center rounded border border-white/15 bg-white/5 p-1 text-zinc-300 hover:text-white"
                title="Open standalone expedition page"
              >
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            </div>
          </div>
        </Popup>
      )}
    </>
  );
}
