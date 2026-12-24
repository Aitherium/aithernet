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

export interface ExpeditionDarkMatterTarget {
  expeditionId: string;
  lat: number;
  lng: number;
  twin: string;
  agentName?: string;
  label: string;
  accentColor?: string;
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
  ts: number;
}

const KNOWN_TWINS = new Set(['aither', 'lyra', 'atlas', 'hera', 'iris']);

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
