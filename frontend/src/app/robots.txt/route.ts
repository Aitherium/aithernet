import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

const ROBOTS_TXT = `User-agent: *
Allow: /

Sitemap: https://shadowbroker.aitherium.com/sitemap.xml
`;

export async function GET(): Promise<NextResponse> {
  return new NextResponse(ROBOTS_TXT, {
    status: 200,
    headers: {
      'Content-Type': 'text/plain; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
    },
  });
}
