'use client';

/**
 * ExpeditionsMapLayer.tsx — Live SSE-Driven 30fps World Agent Expedition Visualizer for MapLibre Globe.
 *
 * Renders active and completed AitherNet / ShadowBroker field expeditions directly on the 3D/2D globe:
 *   1. Great-circle flight paths from Command HQ to every destination stop (dashed glowing arcs).
 *   2. Direct SSE `/api/expeditions/{id}/stream` subscriptions for active missions with 30fps
 *      spherical great-circle interpolation of moving explorer beacons.
 *   3. Expanding radar / sub-agent fan-out pulse rings around active stops showing parallel
 *      sub-scouts (Weather, Sensors, Landmarks, Vision) working simultaneously.
 *   4. 1-click "Follow Agent (3D)" camera-lock button enabling 3D terrain (`terrain3D`) and
 *      smoothly gliding the MapLibre camera along with the active agent or embodied walker.
 *   5. Live DarkMatter 3D embodiment (`dm:pose`) walked breadcrumb trail & live agent marker,
 *      plus "Inhabit Agent in 3D (DarkMatter)" & "Live 3D Body Cam (PiP)" actions in popups.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Layer, Marker, Popup, Source, type MapRef } from 'react-map-gl/maplibre';
import {
  Camera,
  Check,
  CloudRain,
  Compass,
  ExternalLink,
  Eye,
  FileCheck2,
  Footprints,
  Landmark,
  Link2,
  Navigation,
  Radar,
  Radio,
  Sparkles,
  Users,
  Video,
  X,
} from 'lucide-react';
import { API_BASE } from '@/lib/api';
import {
  buildExpeditionDarkMatterUrl,
  DARKMATTER_CORE_ORIGIN,
  dispatchOpenExpeditionPip,
  EXPEDITION_DM_POSE_EVENT,
  EXPEDITION_FOLLOW_EVENT,
  extractWalkedPose,
  normalizeExpeditionTwin,
  type DarkMatterHolidayEvent,
  type ExpeditionDarkMatterTarget,
  type ExpeditionWalkedPose,
  type MultiplayerRoomSummary,
} from '@/lib/expeditionDarkMatter';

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
  status: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted' | 'cancelled';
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

interface SubAgentEntry {
  status: string;
  summary?: string;
}

type SubAgentMap = Record<string, SubAgentEntry>;

interface FlightTrackState {
  fromLat: number;
  fromLng: number;
  toLat: number;
  toLng: number;
  startMs: number;
  durationMs: number;
  bearingDeg: number;
  mode?: string;
  statusLabel?: string;
  phase?: string;
  progressPct?: number;
}

interface InterpolatedAgentPos {
  lat: number;
  lng: number;
  bearingDeg: number;
  mode?: string;
  statusLabel?: string;
  phase?: string;
  progressPct?: number;
}

const DEG2RAD = Math.PI / 180;
const RAD2DEG = 180 / Math.PI;

/** Spherical great-circle interpolation between two WGS84 coordinates. */
function slerpLatLng(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number,
  t: number,
): { lat: number; lng: number } {
  const clamped = Math.max(0, Math.min(1, t));
  if (clamped <= 0) return { lat: lat1, lng: lng1 };
  if (clamped >= 1) return { lat: lat2, lng: lng2 };

  const phi1 = lat1 * DEG2RAD;
  const lam1 = lng1 * DEG2RAD;
  const phi2 = lat2 * DEG2RAD;
  const lam2 = lng2 * DEG2RAD;

  const x1 = Math.cos(phi1) * Math.cos(lam1);
  const y1 = Math.cos(phi1) * Math.sin(lam1);
  const z1 = Math.sin(phi1);

  const x2 = Math.cos(phi2) * Math.cos(lam2);
  const y2 = Math.cos(phi2) * Math.sin(lam2);
  const z2 = Math.sin(phi2);

  const dot = Math.max(-1, Math.min(1, x1 * x2 + y1 * y2 + z1 * z2));
  const omega = Math.acos(dot);
  if (omega < 1e-6) {
    return {
      lat: lat1 + (lat2 - lat1) * clamped,
      lng: lng1 + (lng2 - lng1) * clamped,
    };
  }
  const sinO = Math.sin(omega);
  const a = Math.sin((1 - clamped) * omega) / sinO;
  const b = Math.sin(clamped * omega) / sinO;

  const x = a * x1 + b * x2;
  const y = a * y1 + b * y2;
  const z = a * z1 + b * z2;

  return {
    lat: Math.atan2(z, Math.hypot(x, y)) * RAD2DEG,
    lng: Math.atan2(y, x) * RAD2DEG,
  };
}

function computeBearingDeg(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const phi1 = lat1 * DEG2RAD;
  const phi2 = lat2 * DEG2RAD;
  const dLam = (lng2 - lng1) * DEG2RAD;
  const y = Math.sin(dLam) * Math.cos(phi2);
  const x = Math.cos(phi1) * Math.sin(phi2) - Math.sin(phi1) * Math.cos(phi2) * Math.cos(dLam);
  return (Math.atan2(y, x) * RAD2DEG + 360) % 360;
}

function approxMeters(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const dLat = (lat2 - lat1) * 111_320;
  const dLng = (lng2 - lng1) * 111_320 * Math.cos(((lat1 + lat2) * 0.5) * DEG2RAD);
  return Math.hypot(dLat, dLng);
}

/** Infer default sub-scout states from mission phase if explicit `sub_agent_status` hasn't arrived. */
function resolveSubScouts(exp: ExpeditionSummaryItem, live?: SubAgentMap): SubAgentMap {
  if (live && Object.keys(live).length > 0) return live;
  const phase = exp.phase || '';
  const pct = exp.progress_pct || 0;
  const weatherDone = pct >= 38;
  const sensorsDone = pct >= 55;
  const landmarksDone = pct >= 70;
  const visionDone = pct >= 78;
  return {
    weather: {
      status:
        phase === 'weather_hold'
          ? 'hold'
          : phase === 'weather_recon'
            ? 'active'
            : weatherDone
              ? 'done'
              : 'pending',
    },
    sensors: {
      status: phase === 'shadowbroker_sensors' ? 'active' : sensorsDone ? 'done' : 'pending',
    },
    landmarks: {
      status: phase === 'ground_recon' ? 'active' : landmarksDone ? 'done' : 'pending',
    },
    vision: {
      status:
        phase === 'vision' || phase === 'ground_recon'
          ? 'active'
          : visionDone
            ? 'done'
            : 'pending',
    },
  };
}

