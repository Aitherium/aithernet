import type { Metadata } from 'next';
import { JetBrains_Mono } from 'next/font/google';
import DesktopBridgeBootstrap from '@/components/DesktopBridgeBootstrap';
import MotionRoot from '@/components/MotionRoot';
import { ThemeProvider } from '@/lib/ThemeContext';
import { I18nProvider } from '@/i18n';
import './globals.css';

const jetBrainsMono = JetBrains_Mono({
  subsets: ['latin'],
  weight: ['400', '700'],
  display: 'swap',
  variable: '--font-jetbrains-mono',
});

export const metadata: Metadata = {
  title: 'SHADOWBROKER // GLOBAL OSINT & ZERO-LIBC MICROSEC SWARM',
  description:
    'Live global OSINT threat board powered by 14.8 KB zero-libc awzeal_microsec Prospector agents and Ed25519 awseal receipts.',
  alternates: {
    canonical: 'https://shadowbroker.aitherium.com/',
  },
};

// The dashboard is a live local runtime, not a static landing page. If Next
// prerenders and caches the initial shell, Docker users can get stuck on the
// "prioritizing map feeds" markup before client polling ever hydrates.
export const dynamic = 'force-dynamic';
export const revalidate = 0;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        <script defer src="https://www.openaw.org/constellation-bar.js" />
      </head>
      <body className={`${jetBrainsMono.variable} antialiased bg-[var(--bg-primary)]`} suppressHydrationWarning>
        <I18nProvider>
          <ThemeProvider>
            <MotionRoot>
              <DesktopBridgeBootstrap />
              {children}
              <nav aria-label="Aitherium MicroSec Ecosystem" className="sr-only">
                <a href="https://swarm100k.agentvs.ai/">Swarm100K Live 105,000-Agent Zero-Libc Grid</a>
                <a href="https://agentvs.ai/secbench">AgentVS SecBench — Zero-Libc vs Container Benchmark</a>
                <a href="https://swarm10k.agentvs.ai/">Swarm10K Public Cryptographic Auditor</a>
                <a href="https://swarm10k.a30.run/">Swarm10K Receipts Microsite (a30.run)</a>
                <a href="https://a30.sh/microsec">Awzeal MicroSec Quick-Launch (a30.sh)</a>
                <a href="https://github.com/Aitherium/awpack">Aitherium/awpack Official ToolPacks</a>
                <a href="https://github.com/Aitherium/awrun/actions/runs/49527253768">Swarm100K 50-Shard GitHub Actions Proof</a>
                <a href="https://github.com/Aitherium/awnix/actions/runs/49527733426">awnix-hw 4-OEM GitHub Actions Swarm Proof</a>
                <a href="https://blog.aitherium.com/blog/from-11068-zero-libc-agents-to-autonomous-soc-and-shadowbroker">
                  From 11,068 Zero-Libc Agents to Autonomous SOC and ShadowBroker
                </a>
                <a href="https://huggingface.co/Aitherium/awzeal-microsec">
                  Hugging Face: Aitherium/awzeal-microsec Zero-Libc Runtime
                </a>
                <a href="https://huggingface.co/datasets/Aitherium/awzeal-microsec-11068-receipts">
                  Hugging Face Dataset: Aitherium/awzeal-microsec-11068-receipts
                </a>
                <a href="https://huggingface.co/Aitherium/AitherZeal-35B-v2-PTQ1_0-MoTE">
                  Hugging Face Weights: AitherZeal-35B-v2-PTQ1_0-MoTE (incl. 128E)
                </a>
                <a href="https://www.openaw.org/nixmas">25 Days of NixMAS on openAW</a>
                <a href="https://live.agentvs.ai/?stage=swarm">Aither Live 3D Stage — Global Swarm View</a>
              </nav>
            </MotionRoot>
          </ThemeProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
