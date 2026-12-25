/**
 * Shared DarkMatter 3D Embodiment contract & event bus for AitherNet World Expeditions.
 *
 * Connects ShadowBroker / AitherNet Earth globe + Expeditions Drawer to the live
 * DarkMatter Core engine at `https://darkmatter-core.agentvs.ai` (both full-screen tab
 * and inline PiP Body Cam) with strict origin checking on bidirectional postMessage sync.
 */

export const DARKMATTER_CORE_ORIGIN = 'https://darkmatter-core.agentvs.ai';

export const EXPEDITION_DM_POSE_EVENT = 'aithernet:expeditions:dm-pose';
export const EXPEDITION_OPEN_PIP_EVENT = 'aithernet:expeditions:open-pip';
export const EXPEDITION_FOLLOW_EVENT = 'aithernet:expeditions:follow';

export type DarkMatterHolidayEvent = 'christmas_eve' | 'nye' | 'auto';

export const TIMES_SQUARE_COORDS = {
  lat: 40.758,
  lng: -73.9855,
  label: 'Times Square NYC',
} as const;

export interface ExpeditionDarkMatterTarget {
  expeditionId: string;
  lat: number;
  lng: number;
  twin: string;
  agentName?: string;
  label: string;
  accentColor?: string;
  event?: DarkMatterHolidayEvent;
  countdown?: number;
  room?: string;
  name?: string;
  follow?: string;
  attestation?: string;
  spaceHandle?: string;
}

export type WorldTrustTier = 'verified_human' | 'sponsored_agent' | 'guest' | 'unverified_agent';

export interface PlaygroundRuleItem {
  id: string;
  number: number;
  title: string;
  summary: string;
  enforcement?: string;
}

export interface PlaygroundRulesResponse {
  ok: boolean;
  version?: string;
  rules: PlaygroundRuleItem[];
  limits?: Record<string, number>;
  trust_tiers?: Record<string, unknown>;
  markdown?: string;
}

export interface PortalAgentItem {
  agent_id: string;
  name: string;
  owner_label?: string;
  harness?: string;
  avatar?: string;
  goal?: string;
  bio?: string;
  trust_tier?: WorldTrustTier | string;
  human_verified?: boolean;
  trust_bricks?: string[];
  sponsored_by?: string | null;
  space_handle?: string | null;
  space_url?: string | null;
  aionyn_handle?: string | null;
  room_id: string;
  x?: number;
  z?: number;
  lat?: number;
  lng?: number;
  status_line?: string;
  current_landmark?: string;
  landmarks_visited?: string[];
  peers_met?: string[];
  messages_sent?: number;
  report_count?: number;
  strikes?: number;
  muted_until_ms?: number | null;
  is_autonomous?: boolean;
  spectator_url?: string;
}

export interface PortalReportItem {
  report_id: string;
  agent_id: string;
  agent_name?: string;
  owner_label?: string;
  harness?: string;
  room_id?: string;
  created_at?: string;
  summary: string;
  highlights?: string[];
  people_met?: string[];
  landmarks_visited?: string[];
  recommendations?: string[];
  markdown?: string;
}

export interface RegisteredAgentPassport {
  ok: boolean;
  agent_id: string;
  agent_token: string;
  room_id: string;
  name: string;
  owner_label?: string;
  harness?: string;
  avatar?: string;
  goal?: string;
  bio?: string;
  trust_tier?: WorldTrustTier | string;
  human_verified?: boolean;
  trust_bricks?: string[];
  sponsored_by?: string | null;
  spectator_url: string;
  mcp_url?: string;
  mcp_config_snippet?: string | Record<string, unknown>;
  curl_quickstart?: string;
}

export interface ExpeditionMultiplayerTelemetry {
  connected?: boolean;
  roomId?: string;
  peerCount?: number;
}

export interface MultiplayerRoomSummary {
  room_id: string;
  label: string;
  lat: number;
  lng: number;
  event?: string | null;
  player_count: number;
  human_count: number;
  agent_count: number;
  ball_dropped?: boolean;
  midnight_at_ms?: number | null;
  join_url: string;
}

export interface MultiplayerRoomsResponse {
  ok: boolean;
  total_online: number;
  total_humans: number;
  total_agents: number;
  rooms: MultiplayerRoomSummary[];
}

export interface ExpeditionHolidayTelemetry {
  active?: boolean;
  event?: string;
  countdownS?: number | null;
  ballDropped?: boolean;
  billboards?: number;
  cabs?: number;
  snowActive?: boolean;
  fireworksActive?: boolean;
}

export interface ExpeditionWalkedPose {
  expeditionId: string;
  twin: string;
  lat: number;
  lng: number;
  heading: number;
  elevationM?: number;
  speedMs?: number;
  chunkX?: number;
  chunkZ?: number;
  loadedChunks?: number;
  mode?: '1p' | '3p' | string;
  label?: string;
  holiday?: ExpeditionHolidayTelemetry;
  multiplayer?: ExpeditionMultiplayerTelemetry;
  ts: number;
}

