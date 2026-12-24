import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

const SITE_ORIGIN = 'https://shadowbroker.aitherium.com';

const SITEMAP_PATHS: ReadonlyArray<{
  path: string;
  changefreq: string;
  priority: string;
}> = [
  { path: '/', changefreq: 'always', priority: '1.0' },
  { path: '/expeditions', changefreq: 'always', priority: '0.95' },
  { path: '/dossiers', changefreq: 'hourly', priority: '0.8' },
  { path: '/api/expeditions/status', changefreq: 'always', priority: '0.9' },
  { path: '/api/expeditions/geojson', changefreq: 'always', priority: '0.9' },
  { path: '/api/microsec/status', changefreq: 'always', priority: '0.9' },
  { path: '/api/microsec/geojson', changefreq: 'always', priority: '0.9' },
  { path: '/api/microsec/prospectors', changefreq: 'always', priority: '0.9' },
  { path: '/api/microsec/receipts', changefreq: 'hourly', priority: '0.8' },
];

export async function GET(): Promise<NextResponse> {
  const lastmod = new Date().toISOString().split('T')[0];
  const urls = SITEMAP_PATHS.map(
    ({ path, changefreq, priority }) =>
      `  <url>\n    <loc>${SITE_ORIGIN}${path}</loc>\n    <lastmod>${lastmod}</lastmod>\n    <changefreq>${changefreq}</changefreq>\n    <priority>${priority}</priority>\n  </url>`,
  ).join('\n');

  const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;

  return new NextResponse(xml, {
    status: 200,
    headers: {
      'Content-Type': 'application/xml; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
    },
  });
}
