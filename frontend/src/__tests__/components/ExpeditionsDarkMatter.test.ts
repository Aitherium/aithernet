import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  buildAitherSpaceUrl,
  buildExpeditionDarkMatterUrl,
  buildTagalongTownUrl,
  buildTimesSquareHolidayTarget,
  DARKMATTER_CORE_ORIGIN,
  extractWalkedPose,
  isNearTimesSquare,
  normalizeExpeditionTwin,
  sanitizeSpaceHandle,
} from '@/lib/expeditionDarkMatter';
import {
  DARKMATTER_TOWN_ORIGIN,
  parseDarkMatterPipMessage,
} from '@/components/map/DarkMatterPipPanel';
import { buildCsp } from '@/proxy';
import { NextRequest } from 'next/server';
import { GET as getSitemap } from '@/app/sitemap.xml/route';
import { GET as getMultiplayerRooms } from '@/app/api/multiplayer-rooms/route';
import { GET as getPortal, POST as postPortal } from '@/app/api/multiplayer-portal/[...path]/route';

describe('AitherNet Expeditions DarkMatter 3D integration & CSP', () => {
  it('builds exact DarkMatter full-screen and PiP embed URLs per contract', () => {
    const target = {
      expeditionId: 'exp-times-square-1234',
      lat: 40.758,
      lng: -73.9855,
      twin: 'aither',
      label: 'Times Square, NYC',
    };

    const fullUrl = new URL(buildExpeditionDarkMatterUrl(target, { embed: false }));
    expect(fullUrl.origin).toBe(DARKMATTER_CORE_ORIGIN);
    expect(fullUrl.searchParams.get('expedition')).toBe('exp-times-square-1234');
    expect(fullUrl.searchParams.get('lat')).toBe('40.758000');
    expect(fullUrl.searchParams.get('lng')).toBe('-73.985500');
    expect(fullUrl.searchParams.get('twin')).toBe('aither');
    expect(fullUrl.searchParams.get('embody')).toBe('1');
    expect(fullUrl.searchParams.get('explore')).toBe('1');
    expect(fullUrl.searchParams.get('embed')).toBeNull();
    expect(fullUrl.searchParams.get('label')).toBe('Times Square, NYC');

    const pipUrl = new URL(buildExpeditionDarkMatterUrl(target, { embed: true }));
    expect(pipUrl.origin).toBe(DARKMATTER_CORE_ORIGIN);
    expect(pipUrl.searchParams.get('embed')).toBe('1');
  });

  it('normalizes squad persona to valid DarkMatter VRM twin and preserves canonical avatars incl. daedalus', () => {
    expect(normalizeExpeditionTwin('squad')).toBe('aither');
    expect(normalizeExpeditionTwin('daedalus')).toBe('daedalus');
    expect(normalizeExpeditionTwin('DAEDALUS')).toBe('daedalus');
    expect(normalizeExpeditionTwin('lyra')).toBe('lyra');
    expect(normalizeExpeditionTwin('IRIS')).toBe('iris');
  });

  it('strictly validates origins for DarkMatter PiP postMessage events', () => {
    expect(
      parseDarkMatterPipMessage('https://evil.example', { type: 'dm:pose', lat: 40.75, lng: -73.98 }),
    ).toBeNull();
    expect(
      parseDarkMatterPipMessage(
        DARKMATTER_TOWN_ORIGIN,
        { type: 'dm:pose', lat: 40.75, lng: -73.98 },
        DARKMATTER_CORE_ORIGIN,
      ),
    ).toBeNull();
    expect(
      parseDarkMatterPipMessage(
        DARKMATTER_CORE_ORIGIN,
        { type: 'dm:pose', lat: 40.758, lng: -73.9855, chunk_x: 1, chunk_z: -1, mode: '1p' },
        DARKMATTER_CORE_ORIGIN,
      ),
    ).toMatchObject({ type: 'dm:pose', origin: DARKMATTER_CORE_ORIGIN });
    expect(
      parseDarkMatterPipMessage(
        DARKMATTER_CORE_ORIGIN,
        { type: 'dm:ready', mode: '3p' },
        DARKMATTER_CORE_ORIGIN,
      ),
    ).toMatchObject({ type: 'dm:ready' });
  });

  it('extracts walked poses with chunk coordinates and rejects invalid coordinates', () => {
    const pose = extractWalkedPose({
      lat: 40.7581,
      lng: -73.9854,
      heading: 125,
      elevation_m: 18.2,
      speed_ms: 4.5,
      chunk_x: 1,
      chunk_z: -2,
      loaded_chunks: 9,
      mode: '1p',
      expedition_id: 'exp-1',
      twin: 'lyra',
    });
    expect(pose).toMatchObject({
      expeditionId: 'exp-1',
      twin: 'lyra',
      lat: 40.7581,
      lng: -73.9854,
      heading: 125,
      elevationM: 18.2,
      speedMs: 4.5,
      chunkX: 1,
      chunkZ: -2,
      loadedChunks: 9,
      mode: '1p',
    });
    expect(extractWalkedPose({ lat: 999, lng: 0 })).toBeNull();
  });

  it('allows https://darkmatter-core.agentvs.ai in frame-src CSP', () => {
    const csp = buildCsp('nonce-123', false);
    expect(csp).toContain('frame-src');
    expect(csp).toContain('https://darkmatter-core.agentvs.ai');
    expect(csp).toContain('https://town.aitherium.com');
  });

  it('builds Times Square Christmas Eve & NYE holiday URLs and proximity detection', () => {
    expect(isNearTimesSquare(40.758, -73.9855)).toBe(true);
    expect(isNearTimesSquare(40.7564, -73.9864)).toBe(true);
    expect(isNearTimesSquare(35.6595, 139.7004)).toBe(false);

    const xmasUrl = new URL(
      buildExpeditionDarkMatterUrl(buildTimesSquareHolidayTarget('christmas_eve', { twin: 'aither' }), {
        embed: false,
      }),
    );
    expect(xmasUrl.origin).toBe(DARKMATTER_CORE_ORIGIN);
    expect(xmasUrl.searchParams.get('event')).toBe('christmas_eve');
    expect(xmasUrl.searchParams.get('label')).toBe('Times Square NYC');
    expect(xmasUrl.searchParams.get('embody')).toBe('1');

    const nyeUrl = new URL(
      buildExpeditionDarkMatterUrl(
        buildTimesSquareHolidayTarget('nye', { twin: 'lyra', countdown: 10 }),
        { embed: true },
      ),
    );
    expect(nyeUrl.searchParams.get('event')).toBe('nye');
    expect(nyeUrl.searchParams.get('countdown')).toBe('10');
    expect(nyeUrl.searchParams.get('embed')).toBe('1');
    expect(nyeUrl.searchParams.get('twin')).toBe('lyra');
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('builds multiplayer room & display name params and parses multiplayer pose telemetry', () => {
    const mpUrl = new URL(
      buildExpeditionDarkMatterUrl(
        buildTimesSquareHolidayTarget('christmas_eve', {
          twin: 'aither',
          room: 'ts-mp-verify',
          name: 'Alice',
        }),
        { embed: false },
      ),
    );
    expect(mpUrl.searchParams.get('room')).toBe('ts-mp-verify');
    expect(mpUrl.searchParams.get('name')).toBe('Alice');
    expect(mpUrl.searchParams.get('event')).toBe('christmas_eve');

    const pose = extractWalkedPose({
      lat: 40.758,
      lng: -73.9855,
      multiplayer: { connected: true, roomId: 'times-square-live', peerCount: 2 },
    });
    expect(pose?.multiplayer).toEqual({
      connected: true,
      roomId: 'times-square-live',
      peerCount: 2,
    });
  });

  it('proxies /api/multiplayer-rooms with no-store and fallback to public DarkMatter origin', async () => {
    const payload = {
      ok: true,
      total_online: 3,
      total_humans: 2,
      total_agents: 1,
      rooms: [
        {
          room_id: 'times-square-live',
          label: 'Times Square NYC',
          lat: 40.758,
          lng: -73.9855,
          event: 'christmas_eve',
          player_count: 3,
          human_count: 2,
          agent_count: 1,
          join_url: 'https://darkmatter-core.agentvs.ai/?room=times-square-live',
        },
      ],
    };
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new Error('internal timeout'))
      .mockResolvedValueOnce(new Response(JSON.stringify(payload), { status: 200 }));

    const res = await getMultiplayerRooms();
    expect(res.status).toBe(200);
    expect(res.headers.get('cache-control')).toContain('no-store');
    const json = await res.json();
    expect(json.total_online).toBe(3);
    expect(json.rooms[0].room_id).toBe('times-square-live');
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('supports follow & attestation params and proxies /api/multiplayer-portal/*', async () => {
    const specUrl = new URL(
      buildExpeditionDarkMatterUrl(
        {
          ...buildTimesSquareHolidayTarget('christmas_eve', { twin: 'aither', room: 'times-square-live' }),
          follow: 'agent-claude-1',
          attestation: 'eyJwYXlsb2FkIjp7fX0',
        },
        { embed: false },
      ),
    );
    expect(specUrl.searchParams.get('follow')).toBe('agent-claude-1');
    expect(specUrl.searchParams.get('attestation')).toBe('eyJwYXlsb2FkIjp7fX0');

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true, rules: [{ number: 1, title: 'Stay Grounded' }] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    const req = new NextRequest('http://localhost/api/multiplayer-portal/rules');
    const res = await getPortal(req, { params: Promise.resolve({ path: ['rules'] }) });
    expect(res.status).toBe(200);
    expect(res.headers.get('cache-control')).toContain('no-store');
    const body = await res.json();
    expect(body.ok).toBe(true);
    expect(body.rules[0].title).toBe('Stay Grounded');

    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true, agent_id: 'ag-1' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    const postReq = new NextRequest('http://localhost/api/multiplayer-portal/agents/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer tok-1' },
      body: JSON.stringify({ name: 'ClaudeScout' }),
    });
    const postRes = await postPortal(postReq, {
      params: Promise.resolve({ path: ['agents', 'register'] }),
    });
    expect(postRes.status).toBe(200);
    expect((await postRes.json()).agent_id).toBe('ag-1');
  });

  it('sanitizes Aither Space handles and builds Space, Tagalong Town & space_handle DarkMatter URLs', () => {
    expect(sanitizeSpaceHandle('@Aither_Space!')).toBe('aither_space');
    expect(sanitizeSpaceHandle('x')).toBe('');
    expect(buildAitherSpaceUrl('@Aither')).toBe('https://aitherium.com/spaces/view/?h=aither');

    const townUrl = new URL(buildTagalongTownUrl(40.758, -73.9855, 'Times Square NYC'));
    expect(townUrl.origin).toBe('https://aitherium.com');
    expect(townUrl.pathname).toBe('/town');
    expect(townUrl.searchParams.get('lat')).toBe('40.75800');
    expect(townUrl.searchParams.get('lng')).toBe('-73.98550');
    expect(townUrl.searchParams.get('city')).toBe('Times Square NYC');

    const dmUrl = new URL(
      buildExpeditionDarkMatterUrl(
        {
          ...buildTimesSquareHolidayTarget('christmas_eve', {
            twin: 'aither',
            spaceHandle: '@Aither',
          }),
          attestation: 'att-tok-123',
        },
        { embed: false },
      ),
    );
    expect(dmUrl.searchParams.get('space_handle')).toBe('aither');
    expect(dmUrl.searchParams.get('attestation')).toBe('att-tok-123');
  });

  it('emits https://aithernet.aitherium.com in sitemap.xml', async () => {
    const res = await getSitemap();
    const xml = await res.text();
    expect(xml).toContain('<loc>https://aithernet.aitherium.com/</loc>');
    expect(xml).toContain('<loc>https://aithernet.aitherium.com/expeditions</loc>');
    expect(xml).not.toContain('https://shadowbroker.aitherium.com');
  });
});
