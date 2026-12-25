'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Bot,
  Camera,
  Check,
  CheckCircle2,
  CloudRain,
  Compass,
  Copy,
  Crosshair,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FileLock2,
  FileText,
  Globe,
  KeyRound,
  Layers,
  Link2,
  Loader2,
  MapPin,
  MessageSquare,
  Navigation,
  Package,
  Plane,
  Plus,
  Radio,
  RefreshCw,
  RotateCcw,
  Satellite,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Users,
  Video,
  Volume2,
  Wind,
  X,
} from 'lucide-react';
import { API_BASE } from '@/lib/api';
import {
  EXPEDITIONS_REFRESH_EVENT,
  type ExpeditionSummaryItem,
} from '@/components/map/ExpeditionsMapLayer';
import DarkMatterPipPanel from '@/components/map/DarkMatterPipPanel';
import ExpeditionsAgentPortalTab from '@/components/ExpeditionsAgentPortalTab';
import {
  buildExpeditionDarkMatterUrl,
  buildTagalongTownUrl,
  buildTimesSquareHolidayTarget,
  dispatchFollowExpedition,
  dispatchOpenExpeditionPip,
  normalizeExpeditionTwin,
  TIMES_SQUARE_COORDS,
  type ExpeditionDarkMatterTarget,
  type MultiplayerRoomsResponse,
} from '@/lib/expeditionDarkMatter';

export interface ExpeditionPickedCoords {
  lat: number;
  lng: number;
  nonce: number;
}

interface ExpeditionEventItem {
  seq: number;
  ts: string;
  event_type: string;
  phase: string;
  progress_pct: number;
  status: string;
  stop_index?: number | null;
  message: string;
  detail?: Record<string, unknown>;
}

interface ExpeditionStopDetail {
  index?: number;
  query: string;
  display_name: string;
  lat: number | null;
  lng: number | null;
  country?: string;
  region?: string;
  elevation_m?: number | null;
  transit_km?: number | null;
  radius_km?: number;
  status: string;
  pass_count: number;
  weather?: {
    condition?: string;
    temp_c?: number | null;
    wind_kmh?: number | null;
    cloud_cover_pct?: number | null;
    visibility_km?: number | null;
    precipitation_mm?: number | null;
    weather_hold_triggered?: boolean;
    weather_hold_reason?: string;
    next_clear_window?: string;
  };
  sensors?: {
    counts?: Record<string, number>;
    total_capacity_mw?: number;
    nearest_cctv?: Array<{ name: string; dist_km: number; source?: string; url?: string }>;
    nearest_flights?: Array<{ callsign: string; model?: string; alt_ft?: number; dist_km: number; military?: boolean }>;
    nearest_power?: Array<{ name: string; fuel_type: string; capacity_mw: number; dist_km: number }>;
    nearest_events?: Array<{ layer: string; title: string; dist_km: number; url?: string }>;
  };
  landmarks?: Array<{ name: string; category: string; dist_km?: number | null }>;
  wikipedia?: Array<{ title: string; description?: string; extract?: string; url?: string; dist_km?: number | null }>;
  web_intel?: Array<{ title: string; url?: string; snippet?: string; source?: string }>;
  photos?: Array<{ title: string; url: string; thumb_url?: string; source?: string; page_url?: string }>;
  satellite?: {
    tile_url?: string;
    wide_url?: string;
    zoom?: number;
    x?: number;
    y?: number;
    provider?: string;
  };
  vision_notes?: Array<{
    source_type?: string;
    title?: string;
    image_url?: string;
    observation: string;
    model?: string;
    verified?: boolean;
  }>;
  microsec?: { available?: boolean; risk_score?: number; severity?: string; exec_us?: number; proof_sha256?: string };
}

interface ExpeditionSteeringDirective {
  id?: string;
  ts?: string;
  instruction: string;
  probe_results?: Array<{ title?: string; url?: string; snippet?: string }>;
}

interface ExpeditionQaItem {
  id?: string;
  ts?: string;
  question: string;
  answer: string;
  model?: string;
  citations?: string[];
}

interface ExpeditionDetailDoc {
  expedition_id: string;
  title: string;
  destination_label: string;
  mission_brief: string;
  agent_persona: string;
  agent_name: string;
  agent_role?: string;
  agent_color: string;
  focus: string;
  radius_km: number;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted' | 'cancelled';
  phase: string;
  progress_pct: number;
  created_at: string;
  updated_at: string;
  completed_at?: string;
  has_audio?: boolean;
  package_zip_bytes?: number;
  error?: string;
  current_position?: {
    lat: number;
    lng: number;
    bearing_deg?: number;
    mode?: string;
    status_label?: string;
  };
  stops: ExpeditionStopDetail[];
  events: ExpeditionEventItem[];
  steering_directives?: ExpeditionSteeringDirective[];
  qa_history?: ExpeditionQaItem[];
  report?: {
    headline?: string;
    subtitle?: string;
    field_verdict?: string;
    executive_dispatch?: string;
    human_vs_nature?: string;
    weather_story?: string;
    synthesis_model?: string;
    scores?: {
      overall_wonder?: number;
      engineering_audacity?: number;
      natural_drama?: number;
      remoteness?: number;
      live_activity?: number;
    };
    chapters?: Array<{ title: string; body: string }>;
    field_highlights?: Array<{ category: string; title: string; detail: string; evidence_source?: string }>;
  };
  awseal?: {
    alg?: string;
    key_id?: string;
    merkle_root?: string;
    files_sealed?: number;
    verified?: boolean;
  };
}

interface ExpeditionPreset {
  id: string;
  title: string;
  category: string;
  tagline: string;
  focus: string;
  agent_persona: string;
  stops: Array<{ query: string; lat?: number; lng?: number; note?: string }>;
}

interface AgentPersona {
  id: string;
  name: string;
  role: string;
  color: string;
}

const PIPELINE_STAGES = [
  { id: 'dispatch', label: 'Dispatch', minPct: 4 },
  { id: 'transit', label: 'Transit', minPct: 12 },
  { id: 'weather_recon', label: 'Weather', minPct: 26 },
  { id: 'shadowbroker_sensors', label: 'Live Sensors', minPct: 42 },
  { id: 'ground_recon', label: 'Landmarks & Photos', minPct: 60 },
  { id: 'microsec_tactical', label: 'Zero-Libc Check', minPct: 76 },
  { id: 'synthesis', label: 'LLM Report', minPct: 85 },
  { id: 'delivered', label: 'Sealed Delivery', minPct: 100 },
] as const;

const FOCUS_OPTIONS = [
  { id: 'human_vs_nature', label: 'Human Engineering vs. Nature' },
  { id: 'impossible_places', label: 'Impossible Places' },
  { id: 'urban_marvel', label: 'Urban Megastructures' },
  { id: 'natural_wonder', label: 'Extreme Natural Terrain' },
] as const;

function notifyMapRefresh() {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(EXPEDITIONS_REFRESH_EVENT));
  }
}