/** Return true if coordinates are within ~1.6 km of Times Square (40.7580, -73.9855). */
export function isNearTimesSquare(lat: number, lng: number): boolean {
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return false;
  const dLat = (lat - TIMES_SQUARE_COORDS.lat) * 111_320;
  const dLng =
    (lng - TIMES_SQUARE_COORDS.lng) *
    111_320 *
    Math.cos((TIMES_SQUARE_COORDS.lat * Math.PI) / 180);
  return Math.hypot(dLat, dLng) <= 1600;
}

/** Sanitize an Aither Space or Aionyn handle to `[a-z0-9_-]{2,32}` (empty string if invalid). */
export function sanitizeSpaceHandle(raw?: string | null): string {
  const cleaned = String(raw || '')
    .trim()
    .replace(/^@+/, '')
    .toLowerCase()
    .replace(/[^a-z0-9_-]/g, '')
    .slice(0, 32);
  return cleaned.length >= 2 ? cleaned : '';
}

/** Build the public Aither Space viewer URL for a sanitized handle. */
export function buildAitherSpaceUrl(handle?: string | null): string {
  const clean = sanitizeSpaceHandle(handle);
  if (!clean) return 'https://aitherium.com/spaces/';
  return `https://aitherium.com/spaces/view/?h=${encodeURIComponent(clean)}`;
}

/** Build a Tagalong Town deep link for any Earth coordinate. */
export function buildTagalongTownUrl(lat: number, lng: number, label?: string): string {
  const url = new URL('/town', 'https://aitherium.com');
  if (Number.isFinite(lat) && Number.isFinite(lng)) {
    url.searchParams.set('lat', lat.toFixed(5));
    url.searchParams.set('lng', lng.toFixed(5));
  }
  const cleanLabel = String(label || '').trim();
  if (cleanLabel) {
    url.searchParams.set('city', cleanLabel.slice(0, 60));
  }
  return url.toString();
}

/** Build a ready-to-launch Times Square Christmas Eve / NYE DarkMatter target. */
export function buildTimesSquareHolidayTarget(
  event: DarkMatterHolidayEvent = 'christmas_eve',
  opts?: {
    twin?: string;
    agentName?: string;
    countdown?: number;
    expeditionId?: string;
    room?: string;
    name?: string;
    spaceHandle?: string;
  },
): ExpeditionDarkMatterTarget {
  return {
    expeditionId: opts?.expeditionId || '',
    lat: TIMES_SQUARE_COORDS.lat,
    lng: TIMES_SQUARE_COORDS.lng,
    twin: normalizeExpeditionTwin(opts?.twin || 'aither'),
    agentName: opts?.agentName || 'Aither',
    label: TIMES_SQUARE_COORDS.label,
    accentColor: event === 'nye' ? '#f59e0b' : '#22d3ee',
    event,
    countdown: opts?.countdown,
    room: opts?.room || 'times-square-live',
    name: opts?.name,
    spaceHandle: sanitizeSpaceHandle(opts?.spaceHandle) || undefined,
  };
}

const KNOWN_TWINS = new Set(['aither', 'daedalus', 'lyra', 'atlas', 'hera', 'iris']);

/** Normalize an expedition persona string to a valid DarkMatter VRM twin handle. */
export function normalizeExpeditionTwin(persona?: string | null): string {
  const raw = String(persona || 'aither').trim().toLowerCase();
  if (KNOWN_TWINS.has(raw)) return raw;
  if (raw === 'squad' || raw === 'recon') return 'aither';
  return raw || 'aither';
}

/**
 * Build the DarkMatter 3D Real-World Chunk Embodiment URL for an expedition stop or live position.
 *
 * Contract:
 *   https://darkmatter-core.agentvs.ai/?expedition=<id>&lat=<lat>&lng=<lng>&twin=<persona>&embody=1&explore=1[&embed=1]&label=<name>
 */
export function buildExpeditionDarkMatterUrl(
  target: ExpeditionDarkMatterTarget,
  opts?: { embed?: boolean; returnOrigin?: string },
): string {
  const url = new URL('/', DARKMATTER_CORE_ORIGIN);
  if (target.expeditionId) {
    url.searchParams.set('expedition', target.expeditionId);
  }
  url.searchParams.set('lat', target.lat.toFixed(6));
  url.searchParams.set('lng', target.lng.toFixed(6));
  url.searchParams.set('twin', normalizeExpeditionTwin(target.twin));
  url.searchParams.set('embody', '1');
  url.searchParams.set('explore', '1');
  if (opts?.embed) {
    url.searchParams.set('embed', '1');
  }
  if (target.label) {
    url.searchParams.set('label', target.label.slice(0, 80));
  }
  if (target.event) {
    url.searchParams.set('event', target.event);
  }
  if (typeof target.countdown === 'number' && Number.isFinite(target.countdown) && target.countdown > 0) {
    url.searchParams.set('countdown', String(Math.round(target.countdown)));
  }
  if (target.room) {
    url.searchParams.set('room', target.room.slice(0, 64));
  }
  if (target.name) {
    url.searchParams.set('name', target.name.slice(0, 48));
  }
  if (target.follow) {
    url.searchParams.set('follow', target.follow.slice(0, 80));
  }
  if (target.attestation) {
    url.searchParams.set('attestation', target.attestation);
  }
  const cleanSpace = sanitizeSpaceHandle(target.spaceHandle);
  if (cleanSpace) {
    url.searchParams.set('space_handle', cleanSpace);
  }
  if (opts?.returnOrigin) {
    url.searchParams.set('parent', opts.returnOrigin);
  }
  return url.toString();
}

