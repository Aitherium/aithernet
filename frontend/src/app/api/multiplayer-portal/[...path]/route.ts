import { NextRequest, NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const PRIMARY_ORIGIN =
  process.env.DARKMATTER_CORE_INTERNAL_ORIGIN?.trim().replace(/\/+$/, '') || 'http://100.64.0.2:8480';
const FALLBACK_ORIGIN = 'https://darkmatter-core.agentvs.ai';

const NO_STORE_HEADERS = {
  'Cache-Control': 'no-store, max-age=0',
  Pragma: 'no-cache',
};

const FORWARD_REQUEST_HEADERS = [
  'authorization',
  'x-agent-token',
  'x-openaw-token',
  'content-type',
  'accept',
];

async function proxyMultiplayerPortal(
  req: NextRequest,
  pathSegments: string[],
): Promise<NextResponse> {
  const safePath = pathSegments
    .map((s) => String(s || '').trim())
    .filter((s) => s.length > 0 && s !== '.' && s !== '..');
  if (safePath.length === 0) {
    return NextResponse.json(
      { ok: false, error: 'missing_portal_path' },
      { status: 400, headers: NO_STORE_HEADERS },
    );
  }

  const suffix = `/api/multiplayer/${safePath.map(encodeURIComponent).join('/')}${req.nextUrl.search}`;
  const headers = new Headers();
  for (const name of FORWARD_REQUEST_HEADERS) {
    const val = req.headers.get(name);
    if (val) headers.set(name, val);
  }
  if (!headers.has('accept')) {
    headers.set('accept', 'application/json');
  }

  const isBodyless = req.method === 'GET' || req.method === 'HEAD';
  const body = isBodyless ? undefined : await req.text();

  const candidates =
    PRIMARY_ORIGIN === FALLBACK_ORIGIN
      ? [{ base: PRIMARY_ORIGIN, timeoutMs: 8000 }]
      : [
          { base: PRIMARY_ORIGIN, timeoutMs: 3500 },
          { base: FALLBACK_ORIGIN, timeoutMs: 8000 },
        ];

  let lastError = 'darkmatter_portal_unavailable';
  for (const { base, timeoutMs } of candidates) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const upstream = await fetch(`${base}${suffix}`, {
        method: req.method,
        headers,
        body: !isBodyless && body && body.length > 0 ? body : undefined,
        cache: 'no-store',
        signal: controller.signal,
      });
      const contentType = upstream.headers.get('content-type') || 'application/json; charset=utf-8';
      const payload = await upstream.text();
      return new NextResponse(payload, {
        status: upstream.status,
        headers: {
          'Content-Type': contentType,
          ...NO_STORE_HEADERS,
        },
      });
    } catch (err) {
      lastError = err instanceof Error ? err.message : 'fetch_failed';
    } finally {
      clearTimeout(timer);
    }
  }

  return NextResponse.json(
    { ok: false, error: 'darkmatter_portal_unavailable', detail: lastError },
    { status: 502, headers: NO_STORE_HEADERS },
  );
}

export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return proxyMultiplayerPortal(req, (await params).path);
}

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  return proxyMultiplayerPortal(req, (await params).path);
}