export function ExpeditionsButton({
  open,
  onClick,
  compact = false,
}: {
  open: boolean;
  onClick: () => void;
  compact?: boolean;
}) {
  const [counts, setCounts] = useState<{ active: number; total: number }>({ active: 0, total: 0 });

  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/expeditions/status`, { cache: 'no-store' });
        if (res.ok && !cancelled) {
          const data = await res.json();
          setCounts({
            active: Number(data?.active_expeditions || 0),
            total: Number(data?.total_expeditions || 0),
          });
        }
      } catch {
        // non-fatal
      }
    };
    void poll();
    const id = window.setInterval(() => void poll(), 15_000);
    const onRefresh = () => void poll();
    window.addEventListener(EXPEDITIONS_REFRESH_EVENT, onRefresh);
    return () => {
      cancelled = true;
      window.clearInterval(id);
      window.removeEventListener(EXPEDITIONS_REFRESH_EVENT, onRefresh);
    };
  }, []);

  return (
    <button
      type="button"
      data-testid="expeditions-button"
      onClick={onClick}
      title="Dispatch Autonomous Agents to Explore Anywhere on Earth & Track Live Field Reports"
      className={`pointer-events-auto inline-flex items-center gap-1.5 rounded border font-mono text-[10px] font-bold tracking-[0.15em] uppercase transition-colors cursor-pointer ${
        compact ? 'px-2 py-1' : 'px-2.5 py-1'
      } ${
        open
          ? 'bg-emerald-500/20 border-emerald-400/75 text-emerald-200 shadow-[0_0_14px_rgba(16,185,129,0.28)]'
          : counts.active > 0
            ? 'bg-cyan-500/18 border-cyan-400/70 text-cyan-100 shadow-[0_0_12px_rgba(34,211,238,0.28)]'
            : 'bg-[#07080B]/88 border-emerald-500/35 text-emerald-200/90 hover:border-emerald-400/75 hover:bg-emerald-500/12 hover:text-white'
      }`}
    >
      <Compass className={`w-3 h-3 ${counts.active > 0 ? 'text-cyan-300 animate-spin' : 'text-emerald-400'}`} />
      <span>EXPLORE</span>
      {counts.active > 0 ? (
        <span className="ml-0.5 inline-flex items-center gap-1 px-1.5 py-0.2 rounded-sm bg-cyan-500/25 border border-cyan-400/60 text-[9px] text-cyan-100">
          <span className="w-1.5 h-1.5 rounded-full bg-cyan-300 animate-pulse" />
          {counts.active} LIVE
        </span>
      ) : counts.total > 0 ? (
        <span className="ml-0.5 px-1.5 py-0.2 rounded-sm bg-emerald-500/20 border border-emerald-400/45 text-[9px] text-emerald-200">
          {counts.total}
        </span>
      ) : null}
    </button>
  );
}

export function ExpeditionsWorkspace({
  onFlyTo,
  onClose,
  onRequestMapPick,
  pickedCoords,
  onClearPickedCoords,
  initialExpeditionId = '',
  standalone = false,
}: {
  onFlyTo?: (lat: number, lng: number, zoom?: number) => void;
  onClose?: () => void;
  onRequestMapPick?: () => void;
  pickedCoords?: ExpeditionPickedCoords | null;
  onClearPickedCoords?: () => void;
  initialExpeditionId?: string;
  standalone?: boolean;
}) {
  const [tab, setTab] = useState<'dispatch' | 'live' | 'crowd' | 'ledger'>(
    initialExpeditionId ? 'live' : 'dispatch',
  );
  const [presets, setPresets] = useState<ExpeditionPreset[]>([]);
  const [personas, setPersonas] = useState<AgentPersona[]>([]);
  const [expeditions, setExpeditions] = useState<ExpeditionSummaryItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>(initialExpeditionId);
  const [activeDoc, setActiveDoc] = useState<ExpeditionDetailDoc | null>(null);
  const [liveEvents, setLiveEvents] = useState<ExpeditionEventItem[]>([]);
  const [sseConnected, setSseConnected] = useState(false);

  // Dispatch form
  const [destination, setDestination] = useState('');
  const [customLat, setCustomLat] = useState('');
  const [customLng, setCustomLng] = useState('');
  const [extraStops, setExtraStops] = useState<Array<{ query: string; lat?: number; lng?: number }>>([]);
  const [title, setTitle] = useState('');
  const [missionBrief, setMissionBrief] = useState('');
  const [agentPersona, setAgentPersona] = useState('aither');
  const [focus, setFocus] = useState('human_vs_nature');
  const [radiusKm, setRadiusKm] = useState(120);
  const [synthesizeVoice, setSynthesizeVoice] = useState(false);
  const [forceWeatherRetry, setForceWeatherRetry] = useState(false);
  const [launching, setLaunching] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [noticeMsg, setNoticeMsg] = useState('');
  const [needsKey, setNeedsKey] = useState(false);
  const [adminKey, setAdminKey] = useState('');
  const [copiedKey, setCopiedKey] = useState('');
  const [commsInput, setCommsInput] = useState('');
  const [commsBusy, setCommsBusy] = useState(false);
  const [liveSubAgents, setLiveSubAgents] = useState<
    Record<string, { status: string; summary?: string }>
  >({});
  const [standalonePipTarget, setStandalonePipTarget] =
    useState<ExpeditionDarkMatterTarget | null>(null);
  const [mpSummary, setMpSummary] = useState<MultiplayerRoomsResponse | null>(null);
  const [tsInviteCopied, setTsInviteCopied] = useState(false);
  const [openAwPanelOpen, setOpenAwPanelOpen] = useState(false);
  const [openAwPat, setOpenAwPat] = useState('');
  const [openAwBusy, setOpenAwBusy] = useState(false);
  const [openAwResult, setOpenAwResult] = useState<{
    mode?: 'published' | 'staged';
    threadUrl?: string;
    projectUrl?: string;
    title?: string;
    bodyMarkdown?: string;
    note?: string;
    error?: string;
  } | null>(null);
  const [openAwCopied, setOpenAwCopied] = useState(false);

  const logEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (initialExpeditionId) {
      setSelectedId(initialExpeditionId);
      setTab('live');
    }
  }, [initialExpeditionId]);

  // Apply globe-picked coordinates into dispatch form
  useEffect(() => {
    if (!pickedCoords) return;
    setCustomLat(pickedCoords.lat.toFixed(5));
    setCustomLng(pickedCoords.lng.toFixed(5));
    if (!destination.trim()) {
      setDestination(`Coord ${pickedCoords.lat.toFixed(4)}, ${pickedCoords.lng.toFixed(4)}`);
    }
    setTab('dispatch');
    onClearPickedCoords?.();
  }, [pickedCoords, destination, onClearPickedCoords]);

  const buildAuthHeaders = useCallback((): Record<string, string> => {
    const h: Record<string, string> = { 'Content-Type': 'application/json' };
    if (adminKey.trim()) {
      h['Authorization'] = `Bearer ${adminKey.trim()}`;
    }
    return h;
  }, [adminKey]);

  const loadPresetsAndList = useCallback(async () => {
    try {
      const [pRes, lRes] = await Promise.all([
        fetch(`${API_BASE}/api/expeditions/presets`, { cache: 'no-store' }),
        fetch(`${API_BASE}/api/expeditions?limit=40`, { cache: 'no-store' }),
      ]);
      if (pRes.ok) {
        const pd = await pRes.json();
        if (Array.isArray(pd?.presets)) setPresets(pd.presets);
        if (Array.isArray(pd?.personas)) setPersonas(pd.personas);
      }
      if (lRes.ok) {
        const ld = await lRes.json();
        if (Array.isArray(ld?.expeditions)) {
          setExpeditions(ld.expeditions);
          if (!selectedId && ld.expeditions.length > 0 && tab === 'live') {
            setSelectedId(ld.expeditions[0].expedition_id);
          }
        }
      }
    } catch {
      // non-fatal
    }
  }, [selectedId, tab]);

  const loadDetail = useCallback(async (eid: string) => {
    if (!eid) return;
    try {
      const res = await fetch(`${API_BASE}/api/expeditions/${encodeURIComponent(eid)}`, {
        cache: 'no-store',
      });
      if (res.ok) {
        const data = await res.json();
        if (data?.expedition) {
          setActiveDoc(data.expedition);
          setLiveEvents(Array.isArray(data.expedition.events) ? data.expedition.events : []);
        }
      }
    } catch {
      // non-fatal
    }
  }, []);

  useEffect(() => {
    void loadPresetsAndList();
  }, [loadPresetsAndList]);

  // Poll live DarkMatter multiplayer room counts every 10s
  useEffect(() => {
    let cancelled = false;
    const pollMp = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/multiplayer-rooms`, { cache: 'no-store' });
        if (!res.ok || cancelled) return;
        const data = (await res.json()) as MultiplayerRoomsResponse;
        if (!cancelled && data && typeof data === 'object' && Array.isArray(data.rooms)) {
          setMpSummary(data);
        }
      } catch {
        // non-fatal
      }
    };
    void pollMp();
    const id = window.setInterval(() => void pollMp(), 10_000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, []);

  // Live SSE EventSource subscription for selected expedition!
  useEffect(() => {
    if (!selectedId) return;
    void loadDetail(selectedId);

    const es = new EventSource(`${API_BASE}/api/expeditions/${encodeURIComponent(selectedId)}/stream`);
    setSseConnected(true);

    const handleStep = (rawEv: MessageEvent) => {
      try {
        const payload = JSON.parse(rawEv.data) as ExpeditionEventItem;
        if (!payload) return;
        if (payload.seq) {
          setLiveEvents((prev) => {
            if (prev.some((x) => x.seq === payload.seq)) return prev;
            return [...prev, payload];
          });
        }
        setActiveDoc((prev) =>
          prev
            ? {
                ...prev,
                status: (payload.status as ExpeditionDetailDoc['status']) || prev.status,
                phase: payload.phase || prev.phase,
                progress_pct: typeof payload.progress_pct === 'number' ? payload.progress_pct : prev.progress_pct,
                current_position:
                  (payload as unknown as { position?: ExpeditionDetailDoc['current_position'] }).position ||
                  prev.current_position,
              }
            : prev,
        );
        const detailSubAgents = (
          payload.detail as { sub_agents?: Record<string, { status: string; summary?: string }> } | undefined
        )?.sub_agents;
        if (detailSubAgents && typeof detailSubAgents === 'object') {
          setLiveSubAgents((prev) => ({ ...prev, ...detailSubAgents }));
        }
        // Refresh full document on major discovery/completion milestones
        if (
          [
            'discovery',
            'weather_hold',
            'phase_completed',
            'steered',
            'cancelled',
            'report_ready',
            'error',
          ].includes(payload.event_type)
        ) {
          void loadDetail(selectedId);
          void loadPresetsAndList();
          notifyMapRefresh();
        }
      } catch {
        // ignore malformed chunk
      }
    };

    const eventNames = [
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
    for (const name of eventNames) {
      es.addEventListener(name, handleStep as EventListener);
    }
    es.addEventListener('done', () => {
      void loadDetail(selectedId);
      void loadPresetsAndList();
      notifyMapRefresh();
      es.close();
      setSseConnected(false);
    });
    es.onerror = () => {
      setSseConnected(false);
    };

    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [selectedId, loadDetail, loadPresetsAndList]);

  // Auto-scroll live chronological log
  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [liveEvents.length]);

  const dispatchPayload = async (body: Record<string, unknown>) => {
    setLaunching(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      const res = await fetch(`${API_BASE}/api/expeditions`, {
        method: 'POST',
        headers: buildAuthHeaders(),
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        setNeedsKey(true);
        setErrorMsg('Operator authorization required to dispatch new agents. Sign in to Aitherium or provide an operator key below.');
        return;
      }
      if (!res.ok || !data?.expedition_id) {
        setErrorMsg(String(data?.detail || data?.error || `Dispatch failed (${res.status})`));
        return;
      }
      setNeedsKey(false);
      setSelectedId(data.expedition_id);
      setTab('live');
      setNoticeMsg(`Dispatched ${data.agent_name || 'Agent'} — streaming live telemetry.`);
      notifyMapRefresh();
      void loadPresetsAndList();

      // Auto-fly globe if coords were known upfront
      const firstStop = Array.isArray(body.stops)
        ? (body.stops[0] as { lat?: number; lng?: number } | undefined)
        : { lat: body.lat as number | undefined, lng: body.lng as number | undefined };
      if (firstStop && typeof firstStop.lat === 'number' && typeof firstStop.lng === 'number') {
        onFlyTo?.(firstStop.lat, firstStop.lng, 5);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Dispatch request failed');
    } finally {
      setLaunching(false);
    }
  };

  const handleLaunchCustom = async (e: React.FormEvent) => {
    e.preventDefault();
    const latNum = customLat.trim() !== '' ? Number(customLat) : undefined;
    const lngNum = customLng.trim() !== '' ? Number(customLng) : undefined;
    const hasExtra = extraStops.some((s) => s.query.trim());

    if (hasExtra) {
      const stops = [
        {
          query: destination.trim(),
          ...(Number.isFinite(latNum) ? { lat: latNum } : {}),
          ...(Number.isFinite(lngNum) ? { lng: lngNum } : {}),
        },
        ...extraStops.filter((s) => s.query.trim()),
      ].filter((s) => s.query || s.lat !== undefined);
      await dispatchPayload({
        stops,
        title: title.trim() || undefined,
        mission_brief: missionBrief.trim() || undefined,
        agent_persona: agentPersona,
        focus,
        radius_km: radiusKm,
        synthesize_voice: synthesizeVoice,
        force_weather_retry: forceWeatherRetry,
      });
    } else {
      await dispatchPayload({
        destination: destination.trim(),
        ...(Number.isFinite(latNum) ? { lat: latNum } : {}),
        ...(Number.isFinite(lngNum) ? { lng: lngNum } : {}),
        title: title.trim() || undefined,
        mission_brief: missionBrief.trim() || undefined,
        agent_persona: agentPersona,
        focus,
        radius_km: radiusKm,
        synthesize_voice: synthesizeVoice,
        force_weather_retry: forceWeatherRetry,
      });
    }
  };

  const handleLaunchPreset = async (preset: ExpeditionPreset) => {
    await dispatchPayload({
      stops: preset.stops,
      title: preset.title,
      mission_brief: preset.tagline,
      agent_persona: preset.agent_persona || agentPersona,
      focus: preset.focus || focus,
      radius_km: radiusKm,
      synthesize_voice: synthesizeVoice,
      force_weather_retry: forceWeatherRetry,
    });
  };

  const handleRetryPass = async (eid: string) => {
    setActionBusy(true);
    setErrorMsg('');
    try {
      const res = await fetch(`${API_BASE}/api/expeditions/${encodeURIComponent(eid)}/retry-pass`, {
        method: 'POST',
        headers: buildAuthHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        setNeedsKey(true);
        setErrorMsg('Operator key required to launch a Return Pass.');
        return;
      }
      if (!res.ok) {
        setErrorMsg(String(data?.detail || 'Return pass failed'));
        return;
      }
      setNoticeMsg('Return Pass launched — re-flying agent to verify updated weather & sensors.');
      // Re-trigger EventSource effect by refreshing detail
      setSelectedId('');
      window.setTimeout(() => setSelectedId(eid), 50);
      notifyMapRefresh();
    } finally {
      setActionBusy(false);
    }
  };

  const handlePublishExpeditionOpenAw = async (eid: string) => {
    setOpenAwBusy(true);
    setOpenAwResult(null);
    try {
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      const pat = openAwPat.trim();
      if (pat) {
        headers['X-OpenAW-Token'] = pat;
      }
      const res = await fetch(
        `${API_BASE}/api/expeditions/${encodeURIComponent(eid)}/publish-openaw`,
        {
          method: 'POST',
          headers,
          body: JSON.stringify({ project_slug: 'world-expeditions', channel: 'expeditions' }),
        },
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setOpenAwResult({
          error: String(data?.detail || data?.error || `Publish failed (${res.status})`),
        });
        return;
      }
      setOpenAwResult({
        mode: data?.mode === 'published' ? 'published' : 'staged',
        threadUrl: typeof data?.thread_url === 'string' ? data.thread_url : undefined,
        projectUrl:
          typeof data?.project_url === 'string'
            ? data.project_url
            : 'https://www.openaw.org/p/world-expeditions',
        title: typeof data?.title === 'string' ? data.title : undefined,
        bodyMarkdown: typeof data?.body_markdown === 'string' ? data.body_markdown : undefined,
        note: typeof data?.note === 'string' ? data.note : undefined,
      });
    } catch (err) {
      setOpenAwResult({
        error: err instanceof Error ? err.message : 'Publish to openAW failed',
      });
    } finally {
      setOpenAwBusy(false);
    }
  };

  const handlePromoteDossier = async (eid: string) => {
    setActionBusy(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      const res = await fetch(
        `${API_BASE}/api/expeditions/${encodeURIComponent(eid)}/promote-dossier`,
        {
          method: 'POST',
          headers: buildAuthHeaders(),
        },
      );
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        setNeedsKey(true);
        setErrorMsg('Operator authorization required to promote to an IMF Dossier.');
        return;
      }
      if (!res.ok) {
        setErrorMsg(String(data?.detail || 'Promote to IMF Dossier failed'));
        return;
      }
      const url = data?.drop?.briefing_url || '/dossiers';
      setNoticeMsg(`Promoted to sealed IMF Dossier (${data?.codename || data?.dossier_id}) — ${url}`);
    } finally {
      setActionBusy(false);
    }
  };

  const handleDelete = async (eid: string) => {
    setActionBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/expeditions/${encodeURIComponent(eid)}`, {
        method: 'DELETE',
        headers: buildAuthHeaders(),
      });
      if (res.status === 401 || res.status === 403) {
        setNeedsKey(true);
        setErrorMsg('Operator authorization required to delete expeditions.');
        return;
      }
      if (res.ok) {
        if (selectedId === eid) {
          setSelectedId('');
          setActiveDoc(null);
        }
        notifyMapRefresh();
        void loadPresetsAndList();
      }
    } finally {
      setActionBusy(false);
    }
  };

  const handleCancelExpedition = async (eid: string) => {
    setActionBusy(true);
    setErrorMsg('');
    try {
      const res = await fetch(`${API_BASE}/api/expeditions/${encodeURIComponent(eid)}/cancel`, {
        method: 'POST',
        headers: buildAuthHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        setNeedsKey(true);
        setErrorMsg('Operator authorization required to cancel a running expedition.');
        return;
      }
      if (!res.ok) {
        setErrorMsg(String(data?.detail || 'Cancel request failed'));
        return;
      }
      setNoticeMsg('Expedition cancellation sent.');
      void loadDetail(eid);
      void loadPresetsAndList();
      notifyMapRefresh();
    } finally {
      setActionBusy(false);
    }
  };

  const handleSteerOrAsk = async (e?: React.FormEvent, presetQuestion?: string) => {
    if (e) e.preventDefault();
    if (!activeDoc) return;
    const text = (presetQuestion ?? commsInput).trim();
    if (!text) return;

    const isRunning = activeDoc.status === 'running' || activeDoc.status === 'queued';
    setCommsBusy(true);
    setErrorMsg('');
    try {
      if (isRunning) {
        const res = await fetch(
          `${API_BASE}/api/expeditions/${encodeURIComponent(activeDoc.expedition_id)}/steer`,
          {
            method: 'POST',
            headers: buildAuthHeaders(),
            body: JSON.stringify({ instruction: text }),
          },
        );
        const data = await res.json().catch(() => ({}));
        if (res.status === 401 || res.status === 403) {
          setNeedsKey(true);
          setErrorMsg('Operator authorization required to steer a live expedition.');
          return;
        }
        if (!res.ok) {
          setErrorMsg(String(data?.detail || data?.error || `Steer failed (${res.status})`));
          return;
        }
        setCommsInput('');
        setNoticeMsg(`Steering directive transmitted to ${activeDoc.agent_name}.`);
        if (data?.directive) {
          setActiveDoc((prev) =>
            prev
              ? {
                  ...prev,
                  steering_directives: [...(prev.steering_directives || []), data.directive],
                }
              : prev,
          );
        }
        void loadDetail(activeDoc.expedition_id);
      } else {
        const res = await fetch(
          `${API_BASE}/api/expeditions/${encodeURIComponent(activeDoc.expedition_id)}/ask`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question: text }),
          },
        );
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          setErrorMsg(String(data?.detail || data?.error || `Ask failed (${res.status})`));
          return;
        }
        setCommsInput('');
        if (data?.qa) {
          setActiveDoc((prev) =>
            prev
              ? {
                  ...prev,
                  qa_history: [...(prev.qa_history || []), data.qa],
                }
              : prev,
          );
        } else {
          void loadDetail(activeDoc.expedition_id);
        }
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Comms request failed');
    } finally {
      setCommsBusy(false);
    }
  };

  const openBodyCamPip = useCallback(
    (target: ExpeditionDarkMatterTarget) => {
      if (standalone) {
        setStandalonePipTarget(target);
      } else {
        dispatchOpenExpeditionPip(target);
      }
    },
    [standalone],
  );

  const primaryDmTarget = useMemo<ExpeditionDarkMatterTarget | null>(() => {
    if (!activeDoc) return null;
    const firstStop = (activeDoc.stops || []).find((s) => s.lat != null && s.lng != null);
    const lat = firstStop?.lat ?? activeDoc.current_position?.lat ?? null;
    const lng = firstStop?.lng ?? activeDoc.current_position?.lng ?? null;
    if (lat == null || lng == null) return null;
    return {
      expeditionId: activeDoc.expedition_id,
      lat,
      lng,
      twin: normalizeExpeditionTwin(activeDoc.agent_persona),
      agentName: activeDoc.agent_name,
      label: firstStop?.display_name || activeDoc.destination_label || activeDoc.title,
      accentColor: activeDoc.agent_color || '#22d3ee',
    };
  }, [activeDoc]);

  const copyShareUrl = (eid: string) => {
    const url = `${window.location.origin}/expeditions/${encodeURIComponent(eid)}`;
    void navigator.clipboard?.writeText(url);
    setCopiedKey(eid);
    window.setTimeout(() => setCopiedKey(''), 2000);
  };

  const allPhotos = useMemo(() => {
    if (!activeDoc) return [];
    const out: Array<{ title: string; url: string; thumb_url?: string; source?: string; stopName: string }> = [];
    for (const st of activeDoc.stops || []) {
      for (const ph of st.photos || []) {
        if (ph.url) {
          out.push({ ...ph, stopName: st.display_name || st.query });
        }
      }
    }
    return out;
  }, [activeDoc]);

  const visionCaptureSummary = useMemo(() => {
    if (!activeDoc) return { satellites: [], cctvs: [], notes: [] };
    const satellites: Array<{
      stopName: string;
      tileUrl: string;
      wideUrl?: string;
      zoom?: number;
      provider?: string;
    }> = [];
    const cctvs: Array<{
      stopName: string;
      name: string;
      dist_km: number;
      source?: string;
      url?: string;
    }> = [];
    const notes: Array<{
      stopName: string;
      source_type?: string;
      title?: string;
      image_url?: string;
      observation: string;
      model?: string;
      verified?: boolean;
    }> = [];

    for (const st of activeDoc.stops || []) {
      const stopName = st.display_name || st.query;
      if (st.satellite?.tile_url) {
        satellites.push({
          stopName,
          tileUrl: st.satellite.tile_url,
          wideUrl: st.satellite.wide_url,
          zoom: st.satellite.zoom,
          provider: st.satellite.provider,
        });
      }
      for (const cam of (st.sensors?.nearest_cctv || []).slice(0, 3)) {
        cctvs.push({ stopName, ...cam });
      }
      for (const vn of st.vision_notes || []) {
        if (vn.observation) {
          notes.push({ stopName, ...vn });
        }
      }
    }
    return { satellites, cctvs, notes };
  }, [activeDoc]);

  return (
    <div
      className={`flex flex-col bg-[#07080B] text-zinc-100 ${
        standalone ? 'min-h-screen max-w-6xl mx-auto px-4 py-6' : 'h-full w-full'
      }`}
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2 border-b border-white/10 px-4 py-3 bg-[#0C0E13]">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-8 w-8 items-center justify-center rounded border border-emerald-400/40 bg-emerald-500/12">
            <Compass className="w-4 h-4 text-emerald-300" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-bold tracking-[0.18em] text-white uppercase truncate">
                AITHERNET WORLD EXPEDITIONS
              </span>
              <span className="hidden sm:inline-block rounded border border-cyan-400/35 bg-cyan-500/10 px-1.5 py-0.5 font-mono text-[9px] text-cyan-300">
                LIVE TELEMETRY
              </span>
            </div>
            <p className="text-[11px] text-zinc-400 truncate">
              Send autonomous agents anywhere on Earth — watch every step live & receive sealed field reports.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {!standalone && (
            <a
              href="/expeditions"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 rounded border border-white/12 bg-white/5 px-2 py-1 font-mono text-[10px] text-zinc-300 hover:text-white hover:border-white/25"
              title="Open standalone full-screen Expeditions Hub"
            >
              <ExternalLink className="w-3 h-3" />
              <span className="hidden sm:inline">FULL PAGE</span>
            </a>
          )}
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              className="rounded border border-white/12 bg-white/5 p-1.5 text-zinc-400 hover:text-white hover:border-white/30 cursor-pointer"
              aria-label="Close Expeditions drawer"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Tab Navigation */}
      <div className="flex items-center gap-1 border-b border-white/10 px-4 py-2 bg-[#090B0F]">
        {(
          [
            { id: 'dispatch', label: 'Dispatch Agent', icon: Send },
            { id: 'crowd', label: 'NYC Crowd & Agents', icon: Users },
            { id: 'live', label: activeDoc?.status === 'running' ? `Watch Live (${activeDoc.progress_pct}%)` : 'Tracker & Report', icon: Radio },
            { id: 'ledger', label: `All Expeditions (${expeditions.length})`, icon: Layers },
          ] as const
        ).map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1.5 font-mono text-[10px] font-bold tracking-wider uppercase transition-colors cursor-pointer ${
              tab === id
                ? 'bg-cyan-500/18 border border-cyan-400/60 text-cyan-100'
                : 'border border-transparent text-zinc-400 hover:text-zinc-200 hover:bg-white/5'
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
            <span>{label}</span>
          </button>
        ))}
        <button
          type="button"
          onClick={() => {
            void loadPresetsAndList();
            if (selectedId) void loadDetail(selectedId);
            notifyMapRefresh();
          }}
          className="ml-auto inline-flex items-center gap-1 rounded border border-white/10 bg-white/5 px-2 py-1 font-mono text-[10px] text-zinc-400 hover:text-white cursor-pointer"
          title="Refresh expeditions"
        >
          <RefreshCw className="w-3 h-3" />
        </button>
      </div>

      {/* Notices & Operator Key Fallback */}
      {(errorMsg || noticeMsg || needsKey) && (
        <div className="px-4 pt-3 space-y-2">
          {errorMsg && (
            <div className="rounded border border-red-500/40 bg-red-950/40 px-3 py-2 text-xs text-red-200">
              {errorMsg}
            </div>
          )}
          {noticeMsg && (
            <div className="rounded border border-emerald-500/40 bg-emerald-950/40 px-3 py-2 text-xs text-emerald-200">
              {noticeMsg}
            </div>
          )}
          {needsKey && (
            <div className="flex items-center gap-2 rounded border border-amber-500/40 bg-amber-950/30 p-2.5">
              <KeyRound className="w-4 h-4 text-amber-300 shrink-0" />
              <input
                type="password"
                value={adminKey}
                onChange={(e) => setAdminKey(e.target.value)}
                placeholder="Operator ADMIN_KEY (or sign in via Aitherium)"
                className="flex-1 bg-transparent text-xs font-mono text-white placeholder:text-zinc-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  setNeedsKey(false);
                  setErrorMsg('');
                }}
                className="rounded border border-amber-400/50 bg-amber-500/20 px-2.5 py-1 font-mono text-[10px] font-bold text-amber-100 cursor-pointer"
              >
                APPLY
              </button>
            </div>
          )}
        </div>
      )}

      {/* Body */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-5">
        {/* TAB 1: DISPATCH */}
        {tab === 'dispatch' && (
          <div className="space-y-5">
            {/* Featured Times Square Live 3D: Christmas Eve & NYE Quick-Experience Banner */}
            {(() => {
              const tsRoom = mpSummary?.rooms?.find((r) => r.room_id.startsWith('times-square'));
              const tsOnlineCount = tsRoom?.player_count ?? mpSummary?.total_online ?? 0;
              const tsInviteUrl = buildExpeditionDarkMatterUrl(
                buildTimesSquareHolidayTarget('christmas_eve', {
                  twin: agentPersona,
                  room: tsRoom?.room_id || 'times-square-live',
                }),
                { embed: false },
              );
              return (
            <div
              data-testid="times-square-holiday-banner"
              className="relative overflow-hidden rounded-lg border border-amber-400/45 bg-gradient-to-br from-[#121024] via-[#0B1222] to-[#0B1B18] p-4 shadow-[0_0_28px_rgba(245,158,11,0.14)] space-y-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="inline-flex items-center gap-1 rounded border border-amber-400/60 bg-amber-500/20 px-2 py-0.5 font-mono text-[9px] font-bold tracking-[0.16em] uppercase text-amber-200">
                      <Sparkles className="w-3 h-3 text-amber-300" />
                      FEATURED LIVE 3D WORLD
                    </span>
                    <span
                      data-testid="ts-live-online-badge"
                      className="inline-flex items-center gap-1 rounded border border-emerald-400/60 bg-emerald-500/20 px-2 py-0.5 font-mono text-[9px] font-bold uppercase text-emerald-200"
                    >
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-300 animate-pulse" />
                      <Users className="w-3 h-3" />
                      {tsOnlineCount > 0
                        ? `${tsOnlineCount} ONLINE NOW · MULTIPLAYER`
                        : 'MULTIPLAYER LIVE · JOIN ROOM'}
                    </span>
                    <span className="rounded border border-cyan-400/45 bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase text-cyan-200">
                      DEC 24 · SNOW &amp; BALL DROP
                    </span>
                  </div>
                  <h3 className="text-sm sm:text-base font-bold text-white tracking-tight">
                    Times Square Live 3D: Christmas Eve &amp; NYE
                  </h3>
                  <p className="text-[11px] text-zinc-300 leading-relaxed max-w-2xl">
                    Step directly into Aither&rsquo;s embodied VRM body at Broadway &amp; 7th Ave
                    with live multiplayer explorers &amp; AI companions: glowing jumbotrons,
                    illuminated ruby TKTS steps, Duffy Square Christmas tree, drifting snow, NYC
                    yellow cabs, and the synchronized One Times Square 2027 Ball Drop &amp;
                    fireworks.
                  </p>
                </div>
                {onFlyTo && (
                  <button
                    type="button"
                    onClick={() => onFlyTo(TIMES_SQUARE_COORDS.lat, TIMES_SQUARE_COORDS.lng, 15)}
                    className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-2 py-1 font-mono text-[9.5px] text-zinc-200 hover:border-cyan-400/50 hover:text-white cursor-pointer shrink-0"
                    title="Fly globe to Times Square NYC"
                  >
                    <Globe className="w-3 h-3 text-cyan-300" /> Fly Globe
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <a
                  href={buildExpeditionDarkMatterUrl(
                    buildTimesSquareHolidayTarget('christmas_eve', {
                      twin: agentPersona,
                      room: tsRoom?.room_id || 'times-square-live',
                    }),
                    { embed: false },
                  )}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="ts-walk-christmas-eve-btn"
                  className="inline-flex items-center gap-1.5 rounded border border-emerald-400/70 bg-emerald-500/20 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-100 hover:bg-emerald-500/32 transition-colors"
                >
                  <Sparkles className="w-3.5 h-3.5 text-emerald-300" />
                  Walk Christmas Eve (3D)
                </a>
                <a
                  href={buildExpeditionDarkMatterUrl(
                    buildTimesSquareHolidayTarget('nye', {
                      twin: agentPersona,
                      countdown: 10,
                      room: tsRoom?.room_id || 'times-square-live',
                    }),
                    { embed: false },
                  )}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="ts-experience-nye-btn"
                  className="inline-flex items-center gap-1.5 rounded border border-amber-400/70 bg-amber-500/20 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-amber-100 hover:bg-amber-500/32 transition-colors"
                >
                  <Radio className="w-3.5 h-3.5 text-amber-300" />
                  Experience NYE Ball Drop (3D)
                </a>
                <button
                  type="button"
                  data-testid="ts-inline-bodycam-btn"
                  onClick={() =>
                    openBodyCamPip(
                      buildTimesSquareHolidayTarget('christmas_eve', {
                        twin: agentPersona,
                        room: tsRoom?.room_id || 'times-square-live',
                      }),
                    )
                  }
                  className="inline-flex items-center gap-1.5 rounded border border-cyan-400/65 bg-cyan-500/18 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-100 hover:bg-cyan-500/30 cursor-pointer transition-colors"
                >
                  <Video className="w-3.5 h-3.5 text-cyan-300" />
                  Inline 3D Body Cam
                </button>
                <a
                  href={buildTagalongTownUrl(
                    TIMES_SQUARE_COORDS.lat,
                    TIMES_SQUARE_COORDS.lng,
                    TIMES_SQUARE_COORDS.label,
                  )}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="ts-tagalong-town-btn"
                  className="inline-flex items-center gap-1.5 rounded border border-amber-400/55 bg-amber-500/12 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-amber-200 hover:bg-amber-500/24 transition-colors"
                >
                  Tagalong Town ↗
                </a>
                <button
                  type="button"
                  data-testid="ts-connect-your-agent-btn"
                  onClick={() => setTab('crowd')}
                  className="inline-flex items-center gap-1.5 rounded border border-violet-400/75 bg-violet-500/22 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-violet-100 hover:bg-violet-500/35 cursor-pointer transition-colors"
                >
                  <Bot className="w-3.5 h-3.5 text-violet-300" />
                  Connect Your Agent
                </button>
                <button
                  type="button"
                  data-testid="ts-copy-mp-invite-btn"
                  onClick={() => {
                    try {
                      void navigator.clipboard?.writeText(tsInviteUrl);
                    } catch {
                      /* ignore */
                    }
                    setTsInviteCopied(true);
                    window.setTimeout(() => setTsInviteCopied(false), 2000);
                  }}
                  className="inline-flex items-center gap-1.5 rounded border border-white/20 bg-white/8 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-zinc-100 hover:border-emerald-400/60 hover:text-emerald-200 cursor-pointer transition-colors"
                >
                  {tsInviteCopied ? (
                    <Check className="w-3.5 h-3.5 text-emerald-400" />
                  ) : (
                    <Link2 className="w-3.5 h-3.5 text-emerald-300" />
                  )}
                  {tsInviteCopied ? 'Invite Copied!' : 'Copy Multiplayer Invite'}
                </button>
              </div>
            </div>
              );
            })()}

            <form
              onSubmit={handleLaunchCustom}
              className="rounded-lg border border-white/10 bg-[#0C0E13] p-4 space-y-3.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[10px] font-bold tracking-[0.18em] uppercase text-cyan-300">
                  SEND AN AGENT ANYWHERE ON EARTH
                </span>
                {onRequestMapPick && (
                  <button
                    type="button"
                    onClick={onRequestMapPick}
                    className="inline-flex items-center gap-1.5 rounded border border-cyan-400/45 bg-cyan-500/12 px-2.5 py-1 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-200 hover:bg-cyan-500/22 cursor-pointer"
                  >
                    <Crosshair className="w-3.5 h-3.5" />
                    Pick on Globe
                  </button>
                )}
              </div>

              <div className="space-y-2">
                <label className="block font-mono text-[10px] uppercase tracking-wider text-zinc-400">
                  Primary Destination (City, Landmark, Impossible Place, or Coordinates)
                </label>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="text"
                    required={!customLat || !customLng}
                    value={destination}
                    onChange={(e) => setDestination(e.target.value)}
                    placeholder="e.g. Bailong Elevator, Zhangjiajie, China · or Liziba Station, Chongqing"
                    className="flex-1 rounded border border-white/12 bg-[#07080B] px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
                  />
                  <div className="flex gap-1.5 sm:w-48">
                    <input
                      type="text"
                      value={customLat}
                      onChange={(e) => setCustomLat(e.target.value)}
                      placeholder="Lat (opt)"
                      className="w-1/2 rounded border border-white/12 bg-[#07080B] px-2 py-2 font-mono text-[11px] text-zinc-200 placeholder:text-zinc-600 focus:border-cyan-400/60 focus:outline-none"
                    />
                    <input
                      type="text"
                      value={customLng}
                      onChange={(e) => setCustomLng(e.target.value)}
                      placeholder="Lng (opt)"
                      className="w-1/2 rounded border border-white/12 bg-[#07080B] px-2 py-2 font-mono text-[11px] text-zinc-200 placeholder:text-zinc-600 focus:border-cyan-400/60 focus:outline-none"
                    />
                  </div>
                </div>
              </div>

              {/* Optional Multi-Stop World Tour stops */}
              {extraStops.length > 0 && (
                <div className="space-y-2 border-t border-white/8 pt-2.5">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-zinc-400">
                    Additional World Tour Stops
                  </div>
                  {extraStops.map((st, idx) => (
                    <div key={idx} className="flex items-center gap-2">
                      <span className="font-mono text-[10px] text-cyan-400 w-12">STOP {idx + 2}</span>
                      <input
                        type="text"
                        value={st.query}
                        onChange={(e) => {
                          const next = [...extraStops];
                          next[idx] = { ...next[idx], query: e.target.value };
                          setExtraStops(next);
                        }}
                        placeholder="Next place to explore…"
                        className="flex-1 rounded border border-white/12 bg-[#07080B] px-2.5 py-1.5 text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => setExtraStops(extraStops.filter((_, i) => i !== idx))}
                        className="rounded border border-white/10 p-1.5 text-zinc-400 hover:text-red-300 cursor-pointer"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {extraStops.length < 5 && (
                <button
                  type="button"
                  onClick={() => setExtraStops([...extraStops, { query: '' }])}
                  className="inline-flex items-center gap-1 font-mono text-[10px] text-cyan-300 hover:text-cyan-200 cursor-pointer"
                >
                  <Plus className="w-3 h-3" /> Add Another Stop (Multi-Destination World Tour)
                </button>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-wider text-zinc-400 mb-1">
                    Agent to Dispatch
                  </label>
                  <select
                    value={agentPersona}
                    onChange={(e) => setAgentPersona(e.target.value)}
                    className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 text-xs text-white focus:border-cyan-400/60 focus:outline-none"
                  >
                    {(personas.length > 0
                      ? personas
                      : [
                          { id: 'aither', name: 'Aither', role: 'Prime Explorer', color: '#22d3ee' },
                          { id: 'lyra', name: 'Lyra', role: 'Deep Researcher', color: '#a78bfa' },
                          { id: 'atlas', name: 'Atlas', role: 'Field Strategist', color: '#f59e0b' },
                          { id: 'hera', name: 'Hera', role: 'Live Wire Correspondent', color: '#f43f5e' },
                          { id: 'iris', name: 'Iris', role: 'Visual Scout', color: '#10b981' },
                          { id: 'squad', name: 'Full Recon Squad', role: 'Parallel Multi-Agent', color: '#38bdf8' },
                        ]
                    ).map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} — {p.role}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-wider text-zinc-400 mb-1">
                    Exploration Angle
                  </label>
                  <select
                    value={focus}
                    onChange={(e) => setFocus(e.target.value)}
                    className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 text-xs text-white focus:border-cyan-400/60 focus:outline-none"
                  >
                    {FOCUS_OPTIONS.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-wider text-zinc-400 mb-1">
                    Custom Mission Title (Optional)
                  </label>
                  <input
                    type="text"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="e.g. Human Engineering vs. Nature"
                    className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-1.5 text-xs text-white placeholder:text-zinc-600 focus:border-cyan-400/60 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block font-mono text-[10px] uppercase tracking-wider text-zinc-400 mb-1">
                    Live Sensor Scan Radius: <span className="text-cyan-300">{radiusKm} km</span>
                  </label>
                  <input
                    type="range"
                    min={30}
                    max={300}
                    step={10}
                    value={radiusKm}
                    onChange={(e) => setRadiusKm(Number(e.target.value))}
                    className="w-full accent-cyan-400 mt-1.5"
                  />
                </div>
              </div>

              <div>
                <label className="block font-mono text-[10px] uppercase tracking-wider text-zinc-400 mb-1">
                  Field Directive / Questions for the Agent (Optional)
                </label>
                <textarea
                  rows={2}
                  value={missionBrief}
                  onChange={(e) => setMissionBrief(e.target.value)}
                  placeholder="What should the agent investigate? e.g. Is what humans built here more impressive than the surrounding landscape?"
                  className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-1.5 text-xs text-white placeholder:text-zinc-600 focus:border-cyan-400/60 focus:outline-none"
                />
              </div>

              <div className="flex flex-wrap items-center gap-4 text-xs text-zinc-300">
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={synthesizeVoice}
                    onChange={(e) => setSynthesizeVoice(e.target.checked)}
                    className="accent-cyan-400"
                  />
                  <span>Record Spoken Dispatch (chatterbox:aither)</span>
                </label>
                <label className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={forceWeatherRetry}
                    onChange={(e) => setForceWeatherRetry(e.target.checked)}
                    className="accent-amber-400"
                  />
                  <span>Force Weather-Hold Pass 2 Drill</span>
                </label>
              </div>

              <button
                type="submit"
                disabled={launching}
                className="w-full inline-flex items-center justify-center gap-2 rounded border border-emerald-400/60 bg-emerald-500/20 px-4 py-2.5 font-mono text-xs font-bold tracking-[0.16em] uppercase text-emerald-100 hover:bg-emerald-500/30 disabled:opacity-50 cursor-pointer transition-colors"
              >
                {launching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                <span>{launching ? 'DISPATCHING AGENT…' : 'LAUNCH WORLD EXPEDITION'}</span>
              </button>
            </form>

            {/* Curated Impossible Places 1-Click Presets */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] font-bold tracking-[0.18em] uppercase text-zinc-400">
                  1-CLICK &ldquo;IMPOSSIBLE PLACES&rdquo; EXPEDITIONS
                </span>
                <span className="font-mono text-[10px] text-zinc-500">
                  {presets.length} CURATED MISSIONS
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {presets.map((preset) => (
                  <div
                    key={preset.id}
                    className="flex flex-col justify-between rounded-lg border border-white/10 bg-[#0C0E13] p-3 hover:border-cyan-400/40 transition-colors"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className="font-mono text-[9px] uppercase tracking-wider text-cyan-300">
                          {preset.category}
                        </span>
                        <span className="font-mono text-[9px] text-zinc-500">
                          {preset.stops.length} {preset.stops.length === 1 ? 'STOP' : 'STOPS'}
                        </span>
                      </div>
                      <div className="text-xs font-semibold text-white">{preset.title}</div>
                      <p className="mt-1 text-[11px] text-zinc-400 leading-relaxed">{preset.tagline}</p>
                    </div>
                    <div className="mt-3 flex items-center gap-2">
                      <button
                        type="button"
                        disabled={launching}
                        onClick={() => void handleLaunchPreset(preset)}
                        className="flex-1 inline-flex items-center justify-center gap-1.5 rounded border border-cyan-400/45 bg-cyan-500/12 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-200 hover:bg-cyan-500/22 cursor-pointer"
                      >
                        <Sparkles className="w-3 h-3" />
                        Send {preset.agent_persona}
                      </button>
                      {preset.stops[0]?.lat != null && preset.stops[0]?.lng != null && onFlyTo && (
                        <button
                          type="button"
                          onClick={() => onFlyTo(preset.stops[0].lat!, preset.stops[0].lng!, 9)}
                          className="rounded border border-white/12 bg-white/5 px-2 py-1.5 text-zinc-300 hover:text-white cursor-pointer"
                          title="Fly globe to destination"
                        >
                          <Globe className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: NYC CROWD & EXTERNAL AGENTS PORTAL */}
        {tab === 'crowd' && (
          <ExpeditionsAgentPortalTab onOpenBodyCamPip={openBodyCamPip} />
        )}

        {/* TAB 3: LIVE TRACKER & DELIVERED FIELD REPORT */}
        {tab === 'live' && (
          <div className="space-y-4">
            {!activeDoc ? (
              <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-8 text-center space-y-3">
                <Compass className="w-8 h-8 text-zinc-600 mx-auto" />
                <div className="text-sm font-medium text-zinc-300">No expedition selected yet</div>
                <p className="text-xs text-zinc-500">
                  Launch a new agent from the Dispatch tab or select one from All Expeditions.
                </p>
                <button
                  type="button"
                  onClick={() => setTab('dispatch')}
                  className="inline-flex items-center gap-1.5 rounded border border-cyan-400/50 bg-cyan-500/15 px-3 py-1.5 font-mono text-[10px] font-bold uppercase text-cyan-200 cursor-pointer"
                >
                  <Send className="w-3 h-3" /> Dispatch an Agent
                </button>
              </div>
            ) : (
              <>
                {/* Live Mission Status Card */}
                <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-4 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2 mb-1">
                        <span
                          className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${
                            activeDoc.status === 'completed'
                              ? 'bg-emerald-500/18 border border-emerald-400/50 text-emerald-200'
                              : activeDoc.status === 'failed'
                                ? 'bg-red-500/18 border border-red-400/50 text-red-200'
                                : 'bg-cyan-500/18 border border-cyan-400/50 text-cyan-200'
                          }`}
                        >
                          {activeDoc.status === 'running' || activeDoc.status === 'queued' ? (
                            <Loader2 className="w-3 h-3 animate-spin" />
                          ) : (
                            <CheckCircle2 className="w-3 h-3" />
                          )}
                          {activeDoc.status.toUpperCase()}
                        </span>
                        <span className="font-mono text-[10px] text-zinc-400">
                          AGENT: <strong className="text-white">{activeDoc.agent_name}</strong>
                        </span>
                        {sseConnected && activeDoc.status !== 'completed' && (
                          <span className="inline-flex items-center gap-1 font-mono text-[10px] text-emerald-300">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                            SSE LIVE
                          </span>
                        )}
                        {activeDoc.report?.field_verdict && (
                          <span className="rounded border border-amber-400/45 bg-amber-500/12 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-200">
                            {activeDoc.report.field_verdict}
                          </span>
                        )}
                      </div>
                      <h2 className="text-base font-bold text-white leading-snug">
                        {activeDoc.report?.headline || activeDoc.title}
                      </h2>
                      {activeDoc.report?.subtitle && (
                        <p className="text-xs text-zinc-400 mt-0.5">{activeDoc.report.subtitle}</p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {primaryDmTarget && (
                        <>
                          <a
                            href={buildExpeditionDarkMatterUrl(primaryDmTarget, { embed: false })}
                            target="_blank"
                            rel="noopener noreferrer"
                            data-testid="mission-inhabit-darkmatter-btn"
                            className="inline-flex items-center gap-1 rounded border border-violet-400/65 bg-violet-500/20 px-2.5 py-1 font-mono text-[10px] font-bold uppercase text-violet-100 hover:bg-violet-500/32 transition-colors"
                          >
                            <Sparkles className="w-3 h-3 text-violet-300" /> Inhabit Agent in 3D (DarkMatter)
                          </a>
                          <a
                            href={buildTagalongTownUrl(
                              primaryDmTarget.lat,
                              primaryDmTarget.lng,
                              primaryDmTarget.label,
                            )}
                            target="_blank"
                            rel="noopener noreferrer"
                            data-testid="mission-tagalong-town-btn"
                            className="inline-flex items-center gap-1 rounded border border-amber-400/55 bg-amber-500/12 px-2.5 py-1 font-mono text-[10px] font-bold uppercase text-amber-200 hover:bg-amber-500/24 transition-colors"
                          >
                            Tagalong Town ↗
                          </a>
                          <button
                            type="button"
                            data-testid="mission-bodycam-pip-btn"
                            onClick={() => openBodyCamPip(primaryDmTarget)}
                            className="inline-flex items-center gap-1 rounded border border-emerald-400/55 bg-emerald-500/15 px-2.5 py-1 font-mono text-[10px] font-bold uppercase text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
                          >
                            <Video className="w-3 h-3" /> Live 3D Body Cam (PiP)
                          </button>
                        </>
                      )}
                      {!standalone && (
                        <button
                          type="button"
                          data-testid="mission-follow-3d-btn"
                          onClick={() => {
                            dispatchFollowExpedition(activeDoc.expedition_id);
                            onClose?.();
                          }}
                          className="inline-flex items-center gap-1 rounded border border-cyan-400/55 bg-cyan-500/15 px-2 py-1 font-mono text-[10px] font-bold uppercase text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
                        >
                          <Camera className="w-3 h-3" /> Follow Agent (3D)
                        </button>
                      )}
                      {activeDoc.stops[0]?.lat != null && activeDoc.stops[0]?.lng != null && onFlyTo && (
                        <button
                          type="button"
                          onClick={() => onFlyTo(activeDoc.stops[0].lat!, activeDoc.stops[0].lng!, 8)}
                          className="inline-flex items-center gap-1 rounded border border-cyan-400/45 bg-cyan-500/12 px-2 py-1 font-mono text-[10px] text-cyan-200 hover:bg-cyan-500/22 cursor-pointer"
                        >
                          <Navigation className="w-3 h-3" /> Fly Globe
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => copyShareUrl(activeDoc.expedition_id)}
                        className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-2 py-1 font-mono text-[10px] text-zinc-200 hover:bg-white/10 cursor-pointer"
                      >
                        {copiedKey === activeDoc.expedition_id ? (
                          <Check className="w-3 h-3 text-emerald-400" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                        Share Link
                      </button>
                      {activeDoc.status === 'running' || activeDoc.status === 'queued' ? (
                        <button
                          type="button"
                          disabled={actionBusy}
                          onClick={() => void handleCancelExpedition(activeDoc.expedition_id)}
                          className="inline-flex items-center gap-1 rounded border border-red-400/50 bg-red-500/15 px-2 py-1 font-mono text-[10px] text-red-200 hover:bg-red-500/25 cursor-pointer"
                          title="Cancel running expedition"
                        >
                          <Square className="w-3 h-3" /> Cancel
                        </button>
                      ) : (
                        <button
                          type="button"
                          disabled={actionBusy}
                          onClick={() => void handleRetryPass(activeDoc.expedition_id)}
                          className="inline-flex items-center gap-1 rounded border border-amber-400/45 bg-amber-500/12 px-2 py-1 font-mono text-[10px] text-amber-200 hover:bg-amber-500/22 cursor-pointer"
                          title="Send the agent back for a fresh Return Pass (weather/sensor check)"
                        >
                          <RotateCcw className="w-3 h-3" /> Return Pass
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Progress Bar + Live Position */}
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between font-mono text-[10px]">
                      <span className="text-zinc-300">
                        {activeDoc.current_position?.status_label || `Phase: ${activeDoc.phase}`}
                      </span>
                      <span className="font-bold text-cyan-300">{activeDoc.progress_pct}%</span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-white/10 overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-500 ${
                          activeDoc.status === 'completed'
                            ? 'bg-emerald-400'
                            : activeDoc.phase === 'weather_hold'
                              ? 'bg-amber-400'
                              : 'bg-cyan-400'
                        }`}
                        style={{ width: `${activeDoc.progress_pct}%` }}
                      />
                    </div>
                  </div>

                  {/* 8-Stage Pipeline Stepper */}
                  <div className="grid grid-cols-4 sm:grid-cols-8 gap-1 pt-1">
                    {PIPELINE_STAGES.map((st) => {
                      const done = activeDoc.progress_pct >= st.minPct && (activeDoc.status === 'completed' || activeDoc.progress_pct > st.minPct);
                      const current = activeDoc.phase === st.id || (activeDoc.phase === 'weather_hold' && st.id === 'weather_recon');
                      return (
                        <div
                          key={st.id}
                          className={`rounded border px-1.5 py-1 text-center font-mono text-[9px] truncate ${
                            done
                              ? 'border-emerald-500/45 bg-emerald-500/12 text-emerald-200'
                              : current
                                ? 'border-cyan-400/70 bg-cyan-500/20 text-cyan-100 animate-pulse'
                                : 'border-white/8 bg-[#07080B] text-zinc-500'
                          }`}
                        >
                          {st.label}
                        </div>
                      );
                    })}
                  </div>
                    {/* Parallel Sub-Scout Status Badges (when live) */}
                    {(activeDoc.status === 'running' || activeDoc.status === 'queued') &&
                      Object.keys(liveSubAgents).length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5 pt-1">
                          <span className="font-mono text-[9px] uppercase tracking-wider text-zinc-500">
                            SUB-SCOUTS:
                          </span>
                          {Object.entries(liveSubAgents).map(([k, v]) => (
                            <span
                              key={k}
                              className={`rounded-full border px-2 py-0.5 font-mono text-[9px] uppercase ${
                                v.status === 'active'
                                  ? 'border-cyan-400/70 bg-cyan-500/18 text-cyan-200 animate-pulse'
                                  : v.status === 'done'
                                    ? 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200'
                                    : 'border-white/15 bg-white/5 text-zinc-400'
                              }`}
                            >
                              {k}: {v.status}
                              {v.summary ? ` · ${v.summary}` : ''}
                            </span>
                          ))}
                        </div>
                      )}
                </div>

                {/* LIVE AGENT COMMS: MID-MISSION STEER OR GROUNDED REPORT Q&A */}
                <div
                  data-testid="expedition-steer-ask-bar"
                  className="rounded-lg border border-cyan-500/30 bg-[#0C0E13] p-3.5 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 font-mono text-[10px] font-bold tracking-[0.16em] uppercase text-cyan-300">
                      <MessageSquare className="w-3.5 h-3.5" />
                      {activeDoc.status === 'running' || activeDoc.status === 'queued'
                        ? `LIVE AGENT COMMS · STEER ${activeDoc.agent_name.toUpperCase()} MID-MISSION`
                        : `ASK ${activeDoc.agent_name.toUpperCase()} · EVIDENCE-GROUNDED FIELD Q&A`}
                    </div>
                    <span className="font-mono text-[9px] text-zinc-500">
                      {activeDoc.status === 'running' || activeDoc.status === 'queued'
                        ? 'POST /steer · live directive + AitherSearch probe'
                        : 'POST /ask · sovereign aitherzeal-35b'}
                    </span>
                  </div>

                  <form onSubmit={(e) => void handleSteerOrAsk(e)} className="flex gap-2">
                    <input
                      type="text"
                      data-testid="expedition-comms-input"
                      value={commsInput}
                      onChange={(e) => setCommsInput(e.target.value)}
                      placeholder={
                        activeDoc.status === 'running' || activeDoc.status === 'queued'
                          ? 'Send mid-mission steering directive (e.g. Check bridge clearance & local transit)…'
                          : 'Ask a follow-up question grounded in this expedition’s evidence…'
                      }
                      className="flex-1 rounded border border-white/15 bg-[#07080B] px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
                    />
                    <button
                      type="submit"
                      data-testid="expedition-comms-submit"
                      disabled={commsBusy || !commsInput.trim()}
                      className="inline-flex items-center gap-1.5 rounded border border-cyan-400/60 bg-cyan-500/20 px-3.5 py-2 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50 cursor-pointer"
                    >
                      {commsBusy ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Send className="w-3.5 h-3.5" />
                      )}
                      {activeDoc.status === 'running' || activeDoc.status === 'queued'
                        ? 'Steer'
                        : 'Ask'}
                    </button>
                  </form>

                  {/* Quick 1-click starter questions when completed */}
                  {activeDoc.status !== 'running' && activeDoc.status !== 'queued' && (
                    <div className="flex flex-wrap gap-1.5">
                      {[
                        'What stood out most in satellite & visual recon?',
                        'Summarize live flights, sensors & weather',
                        'How does human engineering compare to nature here?',
                      ].map((q) => (
                        <button
                          key={q}
                          type="button"
                          disabled={commsBusy}
                          onClick={() => void handleSteerOrAsk(undefined, q)}
                          className="rounded-full border border-white/12 bg-white/5 px-2.5 py-0.5 text-[10px] text-zinc-300 hover:border-cyan-400/50 hover:text-cyan-200 cursor-pointer"
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  )}

                  {/* Active Steering Directives Feed */}
                  {(activeDoc.steering_directives?.length || 0) > 0 && (
                    <div className="space-y-1.5 border-t border-white/10 pt-2.5">
                      <div className="font-mono text-[9px] font-bold uppercase tracking-wider text-amber-300">
                        Injected Mid-Mission Directives ({activeDoc.steering_directives!.length})
                      </div>
                      {activeDoc.steering_directives!.map((dir, i) => (
                        <div
                          key={dir.id || i}
                          className="rounded border border-amber-400/30 bg-amber-950/15 px-2.5 py-2 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-amber-100">{dir.instruction}</span>
                            {dir.ts && (
                              <span className="font-mono text-[9px] text-zinc-500 shrink-0">
                                {dir.ts.slice(11, 19)}Z
                              </span>
                            )}
                          </div>
                          {(dir.probe_results?.length || 0) > 0 && (
                            <div className="text-[10px] text-zinc-400 space-y-0.5">
                              {dir.probe_results!.slice(0, 2).map((pr, idx) => (
                                <div key={idx} className="truncate">
                                  • {pr.title || pr.snippet}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Grounded Q&A History Thread */}
                  {(activeDoc.qa_history?.length || 0) > 0 && (
                    <div className="space-y-2 border-t border-white/10 pt-2.5 max-h-64 overflow-y-auto pr-1">
                      <div className="font-mono text-[9px] font-bold uppercase tracking-wider text-emerald-300">
                        Grounded Q&amp;A Thread ({activeDoc.qa_history!.length})
                      </div>
                      {activeDoc.qa_history!.map((qa, i) => (
                        <div
                          key={qa.id || i}
                          className="rounded border border-white/10 bg-[#07080B] p-2.5 space-y-1.5"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="text-xs font-semibold text-cyan-200">
                              Q: {qa.question}
                            </div>
                            {qa.model && (
                              <span className="font-mono text-[9px] text-zinc-500 shrink-0">
                                {qa.model}
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-zinc-200 leading-relaxed whitespace-pre-line">
                            {qa.answer}
                          </p>
                          {(qa.citations?.length || 0) > 0 && (
                            <div className="flex flex-wrap gap-1 pt-0.5">
                              {qa.citations!.map((cit, ci) => (
                                <span
                                  key={ci}
                                  className="rounded border border-emerald-400/30 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[9px] text-emerald-200"
                                >
                                  {cit}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Live Chronological Agent Feed */}
                <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5">
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono text-[10px] font-bold tracking-[0.16em] uppercase text-zinc-400">
                      LIVE AGENT TELEMETRY LOG ({liveEvents.length} EVENTS)
                    </span>
                    <span className="font-mono text-[10px] text-zinc-500">
                      ID: {activeDoc.expedition_id}
                    </span>
                  </div>
                  <div className="max-h-52 overflow-y-auto space-y-1 font-mono text-[11px] pr-1">
                    {liveEvents.map((ev) => (
                      <div
                        key={ev.seq}
                        className={`flex items-start gap-2 rounded px-2 py-1 ${
                          ev.event_type === 'weather_hold'
                            ? 'bg-amber-500/12 border border-amber-500/35 text-amber-200'
                            : ev.event_type === 'report_ready'
                              ? 'bg-emerald-500/12 border border-emerald-500/35 text-emerald-200'
                              : 'bg-[#07080B]/80 text-zinc-300'
                        }`}
                      >
                        <span className="text-zinc-500 shrink-0">{ev.ts.slice(11, 19)}Z</span>
                        <span className="text-cyan-400 shrink-0 w-10 text-right">{ev.progress_pct}%</span>
                        <span className="text-zinc-400 shrink-0 uppercase text-[10px]">[{ev.phase}]</span>
                        <span className="flex-1 break-words">{ev.message}</span>
                      </div>
                    ))}
                    <div ref={logEndRef} />
                  </div>
                </div>

                {/* DELIVERED REPORT SECTION */}
                {activeDoc.report && activeDoc.report.executive_dispatch && (
                  <div className="space-y-4">
                    {/* Download & Delivery Action Strip */}
                    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-950/15 p-3">
                      <a
                        href={`${API_BASE}/api/expeditions/${encodeURIComponent(activeDoc.expedition_id)}/report.html`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 rounded border border-cyan-400/50 bg-cyan-500/15 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase text-cyan-100 hover:bg-cyan-500/25"
                      >
                        <ExternalLink className="w-3.5 h-3.5" /> Full HTML Report
                      </a>
                      <a
                        href={`${API_BASE}/api/expeditions/${encodeURIComponent(activeDoc.expedition_id)}/report.md`}
                        download={`${activeDoc.expedition_id}-report.md`}
                        className="inline-flex items-center gap-1.5 rounded border border-white/15 bg-white/5 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase text-zinc-200 hover:bg-white/10"
                      >
                        <FileText className="w-3.5 h-3.5" /> Markdown (.md)
                      </a>
                      <a
                        href={`${API_BASE}/api/expeditions/${encodeURIComponent(activeDoc.expedition_id)}/package.zip`}
                        download={`${activeDoc.expedition_id}-expedition.zip`}
                        className="inline-flex items-center gap-1.5 rounded border border-emerald-400/50 bg-emerald-500/15 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase text-emerald-200 hover:bg-emerald-500/25"
                      >
                        <Package className="w-3.5 h-3.5" /> Sealed ZIP ({Math.round((activeDoc.package_zip_bytes || 0) / 1024)} KB)
                      </a>
                      <button
                        type="button"
                        data-testid="expedition-publish-openaw-btn"
                        disabled={openAwBusy}
                        onClick={() => {
                          setOpenAwPanelOpen(true);
                          if (!openAwResult) {
                            void handlePublishExpeditionOpenAw(activeDoc.expedition_id);
                          }
                        }}
                        className="inline-flex items-center gap-1.5 rounded border border-violet-400/60 bg-violet-500/18 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase text-violet-100 hover:bg-violet-500/30 cursor-pointer"
                      >
                        {openAwBusy ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <ExternalLink className="w-3.5 h-3.5" />
                        )}
                        Publish to openAW
                      </button>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => void handlePromoteDossier(activeDoc.expedition_id)}
                        className="inline-flex items-center gap-1.5 rounded border border-red-400/45 bg-red-500/12 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase text-red-200 hover:bg-red-500/22 cursor-pointer"
                      >
                        <FileLock2 className="w-3.5 h-3.5" /> Promote to IMF Dead-Drop
                      </button>
                      {activeDoc.awseal?.key_id && (
                        <span className="ml-auto inline-flex items-center gap-1 font-mono text-[10px] text-emerald-300">
                          <ShieldCheck className="w-3.5 h-3.5" />
                          awseal {activeDoc.awseal.key_id}
                        </span>
                      )}
                    </div>

                    {/* Publish to openAW Inline Panel */}
                    {openAwPanelOpen && (
                      <div
                        data-testid="expedition-openaw-panel"
                        className="rounded-lg border border-violet-400/45 bg-[#0B0D18] p-3.5 space-y-2.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-violet-200">
                            PUBLISH VERIFIED EXPEDITION TO OPENAW.ORG
                          </span>
                          <button
                            type="button"
                            onClick={() => setOpenAwPanelOpen(false)}
                            className="text-zinc-400 hover:text-white cursor-pointer"
                            aria-label="Close openAW publish panel"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </div>
                        <div className="flex flex-col sm:flex-row gap-2">
                          <input
                            type="password"
                            data-testid="expedition-openaw-pat-input"
                            value={openAwPat}
                            onChange={(e) => setOpenAwPat(e.target.value)}
                            placeholder="Optional openAW PAT (oaw_pat_...) for direct live post"
                            className="flex-1 rounded border border-white/15 bg-[#07080B] px-2.5 py-1.5 font-mono text-xs text-white placeholder:text-zinc-500 focus:border-violet-400/60 focus:outline-none"
                          />
                          <button
                            type="button"
                            disabled={openAwBusy}
                            onClick={() => void handlePublishExpeditionOpenAw(activeDoc.expedition_id)}
                            className="inline-flex items-center justify-center gap-1.5 rounded border border-violet-400/70 bg-violet-500/22 px-3 py-1.5 font-mono text-[10px] font-bold uppercase text-violet-100 hover:bg-violet-500/35 disabled:opacity-50 cursor-pointer"
                          >
                            {openAwBusy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                            {openAwPat.trim() ? 'Publish Live to openAW' : 'Stage Report for openAW'}
                          </button>
                        </div>
                        {openAwResult?.error && (
                          <div className="text-xs text-red-300">{openAwResult.error}</div>
                        )}
                        {openAwResult?.mode === 'published' && openAwResult.threadUrl && (
                          <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-emerald-400/45 bg-emerald-950/25 px-3 py-2 text-xs text-emerald-200">
                            <span>✓ Expedition thread published live on openAW!</span>
                            <a
                              href={openAwResult.threadUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="font-mono text-[10px] font-bold underline text-cyan-200"
                            >
                              View Thread on openaw.org ↗
                            </a>
                          </div>
                        )}
                        {openAwResult?.mode === 'staged' && (
                          <div className="space-y-2 rounded border border-white/10 bg-[#07080B] p-2.5">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-[11px] text-zinc-300">
                                {openAwResult.note ||
                                  'Verified Markdown staged — copy and post directly to openAW World Expeditions.'}
                              </span>
                              <div className="flex items-center gap-1.5">
                                <button
                                  type="button"
                                  onClick={() => {
                                    try {
                                      void navigator.clipboard?.writeText(
                                        openAwResult.bodyMarkdown || '',
                                      );
                                    } catch {
                                      /* ignore */
                                    }
                                    setOpenAwCopied(true);
                                    window.setTimeout(() => setOpenAwCopied(false), 2000);
                                  }}
                                  className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-2 py-1 font-mono text-[10px] text-zinc-100 hover:bg-white/10 cursor-pointer"
                                >
                                  {openAwCopied ? (
                                    <Check className="w-3 h-3 text-emerald-400" />
                                  ) : (
                                    <Copy className="w-3 h-3" />
                                  )}
                                  {openAwCopied ? 'Copied!' : 'Copy Markdown'}
                                </button>
                                <a
                                  href={
                                    openAwResult.projectUrl ||
                                    'https://www.openaw.org/p/world-expeditions'
                                  }
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-1 rounded border border-violet-400/60 bg-violet-500/20 px-2.5 py-1 font-mono text-[10px] font-bold text-violet-100 hover:bg-violet-500/32"
                                >
                                  Open openaw.org ↗
                                </a>
                              </div>
                            </div>
                            {openAwResult.bodyMarkdown && (
                              <pre className="max-h-36 overflow-auto rounded bg-[#0C0E13] p-2 font-mono text-[10px] text-zinc-300 whitespace-pre-wrap">
                                {openAwResult.bodyMarkdown}
                              </pre>
                            )}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Spoken Dispatch Audio */}
                    {activeDoc.has_audio && (
                      <div className="rounded-lg border border-cyan-500/30 bg-[#0C0E13] p-3">
                        <div className="flex items-center gap-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-300 mb-2">
                          <Volume2 className="w-3.5 h-3.5" /> Spoken Field Dispatch (chatterbox:aither)
                        </div>
                        <audio
                          controls
                          preload="none"
                          src={`${API_BASE}/api/expeditions/${encodeURIComponent(activeDoc.expedition_id)}/audio`}
                          className="w-full h-9"
                        />
                      </div>
                    )}

                    {/* 5-Axis Field Scorecard */}
                    {activeDoc.report.scores && (
                      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                        {(
                          [
                            ['overall_wonder', 'WONDER', '#22d3ee'],
                            ['engineering_audacity', 'ENGINEERING', '#f59e0b'],
                            ['natural_drama', 'NATURE', '#10b981'],
                            ['remoteness', 'REMOTENESS', '#a78bfa'],
                            ['live_activity', 'LIVE SENSORS', '#38bdf8'],
                          ] as const
                        ).map(([k, label, color]) => {
                          const val = Number(activeDoc.report?.scores?.[k] || 0);
                          return (
                            <div
                              key={k}
                              className="rounded border border-white/10 bg-[#0C0E13] p-2.5"
                            >
                              <div className="flex items-center justify-between font-mono text-[10px] mb-1.5">
                                <span className="text-zinc-400">{label}</span>
                                <strong style={{ color }}>{val}</strong>
                              </div>
                              <div className="h-1.5 w-full rounded-full bg-white/10 overflow-hidden">
                                <div
                                  className="h-full rounded-full"
                                  style={{ width: `${val}%`, backgroundColor: color }}
                                />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {/* Narrative Briefing Cards */}
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5">
                        <div className="font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-300 mb-1.5">
                          Executive Field Dispatch
                        </div>
                        <p className="text-xs text-zinc-200 leading-relaxed whitespace-pre-line">
                          {activeDoc.report.executive_dispatch}
                        </p>
                      </div>
                      <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5">
                        <div className="font-mono text-[10px] font-bold uppercase tracking-wider text-amber-300 mb-1.5">
                          Human Engineering vs. Nature
                        </div>
                        <p className="text-xs text-zinc-200 leading-relaxed whitespace-pre-line">
                          {activeDoc.report.human_vs_nature}
                        </p>
                      </div>
                      <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5">
                        <div className="font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-300 mb-1.5">
                          Weather & Return-Pass Journal
                        </div>
                        <p className="text-xs text-zinc-200 leading-relaxed whitespace-pre-line">
                          {activeDoc.report.weather_story}
                        </p>
                      </div>
                    </div>

                    {/* Vision AI & Satellite Capture Section */}
                    {(visionCaptureSummary.satellites.length > 0 ||
                      visionCaptureSummary.notes.length > 0 ||
                      visionCaptureSummary.cctvs.length > 0) && (
                      <div
                        data-testid="expedition-vision-satellite-section"
                        className="rounded-lg border border-cyan-500/30 bg-[#0C0E13] p-3.5 space-y-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-300">
                            <Eye className="w-3.5 h-3.5" />
                            Vision AI &amp; Satellite Capture (aither-vision · ESRI World Imagery)
                          </div>
                          <span className="font-mono text-[9px] text-zinc-500">
                            {visionCaptureSummary.satellites.length} SAT ·{' '}
                            {visionCaptureSummary.cctvs.length} CCTV ·{' '}
                            {visionCaptureSummary.notes.length} VISION NOTES
                          </span>
                        </div>

                        {/* Satellite Tiles */}
                        {visionCaptureSummary.satellites.length > 0 && (
                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                            {visionCaptureSummary.satellites.map((sat, idx) => (
                              <div
                                key={idx}
                                className="rounded border border-white/10 bg-[#07080B] overflow-hidden"
                              >
                                <div className="grid grid-cols-2 gap-0.5 bg-black">
                                  <a
                                    href={sat.tileUrl}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="relative block"
                                    title="Open high-res ESRI satellite tile"
                                  >
                                    {/* eslint-disable-next-line @next/next/no-img-element */}
                                    <img
                                      src={sat.tileUrl}
                                      alt={`Satellite close-up of ${sat.stopName}`}
                                      loading="lazy"
                                      className="h-32 w-full object-cover"
                                    />
                                    <span className="absolute bottom-1 left-1 rounded bg-black/75 px-1.5 py-0.5 font-mono text-[8.5px] text-cyan-200">
                                      Z{sat.zoom ?? 16} CLOSE
                                    </span>
                                  </a>
                                  {sat.wideUrl ? (
                                    <a
                                      href={sat.wideUrl}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="relative block"
                                      title="Open wide-area ESRI satellite tile"
                                    >
                                      {/* eslint-disable-next-line @next/next/no-img-element */}
                                      <img
                                        src={sat.wideUrl}
                                        alt={`Wide satellite view of ${sat.stopName}`}
                                        loading="lazy"
                                        className="h-32 w-full object-cover"
                                      />
                                      <span className="absolute bottom-1 left-1 rounded bg-black/75 px-1.5 py-0.5 font-mono text-[8.5px] text-emerald-200">
                                        WIDE CONTEXT
                                      </span>
                                    </a>
                                  ) : (
                                    <div className="flex items-center justify-center h-32 bg-[#090B0F] font-mono text-[9px] text-zinc-500">
                                      <Satellite className="w-4 h-4 mr-1 text-cyan-400" />
                                      ORBITAL LOCK
                                    </div>
                                  )}
                                </div>
                                <div className="px-2.5 py-1.5 flex items-center justify-between gap-2 font-mono text-[9.5px]">
                                  <span className="text-zinc-200 truncate">{sat.stopName}</span>
                                  <span className="text-zinc-500 shrink-0">
                                    {sat.provider || 'ESRI World Imagery'}
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}

                        {/* Aither-Vision Observations */}
                        {visionCaptureSummary.notes.length > 0 && (
                          <div className="space-y-2">
                            <div className="font-mono text-[9.5px] font-bold uppercase tracking-wider text-violet-300">
                              Aither-Vision AI Observations
                            </div>
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                              {visionCaptureSummary.notes.map((vn, idx) => (
                                <div
                                  key={idx}
                                  className="rounded border border-violet-400/25 bg-[#07080B] p-2.5 flex gap-2.5"
                                >
                                  {vn.image_url && (
                                    <a
                                      href={vn.image_url}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="shrink-0"
                                    >
                                      {/* eslint-disable-next-line @next/next/no-img-element */}
                                      <img
                                        src={vn.image_url}
                                        alt={vn.title || 'Vision frame'}
                                        loading="lazy"
                                        className="h-14 w-14 rounded object-cover border border-white/10"
                                      />
                                    </a>
                                  )}
                                  <div className="min-w-0 flex-1 space-y-1">
                                    <div className="flex flex-wrap items-center gap-1.5">
                                      <span className="rounded bg-violet-500/20 border border-violet-400/40 px-1.5 py-0.5 font-mono text-[8.5px] uppercase text-violet-200">
                                        {vn.source_type || 'vision'}
                                      </span>
                                      {vn.verified && (
                                        <span className="rounded bg-emerald-500/15 border border-emerald-400/40 px-1.5 py-0.5 font-mono text-[8.5px] uppercase text-emerald-200">
                                          VERIFIED
                                        </span>
                                      )}
                                      <span className="font-mono text-[9px] text-zinc-500 truncate">
                                        {vn.title || vn.stopName}
                                      </span>
                                    </div>
                                    <p className="text-[11px] text-zinc-200 leading-relaxed">
                                      {vn.observation}
                                    </p>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Nearest Live CCTV Previews */}
                        {visionCaptureSummary.cctvs.length > 0 && (
                          <div className="space-y-1.5">
                            <div className="font-mono text-[9.5px] font-bold uppercase tracking-wider text-emerald-300">
                              Nearest Live ShadowBroker CCTV Feeds
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {visionCaptureSummary.cctvs.map((cam, idx) => (
                                <a
                                  key={idx}
                                  href={cam.url || '#'}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="inline-flex items-center gap-1.5 rounded border border-white/12 bg-[#07080B] px-2.5 py-1 font-mono text-[10px] text-zinc-200 hover:border-cyan-400/50 hover:text-cyan-200"
                                >
                                  <Video className="w-3 h-3 text-emerald-400 shrink-0" />
                                  <span className="truncate max-w-[200px]">{cam.name}</span>
                                  <span className="text-zinc-500">{cam.dist_km}km</span>
                                </a>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Visual Evidence Photo Gallery */}
                    {allPhotos.length > 0 && (
                      <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5 space-y-2.5">
                        <div className="flex items-center gap-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-zinc-400">
                          <Camera className="w-3.5 h-3.5 text-cyan-400" />
                          Captured Visual Field Evidence ({allPhotos.length})
                        </div>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                          {allPhotos.slice(0, 8).map((ph, idx) => (
                            <a
                              key={idx}
                              href={ph.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="group overflow-hidden rounded border border-white/10 bg-[#07080B] hover:border-cyan-400/50"
                            >
                              {/* eslint-disable-next-line @next/next/no-img-element */}
                              <img
                                src={ph.thumb_url || ph.url}
                                alt={ph.title}
                                loading="lazy"
                                className="h-28 w-full object-cover group-hover:scale-105 transition-transform duration-300"
                              />
                              <div className="p-1.5">
                                <div className="text-[10px] font-medium text-zinc-200 truncate">
                                  {ph.title}
                                </div>
                                <div className="font-mono text-[9px] text-zinc-500 truncate">
                                  {ph.source}
                                </div>
                              </div>
                            </a>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Chapters & Highlights */}
                    {(activeDoc.report.chapters?.length || 0) > 0 && (
                      <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5 space-y-3">
                        <div className="font-mono text-[10px] font-bold uppercase tracking-wider text-zinc-400">
                          Field Chapters · Synthesis: {activeDoc.report.synthesis_model}
                        </div>
                        <div className="space-y-2.5">
                          {activeDoc.report.chapters!.map((ch, idx) => (
                            <div
                              key={idx}
                              className="border-l-2 border-cyan-400/50 pl-3 py-0.5"
                            >
                              <div className="font-mono text-[11px] font-bold text-cyan-200">
                                {ch.title}
                              </div>
                              <p className="text-xs text-zinc-300 mt-0.5 leading-relaxed">
                                {ch.body}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Per-Stop Live Reconnaissance Cards */}
                <div className="space-y-3">
                  {(activeDoc.stops || []).map((st, idx) => {
                    const c = st.sensors?.counts || {};
                    const w = st.weather || {};
                    return (
                      <div
                        key={idx}
                        className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5 space-y-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <div className="font-mono text-[10px] text-cyan-400">
                              STOP {idx + 1} · {st.country || 'EARTH'} ·{' '}
                              {st.lat != null && st.lng != null
                                ? `${st.lat.toFixed(4)}, ${st.lng.toFixed(4)}`
                                : 'Geocoding…'}
                            </div>
                            <div className="text-sm font-semibold text-white">
                              {st.display_name || st.query}
                            </div>
                          </div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            {w.weather_hold_triggered ? (
                              <span className="inline-flex items-center gap-1 rounded border border-amber-400/50 bg-amber-500/15 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-200">
                                <CloudRain className="w-3 h-3" /> WEATHER HOLD → PASS {st.pass_count}
                              </span>
                            ) : (
                              <span className="rounded border border-emerald-400/40 bg-emerald-500/12 px-2 py-0.5 font-mono text-[10px] text-emerald-200">
                                PASS {st.pass_count} · {w.condition || st.status.toUpperCase()}
                              </span>
                            )}
                            {st.lat != null && st.lng != null && (
                              <>
                                <a
                                  href={buildExpeditionDarkMatterUrl(
                                    {
                                      expeditionId: activeDoc.expedition_id,
                                      lat: st.lat,
                                      lng: st.lng,
                                      twin: normalizeExpeditionTwin(activeDoc.agent_persona),
                                      agentName: activeDoc.agent_name,
                                      label: st.display_name || st.query,
                                      accentColor: activeDoc.agent_color,
                                    },
                                    { embed: false },
                                  )}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  data-testid={`stop-${idx}-inhabit-darkmatter-btn`}
                                  className="inline-flex items-center gap-1 rounded border border-violet-400/65 bg-violet-500/20 px-2 py-0.5 font-mono text-[10px] font-bold text-violet-100 hover:bg-violet-500/32"
                                >
                                  <Sparkles className="w-3 h-3 text-violet-300" />
                                  Inhabit Agent in 3D (DarkMatter)
                                </a>
                                <a
                                  href={buildTagalongTownUrl(
                                    st.lat,
                                    st.lng,
                                    st.display_name || st.query,
                                  )}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  data-testid={`stop-${idx}-tagalong-town-btn`}
                                  className="inline-flex items-center gap-1 rounded border border-amber-400/50 bg-amber-500/12 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-200 hover:bg-amber-500/24"
                                >
                                  Tagalong Town ↗
                                </a>
                                <button
                                  type="button"
                                  data-testid={`stop-${idx}-bodycam-pip-btn`}
                                  onClick={() =>
                                    openBodyCamPip({
                                      expeditionId: activeDoc.expedition_id,
                                      lat: st.lat!,
                                      lng: st.lng!,
                                      twin: normalizeExpeditionTwin(activeDoc.agent_persona),
                                      agentName: activeDoc.agent_name,
                                      label: st.display_name || st.query,
                                      accentColor: activeDoc.agent_color,
                                    })
                                  }
                                  className="inline-flex items-center gap-1 rounded border border-emerald-400/55 bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] font-bold text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
                                >
                                  <Video className="w-3 h-3" />
                                  Live 3D Body Cam (PiP)
                                </button>
                              </>
                            )}
                            {st.lat != null && st.lng != null && onFlyTo && (
                              <button
                                type="button"
                                onClick={() => onFlyTo(st.lat!, st.lng!, 11)}
                                className="rounded border border-white/15 bg-white/5 px-2 py-0.5 font-mono text-[10px] text-zinc-200 hover:text-white cursor-pointer"
                              >
                                <MapPin className="w-3 h-3 inline mr-1" />
                                Zoom
                              </button>
                            )}
                          </div>
                        </div>

                        {/* Telemetry Strip */}
                        <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 rounded border border-white/8 bg-[#07080B] p-2.5 font-mono text-[10px]">
                          <div>
                            <div className="text-zinc-500">TEMP / WIND</div>
                            <div className="text-white font-semibold flex items-center gap-1">
                              <Wind className="w-3 h-3 text-cyan-400" />
                              {w.temp_c != null ? `${w.temp_c}°C` : '—'} · {w.wind_kmh != null ? `${w.wind_kmh}km/h` : '—'}
                            </div>
                          </div>
                          <div>
                            <div className="text-zinc-500">CLOUDS / VIS</div>
                            <div className="text-white font-semibold">
                              {w.cloud_cover_pct != null ? `${w.cloud_cover_pct}%` : '—'} · {w.visibility_km != null ? `${w.visibility_km}km` : '—'}
                            </div>
                          </div>
                          <div>
                            <div className="text-zinc-500">AIRSPACE</div>
                            <div className="text-white font-semibold flex items-center gap-1">
                              <Plane className="w-3 h-3 text-sky-400" />
                              {(c.commercial_flights || 0) + (c.military_flights || 0)} flights
                            </div>
                          </div>
                          <div>
                            <div className="text-zinc-500">LIVE CCTV</div>
                            <div className="text-white font-semibold">{c.cctv || 0} cams</div>
                          </div>
                          <div>
                            <div className="text-zinc-500">SATELLITES</div>
                            <div className="text-white font-semibold">{c.satellites || 0} overhead</div>
                          </div>
                          <div>
                            <div className="text-zinc-500">LANDMARKS</div>
                            <div className="text-white font-semibold">{(st.landmarks || []).length} mapped</div>
                          </div>
                        </div>

                        {/* Landmarks & Web Sources */}
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                          <div>
                            <div className="font-mono text-[10px] uppercase tracking-wider text-zinc-400 mb-1">
                              Ground Landmarks & POIs
                            </div>
                            <ul className="space-y-1">
                              {(st.landmarks || []).slice(0, 6).map((lm, i) => (
                                <li
                                  key={i}
                                  className="flex items-center justify-between gap-2 border-b border-white/5 pb-1"
                                >
                                  <span className="text-zinc-200 truncate">{lm.name}</span>
                                  <span className="font-mono text-[10px] text-zinc-500 shrink-0">
                                    {lm.category}
                                    {lm.dist_km != null ? ` · ${lm.dist_km}km` : ''}
                                  </span>
                                </li>
                              ))}
                              {(st.landmarks || []).length === 0 && (
                                <li className="text-zinc-500 text-[11px]">Scanning ground points…</li>
                              )}
                            </ul>
                          </div>
                          <div>
                            <div className="font-mono text-[10px] uppercase tracking-wider text-zinc-400 mb-1">
                              Eyewitness & Web Sources
                            </div>
                            <ul className="space-y-1">
                              {(st.web_intel || []).slice(0, 4).map((wi, i) => (
                                <li key={i} className="border-b border-white/5 pb-1">
                                  <a
                                    href={wi.url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="text-cyan-300 hover:underline font-medium block truncate"
                                  >
                                    {wi.title}
                                  </a>
                                  <div className="text-[10px] text-zinc-400 line-clamp-1">
                                    {wi.snippet}
                                  </div>
                                </li>
                              ))}
                              {(st.web_intel || []).length === 0 && (
                                <li className="text-zinc-500 text-[11px]">Gathering web sources…</li>
                              )}
                            </ul>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </div>
        )}

        {/* TAB 3: ALL EXPEDITIONS LEDGER */}
        {tab === 'ledger' && (
          <div className="space-y-2.5">
            {expeditions.length === 0 ? (
              <div className="rounded-lg border border-white/10 bg-[#0C0E13] p-8 text-center text-xs text-zinc-400">
                No expeditions dispatched yet. Click Dispatch Agent to send your first explorer!
              </div>
            ) : (
              expeditions.map((exp) => (
                <div
                  key={exp.expedition_id}
                  className="rounded-lg border border-white/10 bg-[#0C0E13] p-3.5 hover:border-cyan-400/40 transition-colors"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5 mb-1">
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase ${
                            exp.status === 'completed'
                              ? 'bg-emerald-500/18 text-emerald-200 border border-emerald-400/40'
                              : exp.status === 'failed'
                                ? 'bg-red-500/18 text-red-200 border border-red-400/40'
                                : 'bg-cyan-500/18 text-cyan-200 border border-cyan-400/40'
                          }`}
                        >
                          {exp.status} · {exp.progress_pct}%
                        </span>
                        <span className="font-mono text-[10px] text-zinc-400">
                          {exp.agent_name} · {exp.stop_count} {exp.stop_count === 1 ? 'stop' : 'stops'}
                        </span>
                        {(exp.weather_hold_count || 0) > 0 && (
                          <span className="rounded border border-amber-400/45 bg-amber-500/12 px-1.5 py-0.5 font-mono text-[9px] text-amber-200">
                            WEATHER RETURN PASS
                          </span>
                        )}
                        {exp.overall_wonder != null && (
                          <span className="font-mono text-[10px] text-cyan-300">
                            WONDER {exp.overall_wonder}/100
                          </span>
                        )}
                      </div>
                      <div className="text-sm font-semibold text-white truncate">
                        {exp.headline || exp.title}
                      </div>
                      <div className="font-mono text-[10px] text-zinc-500 mt-0.5">
                        {exp.expedition_id} · {exp.created_at}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedId(exp.expedition_id);
                          setTab('live');
                        }}
                        className="inline-flex items-center gap-1 rounded border border-cyan-400/50 bg-cyan-500/15 px-2.5 py-1 font-mono text-[10px] font-bold uppercase text-cyan-100 hover:bg-cyan-500/25 cursor-pointer"
                      >
                        {exp.status === 'completed' ? (
                          <FileCheck2 className="w-3 h-3" />
                        ) : (
                          <Radio className="w-3 h-3" />
                        )}
                        {exp.status === 'completed' ? 'Report' : 'Watch'}
                      </button>
                      {exp.stops_preview[0]?.lat != null && exp.stops_preview[0]?.lng != null && (
                        <>
                          <a
                            href={buildExpeditionDarkMatterUrl(
                              {
                                expeditionId: exp.expedition_id,
                                lat: exp.stops_preview[0].lat,
                                lng: exp.stops_preview[0].lng,
                                twin: normalizeExpeditionTwin(exp.agent_persona),
                                agentName: exp.agent_name,
                                label: exp.stops_preview[0].display_name || exp.destination_label || exp.title,
                                accentColor: exp.agent_color,
                              },
                              { embed: false },
                            )}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="rounded border border-violet-400/50 bg-violet-500/15 p-1.5 text-violet-200 hover:bg-violet-500/25"
                            title="Inhabit Agent in 3D (DarkMatter)"
                          >
                            <Sparkles className="w-3.5 h-3.5" />
                          </a>
                          <button
                            type="button"
                            onClick={() =>
                              openBodyCamPip({
                                expeditionId: exp.expedition_id,
                                lat: exp.stops_preview[0].lat!,
                                lng: exp.stops_preview[0].lng!,
                                twin: normalizeExpeditionTwin(exp.agent_persona),
                                agentName: exp.agent_name,
                                label: exp.stops_preview[0].display_name || exp.destination_label || exp.title,
                                accentColor: exp.agent_color,
                              })
                            }
                            className="rounded border border-emerald-400/50 bg-emerald-500/15 p-1.5 text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
                            title="Live 3D Body Cam (PiP)"
                          >
                            <Video className="w-3.5 h-3.5" />
                          </button>
                        </>
                      )}
                      {exp.stops_preview[0]?.lat != null && exp.stops_preview[0]?.lng != null && onFlyTo && (
                        <button
                          type="button"
                          onClick={() => onFlyTo(exp.stops_preview[0].lat!, exp.stops_preview[0].lng!, 8)}
                          className="rounded border border-white/12 bg-white/5 p-1.5 text-zinc-300 hover:text-white cursor-pointer"
                          title="Fly globe here"
                        >
                          <Globe className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <a
                        href={`${API_BASE}/api/expeditions/${encodeURIComponent(exp.expedition_id)}/package.zip`}
                        download={`${exp.expedition_id}-expedition.zip`}
                        className="rounded border border-white/12 bg-white/5 p-1.5 text-zinc-300 hover:text-emerald-300"
                        title="Download sealed ZIP"
                      >
                        <Download className="w-3.5 h-3.5" />
                      </a>
                      <button
                        type="button"
                        onClick={() => void handleDelete(exp.expedition_id)}
                        className="rounded border border-white/12 bg-white/5 p-1.5 text-zinc-400 hover:text-red-300 cursor-pointer"
                        title="Delete expedition"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Standalone page docked DarkMatter 3D Body Cam PiP */}
      {standalone && standalonePipTarget && (
        <DarkMatterPipPanel
          mode="expedition"
          expedition={standalonePipTarget}
          onClose={() => setStandalonePipTarget(null)}
        />
      )}
    </div>
  );
}

export default function ExpeditionsDrawer({
  open,
  onOpenChange,
  onFlyTo,
  onRequestMapPick,
  pickedCoords,
  onClearPickedCoords,
  initialExpeditionId = '',
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onFlyTo?: (lat: number, lng: number, zoom?: number) => void;
  onRequestMapPick?: () => void;
  pickedCoords?: ExpeditionPickedCoords | null;
  onClearPickedCoords?: () => void;
  initialExpeditionId?: string;
}) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[9200] flex justify-end bg-black/60 backdrop-blur-[2px]"
      onClick={() => onOpenChange(false)}
    >
      <div
        className="relative h-full w-full max-w-3xl border-l border-white/12 bg-[#07080B] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <ExpeditionsWorkspace
          onFlyTo={onFlyTo}
          onClose={() => onOpenChange(false)}
          onRequestMapPick={onRequestMapPick}
          pickedCoords={pickedCoords}
          onClearPickedCoords={onClearPickedCoords}
          initialExpeditionId={initialExpeditionId}
        />
      </div>
    </div>
  );
}