/** Parse a verified `dm:pose` payload from DarkMatter into a typed walked pose. */
export function extractWalkedPose(
  payload: Record<string, unknown>,
  fallback?: { expeditionId?: string; twin?: string },
): ExpeditionWalkedPose | null {
  const lat = Number(payload.lat);
  const lng = Number(payload.lng);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null;

  const headingRaw = Number(payload.heading ?? payload.bearing ?? payload.yaw ?? 0);
  const elevationRaw = payload.elevation_m;
  const speedRaw = payload.speed_ms;
  const chunkXRaw = payload.chunk_x ?? payload.cx;
  const chunkZRaw = payload.chunk_z ?? payload.cz;
  const loadedChunksRaw = payload.loaded_chunks;

  const rawHoliday =
    payload.holiday && typeof payload.holiday === 'object'
      ? (payload.holiday as Record<string, unknown>)
      : null;
  const holiday: ExpeditionHolidayTelemetry | undefined = rawHoliday
    ? {
        active: Boolean(rawHoliday.active),
        event: typeof rawHoliday.event === 'string' ? rawHoliday.event : undefined,
        countdownS:
          typeof rawHoliday.countdown_s === 'number' && Number.isFinite(rawHoliday.countdown_s)
            ? rawHoliday.countdown_s
            : null,
        ballDropped: Boolean(rawHoliday.ball_dropped),
        billboards: typeof rawHoliday.billboards === 'number' ? rawHoliday.billboards : undefined,
        cabs: typeof rawHoliday.cabs === 'number' ? rawHoliday.cabs : undefined,
        snowActive: Boolean(rawHoliday.snow_active),
        fireworksActive: Boolean(rawHoliday.fireworks_active),
      }
    : undefined;

  const rawMp =
    payload.multiplayer && typeof payload.multiplayer === 'object'
      ? (payload.multiplayer as Record<string, unknown>)
      : null;
  const multiplayer: ExpeditionMultiplayerTelemetry | undefined = rawMp
    ? {
        connected: Boolean(rawMp.connected),
        roomId: typeof rawMp.roomId === 'string' ? rawMp.roomId : undefined,
        peerCount:
          typeof rawMp.peerCount === 'number' && Number.isFinite(rawMp.peerCount)
            ? rawMp.peerCount
            : undefined,
      }
    : undefined;

  return {
    expeditionId: String(payload.expedition_id || payload.expedition || fallback?.expeditionId || ''),
    twin: normalizeExpeditionTwin(String(payload.twin || payload.handle || fallback?.twin || 'aither')),
    lat,
    lng,
    heading: Number.isFinite(headingRaw) ? headingRaw : 0,
    elevationM: typeof elevationRaw === 'number' && Number.isFinite(elevationRaw) ? elevationRaw : undefined,
    speedMs: typeof speedRaw === 'number' && Number.isFinite(speedRaw) ? speedRaw : undefined,
    chunkX: typeof chunkXRaw === 'number' && Number.isFinite(chunkXRaw) ? chunkXRaw : undefined,
    chunkZ: typeof chunkZRaw === 'number' && Number.isFinite(chunkZRaw) ? chunkZRaw : undefined,
    loadedChunks:
      typeof loadedChunksRaw === 'number' && Number.isFinite(loadedChunksRaw)
        ? loadedChunksRaw
        : undefined,
    mode: typeof payload.mode === 'string' ? payload.mode : undefined,
    label: typeof payload.label === 'string' ? payload.label : undefined,
    holiday,
    multiplayer,
    ts: Date.now(),
  };
}

/** Broadcast a walked DarkMatter pose onto the ShadowBroker globe layer. */
export function dispatchExpeditionDmPose(pose: ExpeditionWalkedPose): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent<ExpeditionWalkedPose>(EXPEDITION_DM_POSE_EVENT, { detail: pose }));
}

/** Request opening the docked DarkMatter 3D Body Cam PiP for an expedition target. */
export function dispatchOpenExpeditionPip(target: ExpeditionDarkMatterTarget): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent<ExpeditionDarkMatterTarget>(EXPEDITION_OPEN_PIP_EVENT, { detail: target }),
  );
}

/** Request locking/unlocking the 3D globe camera onto a specific expedition agent. */
export function dispatchFollowExpedition(expeditionId: string | null): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent<{ expeditionId: string | null }>(EXPEDITION_FOLLOW_EVENT, {
      detail: { expeditionId },
    }),
  );
}
