import { describe, expect, it } from 'vitest';
import {
  buildExpeditionDarkMatterUrl,
  buildTimesSquareHolidayTarget,
  DARKMATTER_CORE_ORIGIN,
  extractWalkedPose,
  isNearTimesSquare,
  normalizeExpeditionTwin,
} from '@/lib/expeditionDarkMatter';
import {
  DARKMATTER_TOWN_ORIGIN,
  parseDarkMatterPipMessage,
} from '@/components/map/DarkMatterPipPanel';
import { buildCsp } from '@/proxy';
import { GET as getSitemap } from '@/app/sitemap.xml/route';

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

  it('normalizes squad persona to valid DarkMatter VRM twin', () => {
    expect(normalizeExpeditionTwin('squad')).toBe('aither');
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

  it('emits https://aithernet.aitherium.com in sitemap.xml', async () => {
    const res = await getSitemap();
    const xml = await res.text();
    expect(xml).toContain('<loc>https://aithernet.aitherium.com/</loc>');
    expect(xml).toContain('<loc>https://aithernet.aitherium.com/expeditions</loc>');
    expect(xml).not.toContain('https://shadowbroker.aitherium.com');
  });
});