const SUB_SCOUT_META = [
  { key: 'weather', label: 'Weather', icon: CloudRain, angleDeg: -135 },
  { key: 'sensors', label: 'Sensors', icon: Radar, angleDeg: -45 },
  { key: 'landmarks', label: 'Landmarks', icon: Landmark, angleDeg: 135 },
  { key: 'vision', label: 'Vision', icon: Eye, angleDeg: 45 },
] as const;

interface ExpeditionsMapLayerProps {
  visible?: boolean;
  mapRef?: React.RefObject<MapRef | null>;
  terrain3D?: boolean;
  onEnableTerrain3D?: () => void;
  onOpenExpedition?: (expeditionId: string) => void;
  onOpenDarkMatterPip?: (target: ExpeditionDarkMatterTarget) => void;
}

export default function ExpeditionsMapLayer({
  visible = true,
  mapRef,
  terrain3D,
  onEnableTerrain3D,
  onOpenExpedition,
  onOpenDarkMatterPip,
}: ExpeditionsMapLayerProps) {
  const [geojson, setGeojson] = useState<GeoJSON.FeatureCollection>(EMPTY_FC);
  const [expeditions, setExpeditions] = useState<ExpeditionSummaryItem[]>([]);
  const [selected, setSelected] = useState<{
    expedition: ExpeditionSummaryItem;
    lat: number;
    lng: number;
    label: string;
  } | null>(null);
  const [mpRooms, setMpRooms] = useState<MultiplayerRoomSummary[]>([]);
  const [selectedRoom, setSelectedRoom] = useState<MultiplayerRoomSummary | null>(null);
  const [copiedRoomId, setCopiedRoomId] = useState<string>('');

  // 30fps smoothly interpolated positions per active expedition
  const tracksRef = useRef<Record<string, FlightTrackState>>({});
  const [livePositions, setLivePositions] = useState<Record<string, InterpolatedAgentPos>>({});
  const [subAgentsByExp, setSubAgentsByExp] = useState<Record<string, SubAgentMap>>({});

  // 1-click "Follow Agent (3D)" camera-lock state
  const [followingExpId, setFollowingExpId] = useState<string | null>(null);
  const lastCameraFollowMsRef = useRef<number>(0);

  // DarkMatter 3D embodiment walked breadcrumb trail & live walker marker
  const [walkedPose, setWalkedPose] = useState<ExpeditionWalkedPose | null>(null);
  const [walkedTrail, setWalkedTrail] = useState<Array<[number, number]>>([]);

  // Animated radar phase tick for active stops
  const [radarTick, setRadarTick] = useState(0);

  const activeExpeditions = useMemo(
    () => expeditions.filter((e) => e.status === 'queued' || e.status === 'running'),
    [expeditions],
  );
  const activeKey = useMemo(
    () =>
      activeExpeditions
        .map((e) => e.expedition_id)
        .sort()
        .join(','),
    [activeExpeditions],
  );
  const hasActive = activeExpeditions.length > 0;

  const pushTargetPosition = useCallback(
    (
      expId: string,
      next: {
        lat: number;
        lng: number;
        bearingDeg?: number;
        mode?: string;
        statusLabel?: string;
        phase?: string;
        progressPct?: number;
      },
    ) => {
      const now = performance.now();
      const prevTrack = tracksRef.current[expId];
      let curLat = next.lat;
      let curLng = next.lng;
      if (prevTrack) {
        const elapsed = now - prevTrack.startMs;
        const frac = prevTrack.durationMs > 0 ? Math.min(1, elapsed / prevTrack.durationMs) : 1;
        const cur = slerpLatLng(
          prevTrack.fromLat,
          prevTrack.fromLng,
          prevTrack.toLat,
          prevTrack.toLng,
          frac,
        );
        curLat = cur.lat;
        curLng = cur.lng;
      }
      const dist = approxMeters(curLat, curLng, next.lat, next.lng);
      const computedBearing =
        typeof next.bearingDeg === 'number' && Number.isFinite(next.bearingDeg)
          ? next.bearingDeg
          : dist > 10
            ? computeBearingDeg(curLat, curLng, next.lat, next.lng)
            : prevTrack?.bearingDeg ?? 0;

      // Smooth interpolation window tuned to 12-step transit SSE cadence (~950ms)
      const durationMs = dist < 5 ? 120 : 950;
      tracksRef.current[expId] = {
        fromLat: curLat,
        fromLng: curLng,
        toLat: next.lat,
        toLng: next.lng,
        startMs: now,
        durationMs,
        bearingDeg: computedBearing,
        mode: next.mode ?? prevTrack?.mode,
        statusLabel: next.statusLabel ?? prevTrack?.statusLabel,
        phase: next.phase ?? prevTrack?.phase,
        progressPct:
          typeof next.progressPct === 'number' ? next.progressPct : prevTrack?.progressPct,
      };
    },
    [],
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
          const list = ld.expeditions as ExpeditionSummaryItem[];
          setExpeditions(list);
          for (const exp of list) {
            if (
              (exp.status === 'running' || exp.status === 'queued') &&
              exp.current_position &&
              typeof exp.current_position.lat === 'number' &&
              typeof exp.current_position.lng === 'number'
            ) {
              pushTargetPosition(exp.expedition_id, {
                lat: exp.current_position.lat,
                lng: exp.current_position.lng,
                bearingDeg: exp.current_position.bearing_deg,
                mode: exp.current_position.mode,
                statusLabel: exp.current_position.status_label,
                phase: exp.phase,
                progressPct: exp.progress_pct,
              });
            }
          }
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
  }, [pushTargetPosition]);

  // GeoJSON + summary sync polling (slower when SSE is streaming active flights)
  useEffect(() => {
    if (!visible) return;
    void fetchAll();
    const ms = hasActive ? 6000 : 25000;
    const id = window.setInterval(() => void fetchAll(), ms);
    const onRefresh = () => void fetchAll();
    window.addEventListener(EXPEDITIONS_REFRESH_EVENT, onRefresh);
    return () => {
      window.clearInterval(id);
      window.removeEventListener(EXPEDITIONS_REFRESH_EVENT, onRefresh);
    };
  }, [visible, hasActive, fetchAll]);

  // Live Multiplayer Crowd Beacons polling (/api/multiplayer-rooms every 10s)
  useEffect(() => {
    if (!visible) return;
    let cancelled = false;
    const pollRooms = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/multiplayer-rooms`, { cache: 'no-store' });
        if (!res.ok || cancelled) return;
        const data = await res.json();
        if (!cancelled && Array.isArray(data?.rooms)) {
          setMpRooms(
            (data.rooms as MultiplayerRoomSummary[]).filter(
              (r) =>
                r &&
                typeof r.lat === 'number' &&
                Number.isFinite(r.lat) &&
                typeof r.lng === 'number' &&
                Number.isFinite(r.lng) &&
                Number(r.player_count || 0) > 0,
            ),
          );
        }
      } catch {
        // non-fatal poll failure
      }
    };
    void pollRooms();
    const id = window.setInterval(() => void pollRooms(), 10_000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [visible]);

  // Direct SSE subscription to `/api/expeditions/{id}/stream` for every active expedition!
  useEffect(() => {
    if (!visible || !activeKey) return;
    const ids = activeKey.split(',').filter(Boolean).slice(0, 4);
    const sources: EventSource[] = [];

    for (const eid of ids) {
      const es = new EventSource(`${API_BASE}/api/expeditions/${encodeURIComponent(eid)}/stream`);
      const handleEvent = (rawEv: MessageEvent) => {
        try {
          const payload = JSON.parse(rawEv.data) as {
            event_type?: string;
            phase?: string;
            progress_pct?: number;
            status?: string;
            message?: string;
            position?: {
              lat?: number;
              lng?: number;
              bearing_deg?: number;
              mode?: string;
              status_label?: string;
            };
            detail?: {
              position?: {
                lat?: number;
                lng?: number;
                bearing_deg?: number;
                mode?: string;
                status_label?: string;
              };
              sub_agents?: SubAgentMap;
              lat?: number;
              lng?: number;
              bearing_deg?: number;
            };
          };
          if (!payload) return;

          const pos = payload.position || payload.detail?.position;
          const lat = pos?.lat ?? payload.detail?.lat;
          const lng = pos?.lng ?? payload.detail?.lng;
          if (typeof lat === 'number' && typeof lng === 'number') {
            pushTargetPosition(eid, {
              lat,
              lng,
              bearingDeg: pos?.bearing_deg ?? payload.detail?.bearing_deg,
              mode: pos?.mode,
              statusLabel: pos?.status_label || payload.message,
              phase: payload.phase,
              progressPct: payload.progress_pct,
            });
          }

          if (payload.detail?.sub_agents && typeof payload.detail.sub_agents === 'object') {
            setSubAgentsByExp((prev) => ({
              ...prev,
              [eid]: {
                ...(prev[eid] || {}),
                ...payload.detail!.sub_agents,
              },
            }));
          }

          // Update summary progress/phase immediately for snappy labels
          if (typeof payload.progress_pct === 'number' || payload.phase || payload.status) {
            setExpeditions((prev) =>
              prev.map((item) =>
                item.expedition_id === eid
                  ? {
                      ...item,
                      status:
                        (payload.status as ExpeditionSummaryItem['status']) || item.status,
                      phase: payload.phase || item.phase,
                      progress_pct:
                        typeof payload.progress_pct === 'number'
                          ? payload.progress_pct
                          : item.progress_pct,
                    }
                  : item,
              ),
            );
          }

          if (
            payload.event_type &&
            ['discovery', 'weather_hold', 'phase_completed', 'report_ready', 'cancelled', 'error'].includes(
              payload.event_type,
            )
          ) {
            void fetchAll();
          }
        } catch {
          // ignore malformed SSE chunk
        }
      };

      const names = [
        'queued',
        'phase_started',
        'agent_position',
        'sub_agent_status',
        'weather_hold',
        'return_pass',
        'discovery',
        'phase_completed',
        'steered',
        'cancelled',
        'report_ready',
        'error',
        'step',
      ];
      for (const name of names) {
        es.addEventListener(name, handleEvent as EventListener);
      }
      es.addEventListener('done', () => {
        void fetchAll();
        es.close();
      });
      sources.push(es);
    }

    return () => {
      for (const es of sources) {
        es.close();
      }
    };
  }, [visible, activeKey, pushTargetPosition, fetchAll]);

  // 30fps requestAnimationFrame interpolation loop for smooth great-circle flight
  useEffect(() => {
    if (!visible || !hasActive) return;
    let rafId = 0;
    let lastFrameMs = 0;
    let lastRadarMs = 0;

    const tick = (now: number) => {
      if (now - lastFrameMs >= 33) {
        lastFrameMs = now;
        const tracks = tracksRef.current;
        const nextPositions: Record<string, InterpolatedAgentPos> = {};
        let hasAny = false;
        for (const [eid, tr] of Object.entries(tracks)) {
          const rawT = tr.durationMs > 0 ? Math.min(1, Math.max(0, (now - tr.startMs) / tr.durationMs)) : 1;
          // Smooth quadratic ease-out blend
          const easedT = rawT < 1 ? 1 - (1 - rawT) * (1 - rawT) : 1;
          const pt = slerpLatLng(tr.fromLat, tr.fromLng, tr.toLat, tr.toLng, easedT);
          nextPositions[eid] = {
            lat: pt.lat,
            lng: pt.lng,
            bearingDeg: tr.bearingDeg,
            mode: tr.mode,
            statusLabel: tr.statusLabel,
            phase: tr.phase,
            progressPct: tr.progressPct,
          };
          hasAny = true;
        }
        if (hasAny) {
          setLivePositions(nextPositions);
        }
        if (now - lastRadarMs >= 90) {
          lastRadarMs = now;
          setRadarTick((t) => (t + 1) % 36);
        }
      }
      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [visible, hasActive]);

  // Listen for DarkMatter 3D embodiment walked coordinates (`dm:pose`) from PiP or full-screen child tab
  useEffect(() => {
    if (!visible) return;

    const applyWalkPose = (pose: ExpeditionWalkedPose) => {
      setWalkedPose(pose);
      setWalkedTrail((prev) => {
        if (prev.length > 0) {
          const last = prev[prev.length - 1];
          const moved = approxMeters(last[1], last[0], pose.lat, pose.lng);
          if (moved < 1.5) return prev;
          // If user teleported to a new city (> 25km jump), reset breadcrumb trail cleanly
          if (moved > 25_000) {
            return [[pose.lng, pose.lat]];
          }
        }
        const next: Array<[number, number]> = [...prev, [pose.lng, pose.lat]];
        return next.length > 500 ? next.slice(next.length - 500) : next;
      });
    };

    const onCustomPose = (ev: Event) => {
      const detail = (ev as CustomEvent<ExpeditionWalkedPose>).detail;
      if (detail && Number.isFinite(detail.lat) && Number.isFinite(detail.lng)) {
        applyWalkPose(detail);
      }
    };

    const onWindowMessage = (ev: MessageEvent) => {
      if (ev.origin !== DARKMATTER_CORE_ORIGIN) return;
      if (!ev.data || typeof ev.data !== 'object') return;
      const obj = ev.data as Record<string, unknown>;
      if (obj.type !== 'dm:pose') return;
      const pose = extractWalkedPose(obj);
      if (pose) applyWalkPose(pose);
    };

    const onFollowRequest = (ev: Event) => {
      const detail = (ev as CustomEvent<{ expeditionId: string | null }>).detail;
      if (!detail) return;
      setFollowingExpId(detail.expeditionId);
      if (detail.expeditionId) {
        onEnableTerrain3D?.();
      }
    };

    window.addEventListener(EXPEDITION_DM_POSE_EVENT, onCustomPose);
    window.addEventListener('message', onWindowMessage);
    window.addEventListener(EXPEDITION_FOLLOW_EVENT, onFollowRequest);
    return () => {
      window.removeEventListener(EXPEDITION_DM_POSE_EVENT, onCustomPose);
      window.removeEventListener('message', onWindowMessage);
      window.removeEventListener(EXPEDITION_FOLLOW_EVENT, onFollowRequest);
    };
  }, [visible, onEnableTerrain3D]);

  const engageFollow3D = useCallback(
    (expId: string) => {
      setFollowingExpId(expId);
      onEnableTerrain3D?.();
      lastCameraFollowMsRef.current = 0;
    },
    [onEnableTerrain3D],
  );

  // Smoothly fly/glide MapLibre 3D camera along with the followed active agent (or embodied walker)
  useEffect(() => {
    if (!visible || !followingExpId) return;
    const map = mapRef?.current?.getMap?.();
    if (!map) return;

    let targetLat: number | null = null;
    let targetLng: number | null = null;
    let targetBearing = 0;
    let targetZoom = 7.8;

    // Prefer live walked DarkMatter pose if user is embodying this expedition
    if (
      walkedPose &&
      Date.now() - walkedPose.ts < 8000 &&
      (!walkedPose.expeditionId || walkedPose.expeditionId === followingExpId || followingExpId === '__walker__')
    ) {
      targetLat = walkedPose.lat;
      targetLng = walkedPose.lng;
      targetBearing = walkedPose.heading;
      targetZoom = 16;
    } else {
      const livePos = livePositions[followingExpId];
      const exp = expeditions.find((e) => e.expedition_id === followingExpId);
      if (livePos) {
        targetLat = livePos.lat;
        targetLng = livePos.lng;
        targetBearing = livePos.bearingDeg;
        targetZoom = livePos.mode === 'transit' ? 5.8 : 10.5;
      } else if (exp?.current_position) {
        targetLat = exp.current_position.lat;
        targetLng = exp.current_position.lng;
        targetBearing = exp.current_position.bearing_deg || 0;
        targetZoom = 8.5;
      } else if (exp?.stops_preview[0]?.lat != null && exp.stops_preview[0]?.lng != null) {
        targetLat = exp.stops_preview[0].lat;
        targetLng = exp.stops_preview[0].lng;
        targetZoom = 11;
      }
    }

    if (targetLat == null || targetLng == null) return;
    const now = performance.now();
    if (now - lastCameraFollowMsRef.current < 420) return;
    lastCameraFollowMsRef.current = now;

    try {
      const curZoom = map.getZoom();
      map.easeTo({
        center: [targetLng, targetLat],
        zoom: Math.max(curZoom, targetZoom),
        pitch: terrain3D ? 58 : 52,
        bearing: Number.isFinite(targetBearing) ? targetBearing : map.getBearing(),
        duration: 520,
        essential: true,
      });
    } catch {
      /* fail-soft on headless maps */
    }
  }, [visible, followingExpId, livePositions, walkedPose, expeditions, mapRef, terrain3D]);

  const routeFeatures = useMemo<GeoJSON.FeatureCollection>(() => {
    const feats = (geojson.features || []).filter(
      (f) => f.properties?.kind === 'expedition_route',
    );
    return { type: 'FeatureCollection', features: feats };
  }, [geojson]);

  // Expanding GeoJSON radar ring around active stops
  const activeRadarGeoJSON = useMemo<GeoJSON.FeatureCollection>(() => {
    const features: GeoJSON.Feature[] = [];
    for (const exp of activeExpeditions) {
      for (const st of exp.stops_preview) {
        if (st.lat == null || st.lng == null) continue;
        features.push({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [st.lng, st.lat] },
          properties: {
            color: st.weather_hold ? '#f59e0b' : exp.agent_color || '#22d3ee',
          },
        });
      }
    }
    return { type: 'FeatureCollection', features };
  }, [activeExpeditions]);

  // DarkMatter 3D walked breadcrumb trail GeoJSON
  const walkedTrailGeoJSON = useMemo<GeoJSON.FeatureCollection>(() => {
    if (walkedTrail.length < 2) return EMPTY_FC;
    return {
      type: 'FeatureCollection',
      features: [
        {
          type: 'Feature',
          geometry: {
            type: 'LineString',
            coordinates: walkedTrail,
          },
          properties: {
            twin: walkedPose?.twin || 'aither',
          },
        },
      ],
    };
  }, [walkedTrail, walkedPose?.twin]);

  const openPip = useCallback(
    (target: ExpeditionDarkMatterTarget) => {
      if (onOpenDarkMatterPip) {
        onOpenDarkMatterPip(target);
      } else {
        dispatchOpenExpeditionPip(target);
      }
    },
    [onOpenDarkMatterPip],
  );

  const followedExpedition = useMemo(
    () => (followingExpId ? expeditions.find((e) => e.expedition_id === followingExpId) || null : null),
    [followingExpId, expeditions],
  );

  if (!visible) return null;

  const radarPhase = (radarTick % 36) / 36;
  const radarRadius1 = 10 + radarPhase * 34;
  const radarOpacity1 = Math.max(0.05, 0.55 * (1 - radarPhase));
  const radarPhase2 = ((radarTick + 18) % 36) / 36;
  const radarRadius2 = 10 + radarPhase2 * 34;
  const radarOpacity2 = Math.max(0.05, 0.55 * (1 - radarPhase2));

  const primaryActive = activeExpeditions[0] || null;

  return (
    <>
      {/* Great-circle Expedition Flight Routes */}
      <Source id="aithernet-expedition-routes" type="geojson" data={routeFeatures}>
        <Layer
          id="aithernet-expedition-routes-glow"
          type="line"
          paint={{
            'line-color': ['coalesce', ['get', 'color'], '#22d3ee'],
            'line-width': 4,
            'line-opacity': 0.24,
            'line-blur': 2,
          }}
        />
        <Layer
          id="aithernet-expedition-routes-line"
          type="line"
          paint={{
            'line-color': ['coalesce', ['get', 'color'], '#22d3ee'],
            'line-width': 1.8,
            'line-opacity': 0.88,
            'line-dasharray': [2.5, 2],
          }}
        />
      </Source>

      {/* Expanding Radar Scan Rings on Active Stops */}
      <Source id="aithernet-expedition-radar" type="geojson" data={activeRadarGeoJSON}>
        <Layer
          id="aithernet-expedition-radar-ring-1"
          type="circle"
          paint={{
            'circle-radius': radarRadius1,
            'circle-color': 'transparent',
            'circle-stroke-width': 1.8,
            'circle-stroke-color': ['coalesce', ['get', 'color'], '#22d3ee'],
            'circle-stroke-opacity': radarOpacity1,
          }}
        />
        <Layer
          id="aithernet-expedition-radar-ring-2"
          type="circle"
          paint={{
            'circle-radius': radarRadius2,
            'circle-color': 'transparent',
            'circle-stroke-width': 1.4,
            'circle-stroke-color': ['coalesce', ['get', 'color'], '#22d3ee'],
            'circle-stroke-opacity': radarOpacity2,
          }}
        />
      </Source>

      {/* DarkMatter 3D Embodiment Walked Breadcrumb Trail */}
      <Source id="aithernet-expedition-walk-trail" type="geojson" data={walkedTrailGeoJSON}>
        <Layer
          id="aithernet-expedition-walk-trail-glow"
          type="line"
          paint={{
            'line-color': '#10b981',
            'line-width': 7,
            'line-opacity': 0.32,
            'line-blur': 3,
          }}
        />
        <Layer
          id="aithernet-expedition-walk-trail-line"
          type="line"
          paint={{
            'line-color': '#34d399',
            'line-width': 2.6,
            'line-opacity': 0.95,
          }}
        />
      </Source>

      {/* Live Embodied 3D Walker Marker (from DarkMatter `dm:pose`) */}
      {walkedPose && (
        <Marker longitude={walkedPose.lng} latitude={walkedPose.lat} anchor="center">
          <div
            data-testid="expedition-dm-walker-marker"
            className="relative flex items-center gap-1.5 rounded-full border border-emerald-400 bg-[#07080B]/95 px-2.5 py-1 shadow-[0_0_22px_rgba(16,185,129,0.7)]"
          >
            <span className="absolute -inset-2 rounded-full border border-emerald-400/50 animate-ping pointer-events-none" />
            <Navigation
              className="w-3.5 h-3.5 text-emerald-300 shrink-0"
              style={{ transform: `rotate(${Math.round(walkedPose.heading)}deg)` }}
            />
            <span className="font-mono text-[9px] font-bold tracking-wider uppercase text-emerald-200 whitespace-nowrap">
              3D WALK · {walkedPose.twin}
              {walkedPose.chunkX != null && walkedPose.chunkZ != null
                ? ` · C(${walkedPose.chunkX},${walkedPose.chunkZ})`
                : ''}
            </span>
          </div>
        </Marker>
      )}

      {/* Stop Beacons, Sub-Agent Fan-Out Rings & 30fps Moving Explorer Markers */}
      {expeditions.slice(0, 18).map((exp) => {
        const isLive = exp.status === 'running' || exp.status === 'queued';
        const color = exp.agent_color || '#22d3ee';
        const interp = livePositions[exp.expedition_id];
        const pos = interp
          ? {
              lat: interp.lat,
              lng: interp.lng,
              bearing_deg: interp.bearingDeg,
              mode: interp.mode,
              status_label: interp.statusLabel,
            }
          : exp.current_position;
        const firstStop = exp.stops_preview.find((s) => s.lat != null && s.lng != null);
        const subScouts = isLive ? resolveSubScouts(exp, subAgentsByExp[exp.expedition_id]) : null;

        return (
          <React.Fragment key={exp.expedition_id}>
            {/* Destination Stop Pins + Parallel Sub-Scout Fan-Out Chips */}
            {exp.stops_preview.map((st, idx) => {
              if (st.lat == null || st.lng == null) return null;
              const isActiveStop = isLive && (st.status === 'running' || idx === 0);
              return (
                <Marker
                  key={`${exp.expedition_id}-stop-${idx}`}
                  longitude={st.lng}
                  latitude={st.lat}
                  anchor="center"
                  onClick={(ev) => {
                    ev.originalEvent.stopPropagation();
                    setSelected({
                      expedition: exp,
                      lat: st.lat as number,
                      lng: st.lng as number,
                      label: st.display_name || st.query,
                    });
                  }}
                >
                  <div className="relative flex items-center justify-center">
                    {/* Parallel Sub-Agent Fan-Out Orbit Badges on Active Stop */}
                    {isActiveStop && subScouts && (
                      <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                        <span
                          className="absolute h-20 w-20 rounded-full border border-dashed opacity-55 animate-spin"
                          style={{ borderColor: color, animationDuration: '14s' }}
                        />
                        {SUB_SCOUT_META.map(({ key, label, icon: Icon, angleDeg }) => {
                          const entry = subScouts[key] || { status: 'pending' };
                          const rad = angleDeg * DEG2RAD;
                          const dx = Math.cos(rad) * 44;
                          const dy = Math.sin(rad) * 32;
                          const isScoutActive = entry.status === 'active' || entry.status === 'running';
                          const isScoutDone = entry.status === 'done' || entry.status === 'completed';
                          const isScoutHold = entry.status === 'hold';
                          return (
                            <span
                              key={key}
                              style={{ transform: `translate(${dx}px, ${dy}px)` }}
                              className={`absolute inline-flex items-center gap-1 rounded-full border px-1.5 py-0.5 font-mono text-[8px] font-bold uppercase whitespace-nowrap shadow-md ${
                                isScoutHold
                                  ? 'border-amber-400/80 bg-[#07080B]/95 text-amber-200 animate-pulse'
                                  : isScoutActive
                                    ? 'border-cyan-400/90 bg-[#07080B]/95 text-cyan-200 animate-pulse'
                                    : isScoutDone
                                      ? 'border-emerald-400/75 bg-[#07080B]/92 text-emerald-300'
                                      : 'border-white/15 bg-[#07080B]/80 text-zinc-500'
                              }`}
                            >
                              <Icon className="w-2.5 h-2.5 shrink-0" />
                              {label}
                            </span>
                          );
                        })}
                      </div>
                    )}

                    <button
                      type="button"
                      title={`${exp.title} — ${st.display_name}`}
                      className="group relative flex items-center justify-center cursor-pointer"
                    >
                      {isLive && (
                        <span
                          className="absolute inline-flex h-9 w-9 rounded-full opacity-45 animate-ping"
                          style={{ backgroundColor: st.weather_hold ? '#f59e0b' : color }}
                        />
                      )}
                      <span
                        className="relative flex h-6 w-6 items-center justify-center rounded-full border bg-[#07080B]/92 shadow-[0_0_12px_rgba(34,211,238,0.45)] transition-transform group-hover:scale-115"
                        style={{
                          borderColor: st.weather_hold
                            ? '#f59e0b'
                            : exp.status === 'completed'
                              ? '#10b981'
                              : color,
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
                  </div>
                </Marker>
              );
            })}

            {/* Moving 30fps Interpolated Live Agent Beacon during active flight/recon */}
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
                    label: firstStop?.display_name || exp.destination_label || exp.title,
                  });
                }}
              >
                <div className="relative flex items-center gap-1.5 rounded-full border border-cyan-400/90 bg-[#07080B]/95 px-2.5 py-0.5 shadow-[0_0_20px_rgba(34,211,238,0.65)] cursor-pointer">
                  <span className="w-1.5 h-1.5 rounded-full bg-cyan-300 animate-pulse" />
                  <Navigation
                    className="w-3 h-3 text-cyan-300 shrink-0"
                    style={{
                      transform: `rotate(${Math.round(pos.bearing_deg || 0)}deg)`,
                    }}
                  />
                  <span className="font-mono text-[9px] font-bold tracking-wider text-cyan-100 uppercase whitespace-nowrap">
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

      {/* Floating 1-Click "Follow Agent (3D)" Camera-Lock HUD Pill */}
      {(primaryActive || followingExpId || walkedPose) && (
        <div
          data-testid="expedition-follow-3d-hud"
          className="pointer-events-auto fixed bottom-16 left-1/2 -translate-x-1/2 z-[8450] flex items-center gap-2 rounded-full border border-cyan-400/55 bg-[#07080B]/92 px-3 py-1.5 backdrop-blur-md shadow-[0_12px_34px_rgba(0,0,0,0.75)] font-mono"
        >
          {followingExpId ? (
            <>
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
              <span className="text-[10px] font-bold tracking-wider uppercase text-emerald-200 whitespace-nowrap">
                3D FOLLOW LOCK ·{' '}
                {followedExpedition
                  ? `${followedExpedition.agent_name} (${followedExpedition.progress_pct}%)`
                  : walkedPose
                    ? `${walkedPose.twin.toUpperCase()} 3D WALK`
                    : 'AGENT'}
              </span>
              <button
                type="button"
                onClick={() => setFollowingExpId(null)}
                className="inline-flex items-center gap-1 rounded-full border border-white/20 bg-white/8 px-2 py-0.5 text-[9px] font-bold uppercase text-zinc-200 hover:bg-white/15 cursor-pointer"
              >
                <X className="w-3 h-3" /> Unlock
              </button>
            </>
          ) : (
            <>
              {primaryActive && (
                <button
                  type="button"
                  data-testid="follow-agent-3d-btn"
                  onClick={() => engageFollow3D(primaryActive.expedition_id)}
                  className="inline-flex items-center gap-1.5 text-[10px] font-bold tracking-wider uppercase text-cyan-200 hover:text-white cursor-pointer"
                >
                  <Camera className="w-3.5 h-3.5 text-cyan-300" />
                  <span>Follow Agent (3D) · {primaryActive.agent_name}</span>
                </button>
              )}
              {walkedPose && !primaryActive && (
                <button
                  type="button"
                  data-testid="follow-walker-3d-btn"
                  onClick={() => engageFollow3D(walkedPose.expeditionId || '__walker__')}
                  className="inline-flex items-center gap-1.5 text-[10px] font-bold tracking-wider uppercase text-emerald-200 hover:text-white cursor-pointer"
                >
                  <Footprints className="w-3.5 h-3.5 text-emerald-300" />
                  <span>Follow 3D Walker ({walkedTrail.length} pts)</span>
                </button>
              )}
              {walkedTrail.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setWalkedTrail([]);
                    setWalkedPose(null);
                  }}
                  title="Clear walked breadcrumb trail"
                  className="rounded-full border border-white/15 bg-white/5 px-1.5 py-0.5 text-[9px] text-zinc-400 hover:text-white cursor-pointer"
                >
                  Clear Trail
                </button>
              )}
            </>
          )}
        </div>
      )}

      {/* Live Multiplayer Crowd Beacons on the Globe (from /api/multiplayer-rooms) */}
      {mpRooms.map((room) => {
        const isHoliday = room.event === 'christmas_eve' || room.event === 'nye';
        const shortLabel = (room.label || room.room_id)
          .replace(/\s+NYC$/i, '')
          .slice(0, 22)
          .toUpperCase();
        return (
          <Marker
            key={`mp-room-${room.room_id}`}
            longitude={room.lng}
            latitude={room.lat}
            anchor="bottom"
            offset={[0, -14]}
            onClick={(ev) => {
              ev.originalEvent.stopPropagation();
              setSelected(null);
              setSelectedRoom(room);
            }}
          >
            <button
              type="button"
              data-testid={`multiplayer-crowd-beacon-${room.room_id}`}
              title={`Join ${room.label || room.room_id} in 3D (${room.player_count} online)`}
              className={`group relative inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[9.5px] font-bold tracking-wider uppercase shadow-xl cursor-pointer transition-transform hover:scale-105 ${
                isHoliday
                  ? 'border-amber-400/85 bg-[#090B14]/95 text-amber-100 shadow-[0_0_20px_rgba(245,158,11,0.45)]'
                  : 'border-emerald-400/85 bg-[#070B0E]/95 text-emerald-100 shadow-[0_0_20px_rgba(16,185,129,0.45)]'
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full animate-pulse ${
                  isHoliday ? 'bg-amber-400' : 'bg-emerald-400'
                }`}
              />
              <Users className="w-3 h-3 shrink-0" />
              <span className="whitespace-nowrap">
                {shortLabel} · {room.player_count} ONLINE
              </span>
            </button>
          </Marker>
        );
      })}

      {/* Multiplayer Crowd Beacon Popup */}
      {selectedRoom && (() => {
        const ev =
          selectedRoom.event === 'christmas_eve' || selectedRoom.event === 'nye'
            ? (selectedRoom.event as DarkMatterHolidayEvent)
            : undefined;
        const target: ExpeditionDarkMatterTarget = {
          expeditionId: '',
          lat: selectedRoom.lat,
          lng: selectedRoom.lng,
          twin: 'aither',
          agentName: 'Aither',
          label: selectedRoom.label || selectedRoom.room_id,
          accentColor: ev === 'nye' ? '#f59e0b' : '#10b981',
          event: ev,
          room: selectedRoom.room_id,
        };
        const joinUrl = selectedRoom.join_url || buildExpeditionDarkMatterUrl(target, { embed: false });
        return (
          <Popup
            longitude={selectedRoom.lng}
            latitude={selectedRoom.lat}
            anchor="bottom"
            offset={28}
            closeOnClick={false}
            onClose={() => setSelectedRoom(null)}
            className="obsidian-expedition-popup"
          >
            <div
              data-testid="multiplayer-crowd-popup"
              className="min-w-[250px] max-w-[300px] rounded border border-emerald-400/45 bg-[#0C0E13] p-2.5 text-zinc-100 shadow-2xl space-y-2"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1 font-mono text-[9px] font-bold uppercase tracking-wider text-emerald-300">
                  <Users className="w-3 h-3" />
                  LIVE 3D ROOM · {selectedRoom.player_count} ONLINE
                </span>
                {selectedRoom.event && (
                  <span className="rounded border border-amber-400/50 bg-amber-500/15 px-1.5 py-0.5 font-mono text-[8.5px] font-bold uppercase text-amber-200">
                    {selectedRoom.event.replace('_', ' ')}
                  </span>
                )}
              </div>
              <div className="text-xs font-semibold text-white leading-snug">
                {selectedRoom.label || selectedRoom.room_id}
              </div>
              <div className="font-mono text-[10px] text-zinc-400">
                Room <span className="text-zinc-200">{selectedRoom.room_id}</span> ·{' '}
                {selectedRoom.human_count} human{selectedRoom.human_count === 1 ? '' : 's'} ·{' '}
                {selectedRoom.agent_count} AI companion{selectedRoom.agent_count === 1 ? '' : 's'}
              </div>
              <div className="grid grid-cols-1 gap-1.5 pt-0.5">
                <a
                  href={joinUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="mp-popup-join-3d-btn"
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded border border-emerald-400/70 bg-emerald-500/20 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-100 hover:bg-emerald-500/32 transition-colors"
                >
                  <Sparkles className="w-3 h-3 text-emerald-300" />
                  Join Room in 3D
                </a>
                <div className="grid grid-cols-2 gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      openPip(target);
                      setSelectedRoom(null);
                    }}
                    className="inline-flex items-center justify-center gap-1 rounded border border-cyan-400/50 bg-cyan-500/15 px-2 py-1 font-mono text-[9.5px] font-bold uppercase text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
                  >
                    <Video className="w-3 h-3" />
                    3D Body Cam
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      try {
                        void navigator.clipboard?.writeText(joinUrl);
                      } catch {
                        /* ignore */
                      }
                      setCopiedRoomId(selectedRoom.room_id);
                      window.setTimeout(() => setCopiedRoomId(''), 2000);
                    }}
                    className="inline-flex items-center justify-center gap-1 rounded border border-white/15 bg-white/5 px-2 py-1 font-mono text-[9.5px] font-bold uppercase text-zinc-200 hover:bg-white/10 cursor-pointer"
                  >
                    {copiedRoomId === selectedRoom.room_id ? (
                      <Check className="w-3 h-3 text-emerald-400" />
                    ) : (
                      <Link2 className="w-3 h-3" />
                    )}
                    {copiedRoomId === selectedRoom.room_id ? 'Copied' : 'Invite'}
                  </button>
                </div>
              </div>
            </div>
          </Popup>
        );
      })()}

      {/* Expedition Marker Popup with DarkMatter 3D Embodiment & Follow Agent (3D) */}
      {selected && (() => {
        const exp = selected.expedition;
        const dmTarget: ExpeditionDarkMatterTarget = {
          expeditionId: exp.expedition_id,
          lat: selected.lat,
          lng: selected.lng,
          twin: normalizeExpeditionTwin(exp.agent_persona),
          agentName: exp.agent_name,
          label: selected.label || exp.destination_label || exp.title,
          accentColor: exp.agent_color || '#22d3ee',
        };
        const fullDmUrl = buildExpeditionDarkMatterUrl(dmTarget, { embed: false });
        const isFollowingThis = followingExpId === exp.expedition_id;

        return (
          <Popup
            longitude={selected.lng}
            latitude={selected.lat}
            anchor="bottom"
            offset={16}
            closeOnClick={false}
            onClose={() => setSelected(null)}
            className="obsidian-expedition-popup"
          >
            <div className="min-w-[260px] max-w-[310px] rounded border border-cyan-500/40 bg-[#0C0E13] p-2.5 text-zinc-100 shadow-2xl space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1 font-mono text-[9px] font-bold uppercase tracking-wider text-cyan-300">
                  <Radio className="w-3 h-3" />
                  {exp.agent_name} · {exp.status.toUpperCase()}
                </span>
                <span className="font-mono text-[10px] font-bold text-emerald-300">
                  {exp.progress_pct}%
                </span>
              </div>
              <div className="text-xs font-semibold text-white leading-snug">
                {exp.headline || exp.title}
              </div>
              {exp.current_position?.status_label && (
                <div className="font-mono text-[10px] text-zinc-400">
                  {exp.current_position.status_label}
                </div>
              )}
              <div className="h-1.5 w-full rounded-full bg-white/10 overflow-hidden">
                <div
                  className="h-full rounded-full bg-cyan-400 transition-all duration-300"
                  style={{ width: `${exp.progress_pct}%` }}
                />
              </div>

              {/* DarkMatter 3D Embodiment & Body Cam PiP Buttons */}
              <div className="grid grid-cols-1 gap-1.5 pt-0.5">
                <a
                  href={fullDmUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="popup-inhabit-darkmatter-btn"
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded border border-violet-400/65 bg-violet-500/20 px-2 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-violet-100 hover:bg-violet-500/32 transition-colors"
                >
                  <Sparkles className="w-3 h-3 text-violet-300" />
                  Inhabit Agent in 3D (DarkMatter)
                </a>
                <div className="grid grid-cols-2 gap-1.5">
                  <button
                    type="button"
                    data-testid="popup-bodycam-pip-btn"
                    onClick={() => {
                      openPip(dmTarget);
                      setSelected(null);
                    }}
                    className="inline-flex items-center justify-center gap-1 rounded border border-emerald-400/55 bg-emerald-500/15 px-2 py-1 font-mono text-[9.5px] font-bold uppercase tracking-wider text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
                  >
                    <Video className="w-3 h-3" />
                    3D Body Cam
                  </button>
                  <button
                    type="button"
                    data-testid="popup-follow-3d-btn"
                    onClick={() => {
                      if (isFollowingThis) {
                        setFollowingExpId(null);
                      } else {
                        engageFollow3D(exp.expedition_id);
                      }
                      setSelected(null);
                    }}
                    className={`inline-flex items-center justify-center gap-1 rounded border px-2 py-1 font-mono text-[9.5px] font-bold uppercase tracking-wider cursor-pointer ${
                      isFollowingThis
                        ? 'border-amber-400/65 bg-amber-500/20 text-amber-200'
                        : 'border-cyan-400/50 bg-cyan-500/12 text-cyan-200 hover:bg-cyan-500/22'
                    }`}
                  >
                    <Camera className="w-3 h-3" />
                    {isFollowingThis ? 'Unlock 3D' : 'Follow (3D)'}
                  </button>
                </div>
              </div>

              <div className="flex items-center gap-1.5 pt-0.5 border-t border-white/10">
                <button
                  type="button"
                  onClick={() => {
                    const eid = exp.expedition_id;
                    setSelected(null);
                    onOpenExpedition?.(eid);
                  }}
                  className="flex-1 inline-flex items-center justify-center gap-1 rounded border border-cyan-400/50 bg-cyan-500/15 px-2 py-1 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
                >
                  <Compass className="w-3 h-3" />
                  {exp.status === 'completed' ? 'Open Report' : 'Watch Live'}
                </button>
                <a
                  href={`/expeditions/${encodeURIComponent(exp.expedition_id)}`}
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
        );
      })()}
    </>
  );
}
