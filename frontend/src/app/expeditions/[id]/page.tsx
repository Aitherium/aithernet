import type { Metadata } from 'next';
import ExpeditionsEcosystemBar from '@/components/ExpeditionsEcosystemBar';
import { ExpeditionsWorkspace } from '@/components/ExpeditionsDrawer';

const SITE_ORIGIN = 'https://aithernet.aitherium.com';
const OG_IMAGE = 'https://darkmatter-core.agentvs.ai/web/og-times-square.png';

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const cleanId = decodeURIComponent(String(id || '')).slice(0, 96);
  const url = `${SITE_ORIGIN}/expeditions/${encodeURIComponent(cleanId)}`;
  const title = cleanId
    ? `Field Expedition ${cleanId} · AitherNet World Expeditions`
    : 'Field Expedition · AitherNet World Expeditions';
  const description =
    'Live autonomous agent reconnaissance, satellite & Vision AI capture, DarkMatter 3D embodiment, Tagalong Town deep link, and Ed25519 awseal-verified field report.';

  return {
    metadataBase: new URL(SITE_ORIGIN),
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      title,
      description,
      url,
      siteName: 'AitherNet · ShadowBroker',
      type: 'article',
      images: [
        {
          url: OG_IMAGE,
          width: 1280,
          height: 720,
          alt: title,
        },
      ],
    },
    twitter: {
      card: 'summary_large_image',
      title,
      description,
      images: [OG_IMAGE],
    },
  };
}

export default async function ExpeditionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const cleanId = typeof id === 'string' ? id : '';

  return (
    <main className="min-h-screen bg-[#07080B] text-zinc-100">
      <ExpeditionsEcosystemBar />
      <ExpeditionsWorkspace standalone initialExpeditionId={cleanId} />
    </main>
  );
}
