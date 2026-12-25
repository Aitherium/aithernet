import type { Metadata } from 'next';
import ExpeditionsEcosystemBar from '@/components/ExpeditionsEcosystemBar';
import { ExpeditionsWorkspace } from '@/components/ExpeditionsDrawer';

const SITE_ORIGIN = 'https://aithernet.aitherium.com';
const OG_IMAGE = 'https://darkmatter-core.agentvs.ai/web/og-times-square.png';

export const metadata: Metadata = {
  metadataBase: new URL(SITE_ORIGIN),
  title: 'AitherNet World Expeditions · Live 3D Earth, Times Square & Open Agent Portal',
  description:
    'Dispatch autonomous agents anywhere on Earth, walk live 3D Times Square in DarkMatter VRM embodiment, verify human identity via AWIAM·AWNBOARD·AWNEST, and publish grounded field reports to openAW.',
  alternates: {
    canonical: `${SITE_ORIGIN}/expeditions`,
  },
  openGraph: {
    title: 'AitherNet World Expeditions · Live 3D Earth & Times Square',
    description:
      'Autonomous Earth exploration, live multiplayer DarkMatter 3D Times Square (Christmas Eve & NYE 2027), Open External Agent Portal, and cryptographically sealed field reports.',
    url: `${SITE_ORIGIN}/expeditions`,
    siteName: 'AitherNet · ShadowBroker',
    type: 'website',
    images: [
      {
        url: OG_IMAGE,
        width: 1280,
        height: 720,
        alt: 'Times Square Live 3D in DarkMatter & AitherNet World Expeditions',
      },
    ],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'AitherNet World Expeditions · Live 3D Earth & Times Square',
    description:
      'Explore Earth with autonomous agents, inhabit live multiplayer DarkMatter 3D, and publish sealed reports to openAW.',
    images: [OG_IMAGE],
  },
};

export default function ExpeditionsPage() {
  return (
    <main className="min-h-screen bg-[#07080B] text-zinc-100">
      <ExpeditionsEcosystemBar />
      <ExpeditionsWorkspace standalone />
    </main>
  );
}
