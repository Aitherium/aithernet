import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const PRIMARY_UPSTREAM =
  process.env.DARKMATTER_MULTIPLAYER_URL?.trim() || 'http://100.64.0.2:8480/api/multiplayer/rooms';
const FALLBACK_UPSTREAM = 'https://darkmatter-core.agentvs.ai/api/multiplayer/rooms';

const NO_STORE_HEADERS = {
  'Cache-Control': 'no-store, max-age=0',
  Pragma: 'no-cache',
};

async function fetchUpstream(url: string, timeoutMs: number): Promise<Response | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      method: 'GET',
      cache: 'no-store',
      signal: controller.signal,
      headers: {
        Accept: 'application/json',
      },
    });
    if (res.ok) return res;
    return null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export async function GET(): Promise<NextResponse> {
  const candidates =
    PRIMARY_UPSTREAM === FALLBACK_UPSTREAM
      ? [{ url: PRIMARY_UPSTREAM, timeoutMs: 4500 }]
      : [
          { url: PRIMARY_UPSTREAM, timeoutMs: 2500 },
          { url: FALLBACK_UPSTREAM, timeoutMs: 4500 },
        ];

  for (const { url, timeoutMs } of candidates) {
    const res = await fetchUpstream(url, timeoutMs);
    if (!res) continue;
    try {
      const data = await res.json();
      if (data && typeof data === 'object') {
        return NextResponse.json(data, {
          status: 200,
          headers: NO_STORE_HEADERS,
        });
      }
    } catch {
      // fall through to next candidate
    }
  }

  return NextResponse.json(
    {
      ok: false,
      total_online: 0,
      total_humans: 0,
      total_agents: 0,
      rooms: [],
      error: 'darkmatter_multiplayer_unavailable',
    },
    {
      status: 200,
      headers: NO_STORE_HEADERS,
    },
  );
}
