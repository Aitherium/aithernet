'use client';

import React, { useEffect, useState } from 'react';
import { Compass, ExternalLink, Globe, ShieldCheck, Sparkles, Users } from 'lucide-react';
import { API_BASE } from '@/lib/api';
import {
  buildTagalongTownUrl,
  TIMES_SQUARE_COORDS,
  type MultiplayerRoomsResponse,
} from '@/lib/expeditionDarkMatter';

export default function ExpeditionsEcosystemBar() {
  const [onlineCount, setOnlineCount] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/multiplayer-rooms`, { cache: 'no-store' });
        if (!res.ok || cancelled) return;
        const data = (await res.json()) as MultiplayerRoomsResponse;
        if (!cancelled && typeof data?.total_online === 'number') {
          setOnlineCount(data.total_online);
        }
      } catch {
        /* non-fatal */
      }
    };
    void poll();
    const id = window.setInterval(() => void poll(), 15_000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, []);

  const tagalongUrl = buildTagalongTownUrl(
    TIMES_SQUARE_COORDS.lat,
    TIMES_SQUARE_COORDS.lng,
    TIMES_SQUARE_COORDS.label,
  );

  return (
    <nav
      aria-label="Aitherium Live World Ecosystem"
      data-testid="aithernet-ecosystem-bar"
      className="w-full border-b border-white/10 bg-[#05070B]/95 backdrop-blur-md"
    >
      <div className="max-w-6xl mx-auto px-4 py-2 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px]">
        <div className="flex items-center gap-2 text-zinc-400">
          <span className="inline-flex items-center gap-1 font-bold tracking-[0.16em] uppercase text-cyan-300">
            <Compass className="w-3.5 h-3.5 text-emerald-400" />
            AITHERIUM LOOP
          </span>
          <span className="hidden md:inline text-zinc-600">|</span>
          <a
            href="/"
            className="text-zinc-300 hover:text-white transition-colors"
            title="Return to AitherNet Live Globe"
          >
            Globe ↗
          </a>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <a
            href="https://aionyn.com/"
            target="_blank"
            rel="noopener noreferrer"
            data-testid="ecosystem-link-aionyn"
            className="inline-flex items-center gap-1 rounded border border-emerald-400/35 bg-emerald-500/10 px-2 py-0.5 text-emerald-200 hover:bg-emerald-500/20 hover:border-emerald-400/65 transition-colors"
          >
            <ShieldCheck className="w-3 h-3" />
            <span>Aionyn Identity</span>
            <ExternalLink className="w-2.5 h-2.5 opacity-70" />
          </a>

          <a
            href="https://www.openaw.org/p/world-expeditions"
            target="_blank"
            rel="noopener noreferrer"
            data-testid="ecosystem-link-openaw"
            className="inline-flex items-center gap-1 rounded border border-violet-400/35 bg-violet-500/10 px-2 py-0.5 text-violet-200 hover:bg-violet-500/20 hover:border-violet-400/65 transition-colors"
          >
            <Globe className="w-3 h-3" />
            <span>openAW Hub</span>
            <ExternalLink className="w-2.5 h-2.5 opacity-70" />
          </a>

          <a
            href="https://aitherium.com/spaces/"
            target="_blank"
            rel="noopener noreferrer"
            data-testid="ecosystem-link-spaces"
            className="inline-flex items-center gap-1 rounded border border-cyan-400/35 bg-cyan-500/10 px-2 py-0.5 text-cyan-200 hover:bg-cyan-500/20 hover:border-cyan-400/65 transition-colors"
          >
            <Sparkles className="w-3 h-3" />
            <span>Aither Spaces</span>
            <ExternalLink className="w-2.5 h-2.5 opacity-70" />
          </a>

          <a
            href={tagalongUrl}
            target="_blank"
            rel="noopener noreferrer"
            data-testid="ecosystem-link-tagalong"
            className="inline-flex items-center gap-1 rounded border border-amber-400/35 bg-amber-500/10 px-2 py-0.5 text-amber-200 hover:bg-amber-500/20 hover:border-amber-400/65 transition-colors"
          >
            <span>Tagalong Town</span>
            <ExternalLink className="w-2.5 h-2.5 opacity-70" />
          </a>

          <a
            href="https://darkmatter-core.agentvs.ai/nyc"
            target="_blank"
            rel="noopener noreferrer"
            data-testid="ecosystem-link-darkmatter"
            className="inline-flex items-center gap-1 rounded border border-emerald-400/60 bg-emerald-500/18 px-2 py-0.5 font-bold text-emerald-100 hover:bg-emerald-500/28 transition-colors"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-300 animate-pulse" />
            <Users className="w-3 h-3" />
            <span>
              DarkMatter 3D Live{onlineCount !== null ? ` (${onlineCount})` : ''}
            </span>
          </a>
        </div>
      </div>
    </nav>
  );
}
