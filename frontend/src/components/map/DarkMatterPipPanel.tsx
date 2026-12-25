'use client';

/**
 * Inline live 3D DarkMatter Agent Cam PiP / Split-Pane docked inside ShadowBroker Earth.
 *
 * Supports three modes:
 *   1. `twin`       — embeds `https://town.aitherium.com/?twin=...&lat=...&lng=...&explore=1&embed=1`
 *   2. `hearth`     — embeds `https://town.aitherium.com/?mode=hearth&embed=1`
 *   3. `expedition` — embeds `https://darkmatter-core.agentvs.ai/?expedition=...&lat=...&lng=...&twin=...&embody=1&explore=1&embed=1&label=...`
 *
 * Strict origin-checked bidirectional `postMessage` sync:
 *   - Outbound -> DarkMatter: `dm:selectTwin`, `dm:setExpedition`, `dm:setCoords`, `dm:command`
 *   - Inbound  <- DarkMatter: `dm:pose`, `dm:reaction` (forwarded live onto the globe)
 */

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Compass, ExternalLink, Home, Link2, Maximize2, Minimize2, Sparkles, Users, X } from 'lucide-react';
import {
  buildDarkMatterWorldUrl,
  districtColor,
  type AitherActiveCommand,
  type AitherGeoPin,
} from '@/lib/aitherGeoPins';
import { buildHearth3DUrl, type HearthSpatialSummary } from '@/lib/aitherHearth';
import {
  buildExpeditionDarkMatterUrl,
  buildTagalongTownUrl,
  DARKMATTER_CORE_ORIGIN,
  dispatchExpeditionDmPose,
  extractWalkedPose,
  isNearTimesSquare,
  normalizeExpeditionTwin,
  type DarkMatterHolidayEvent,
  type ExpeditionDarkMatterTarget,
  type ExpeditionWalkedPose,
} from '@/lib/expeditionDarkMatter';

export const DARKMATTER_TOWN_ORIGIN = 'https://town.aitherium.com';
export { DARKMATTER_CORE_ORIGIN };

const ALLOWED_DARKMATTER_ORIGINS = new Set<string>([
  DARKMATTER_TOWN_ORIGIN,
  DARKMATTER_CORE_ORIGIN,
]);

export type DarkMatterInboundMessage =
  | { type: 'dm:ready'; origin: string; payload: Record<string, unknown> }
  | { type: 'dm:pose'; origin: string; payload: Record<string, unknown> }
  | { type: 'dm:reaction'; origin: string; payload: Record<string, unknown> };

/** Strictly validate origin + message shape for DarkMatter PiP postMessage events. */
export function parseDarkMatterPipMessage(
  origin: string,
  data: unknown,
  expectedOrigin?: string,
): DarkMatterInboundMessage | null {
  if (expectedOrigin) {
    if (origin !== expectedOrigin) return null;
  } else if (!ALLOWED_DARKMATTER_ORIGINS.has(origin)) {
    return null;
  }
  if (!data || typeof data !== 'object') return null;
  const obj = data as Record<string, unknown>;
  if (obj.type === 'dm:ready') {
    return { type: 'dm:ready', origin, payload: obj };
  }
  if (obj.type === 'dm:pose') {
    return { type: 'dm:pose', origin, payload: obj };
  }
  if (obj.type === 'dm:reaction') {
    return { type: 'dm:reaction', origin, payload: obj };
  }
  return null;
}

export interface DarkMatterPipPanelProps {
  mode?: 'twin' | 'hearth' | 'expedition';
  pin?: AitherGeoPin;
  expedition?: ExpeditionDarkMatterTarget | null;
  hearthSummary?: HearthSpatialSummary | null;
  lastCommand?: { handle: string; command: AitherActiveCommand; nonce: number } | null;
  onPoseFromPip?: (payload: Record<string, unknown>) => void;
  onExpeditionPoseFromPip?: (pose: ExpeditionWalkedPose) => void;
  onReactionFromPip?: (payload: Record<string, unknown>) => void;
  onClose: () => void;
}

export default function DarkMatterPipPanel({
  mode = 'twin',
  pin,
  expedition,
  hearthSummary,
  lastCommand,
  onPoseFromPip,
  onExpeditionPoseFromPip,
  onReactionFromPip,
  onClose,
}: DarkMatterPipPanelProps) {
  const isExpedition = mode === 'expedition' && Boolean(expedition);
  const isHearth = !isExpedition && (mode === 'hearth' || !pin);
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [liveWalkPose, setLiveWalkPose] = useState<ExpeditionWalkedPose | null>(null);
  const [viewMode, setViewMode] = useState<'1p' | '3p'>('3p');
  const [inviteCopied, setInviteCopied] = useState(false);
  const [holidayEvent, setHolidayEvent] = useState<'christmas_eve' | 'nye'>(
    expedition?.event === 'nye' ? 'nye' : 'christmas_eve',
  );
  const showTimesSquareControls = Boolean(
    isExpedition &&
      expedition &&
      (expedition.event ||
        isNearTimesSquare(expedition.lat, expedition.lng) ||
        liveWalkPose?.holiday?.active),
  );

  const initialPinRef = useRef(pin);
  const initialExpeditionRef = useRef(expedition);
  const lastTwinRef = useRef(pin?.handle ?? '');
  const lastCoordsRef = useRef(pin ? `${pin.lat.toFixed(4)},${pin.lng.toFixed(4)}` : '');
  const lastExpKeyRef = useRef(
    expedition
      ? `${expedition.expeditionId}:${expedition.lat.toFixed(4)},${expedition.lng.toFixed(4)}:${expedition.twin}`
      : '',
  );
  const lastCmdNonceRef = useRef<number>(0);

  const accent = isExpedition
    ? expedition?.accentColor || '#22d3ee'
    : isHearth
      ? '#f59e0b'
      : districtColor(pin!.district);
  const returnOrigin = typeof window !== 'undefined' ? window.location.origin : undefined;

  const initialEmbedUrl = useMemo(() => {
    if (isExpedition && initialExpeditionRef.current) {
      return buildExpeditionDarkMatterUrl(initialExpeditionRef.current, {
        embed: true,
        returnOrigin,
      });
    }
    if (isHearth) {
      return buildHearth3DUrl({ embed: true, returnOrigin });
    }
    return buildDarkMatterWorldUrl(initialPinRef.current!, {
      explore: true,
      embed: true,
      returnOrigin,
    });
  }, [isExpedition, isHearth, returnOrigin]);

  const fullTabUrl = useMemo(() => {
    if (isExpedition && expedition) {
      const activeRoom =
        liveWalkPose?.multiplayer?.roomId ||
        expedition.room ||
        (isNearTimesSquare(expedition.lat, expedition.lng) ? 'times-square-live' : undefined);
      return buildExpeditionDarkMatterUrl(
        {
          ...expedition,
          ...(showTimesSquareControls ? { event: holidayEvent } : {}),
          ...(activeRoom ? { room: activeRoom } : {}),
        },
        { embed: false, returnOrigin },
      );
    }
    if (isHearth) {
      return buildHearth3DUrl({ returnOrigin });
    }
    return buildDarkMatterWorldUrl(pin!, { explore: true, returnOrigin });
  }, [
    isExpedition,
    expedition,
    liveWalkPose?.multiplayer?.roomId,
    showTimesSquareControls,
    holidayEvent,
    isHearth,
    pin,
    returnOrigin,
  ]);

  const handleCopyMultiplayerInvite = () => {
    if (!isExpedition || !expedition) return;
    const activeRoom =
      liveWalkPose?.multiplayer?.roomId ||
      expedition.room ||
      (isNearTimesSquare(expedition.lat, expedition.lng) ? 'times-square-live' : undefined);
    const inviteUrl = buildExpeditionDarkMatterUrl(
      {
        ...expedition,
        lat: liveWalkPose?.lat ?? expedition.lat,
        lng: liveWalkPose?.lng ?? expedition.lng,
        ...(showTimesSquareControls ? { event: holidayEvent } : {}),
        ...(activeRoom ? { room: activeRoom } : {}),
        countdown: undefined,
        name: undefined,
      },
      { embed: false },
    );
    try {
      void navigator.clipboard?.writeText(inviteUrl);
    } catch {
      /* ignore clipboard denial */
    }
    setInviteCopied(true);
    window.setTimeout(() => setInviteCopied(false), 2000);
  };

  const sendHolidayEvent = (
    nextEvent: DarkMatterHolidayEvent,
    opts?: { triggerCountdown?: boolean; countdownSeconds?: number },
  ) => {
    if (nextEvent === 'christmas_eve' || nextEvent === 'nye') {
      setHolidayEvent(nextEvent);
    }
    try {
      iframeRef.current?.contentWindow?.postMessage(
        {
          type: 'dm:setEvent',
          event: nextEvent,
          ...(opts?.triggerCountdown ? { triggerCountdown: true } : {}),
          ...(typeof opts?.countdownSeconds === 'number'
            ? { countdownSeconds: opts.countdownSeconds }
            : {}),
        },
        DARKMATTER_CORE_ORIGIN,
      );
    } catch {
      /* ignore postMessage restriction */
    }
  };

  // Inbound postMessage bridge (dm:pose / dm:reaction) with strict origin validation
  useEffect(() => {
    if (isHearth) return;
    const expectedOrigin = isExpedition ? DARKMATTER_CORE_ORIGIN : DARKMATTER_TOWN_ORIGIN;
    const onMessage = (ev: MessageEvent) => {
      const parsed = parseDarkMatterPipMessage(ev.origin, ev.data, expectedOrigin);
      if (!parsed) return;
      if (parsed.type === 'dm:ready') {
        const readyMode = parsed.payload.mode === '1p' ? '1p' : parsed.payload.mode === '3p' ? '3p' : null;
        if (readyMode) setViewMode(readyMode);
      } else if (parsed.type === 'dm:pose') {
        onPoseFromPip?.(parsed.payload);
        if (isExpedition && expedition) {
          const walked = extractWalkedPose(parsed.payload, {
            expeditionId: expedition.expeditionId,
            twin: expedition.twin,
          });
          if (walked) {
            setLiveWalkPose(walked);
            if (walked.mode === '1p' || walked.mode === '3p') {
              setViewMode(walked.mode);
            }
            if (walked.holiday?.event === 'christmas_eve' || walked.holiday?.event === 'nye') {
              setHolidayEvent(walked.holiday.event);
            }
            onExpeditionPoseFromPip?.(walked);
            dispatchExpeditionDmPose(walked);
          }
        }
      } else if (parsed.type === 'dm:reaction') {
        onReactionFromPip?.(parsed.payload);
      }
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [isHearth, isExpedition, expedition, onPoseFromPip, onExpeditionPoseFromPip, onReactionFromPip]);

  // Outbound dm:setExpedition / dm:setCoords / dm:setEvent sync when expedition target changes
  useEffect(() => {
    if (!isExpedition || !expedition) return;
    const key = `${expedition.expeditionId}:${expedition.lat.toFixed(4)},${expedition.lng.toFixed(4)}:${expedition.twin}:${expedition.event || ''}:${expedition.countdown || ''}`;
    if (key === lastExpKeyRef.current) return;
    lastExpKeyRef.current = key;
    if (expedition.event === 'christmas_eve' || expedition.event === 'nye') {
      setHolidayEvent(expedition.event);
    }
    const win = iframeRef.current?.contentWindow;
    if (!win) return;
    try {
      const twin = normalizeExpeditionTwin(expedition.twin);
      win.postMessage(
        {
          type: 'dm:setExpedition',
          expedition: expedition.expeditionId,
          expedition_id: expedition.expeditionId,
          lat: expedition.lat,
          lng: expedition.lng,
          twin,
          label: expedition.label,
          embody: true,
          explore: true,
          ...(expedition.event ? { event: expedition.event } : {}),
        },
        DARKMATTER_CORE_ORIGIN,
      );
      win.postMessage(
        {
          type: 'dm:setCoords',
          expedition_id: expedition.expeditionId,
          lat: expedition.lat,
          lng: expedition.lng,
          twin,
          label: expedition.label,
        },
        DARKMATTER_CORE_ORIGIN,
      );
      if (expedition.event) {
        win.postMessage(
          {
            type: 'dm:setEvent',
            event: expedition.event,
            ...(expedition.countdown
              ? { triggerCountdown: true, countdownSeconds: expedition.countdown }
              : {}),
          },
          DARKMATTER_CORE_ORIGIN,
        );
      }
    } catch {
      /* ignore postMessage restriction */
    }
  }, [isExpedition, expedition]);

  // Outbound dm:selectTwin / dm:setCoords sync when twin or coordinates change
  useEffect(() => {
    if (isHearth || isExpedition || !pin) return;
    const win = iframeRef.current?.contentWindow;
    if (!win) return;
    if (pin.handle !== lastTwinRef.current) {
      lastTwinRef.current = pin.handle;
      lastCoordsRef.current = `${pin.lat.toFixed(4)},${pin.lng.toFixed(4)}`;
      try {
        win.postMessage(
          {
            type: 'dm:selectTwin',
            twin: pin.handle,
            handle: pin.handle,
            lat: pin.lat,
            lng: pin.lng,
            city: pin.city,
            district: pin.district,
          },
          DARKMATTER_TOWN_ORIGIN,
        );
      } catch {
        /* ignore postMessage restriction */
      }
      return;
    }
    const coordKey = `${pin.lat.toFixed(4)},${pin.lng.toFixed(4)}`;
    if (coordKey !== lastCoordsRef.current) {
      lastCoordsRef.current = coordKey;
      try {
        win.postMessage(
          {
            type: 'dm:setCoords',
            handle: pin.handle,
            lat: pin.lat,
            lng: pin.lng,
            city: pin.city,
          },
          DARKMATTER_TOWN_ORIGIN,
        );
      } catch {
        /* ignore postMessage restriction */
      }
    }
  }, [isHearth, isExpedition, pin]);

  // Outbound dm:command sync when user dispatches a mission from ShadowBroker Earth
  useEffect(() => {
    if (isHearth || isExpedition || !pin) return;
    if (!lastCommand || lastCommand.nonce === lastCmdNonceRef.current) return;
    if (lastCommand.handle !== pin.handle) return;
    lastCmdNonceRef.current = lastCommand.nonce;
    const win = iframeRef.current?.contentWindow;
    if (!win) return;
    try {
      win.postMessage(
        {
          type: 'dm:command',
          handle: lastCommand.handle,
          command: lastCommand.command,
          instruction: lastCommand.command.instruction,
          target_lat: lastCommand.command.target_lat,
          target_lng: lastCommand.command.target_lng,
          target_label: lastCommand.command.target_label,
        },
        DARKMATTER_TOWN_ORIGIN,
      );
    } catch {
      /* ignore postMessage restriction */
    }
  }, [isHearth, isExpedition, lastCommand, pin]);

  const pipModeAttr = isExpedition ? 'expedition' : isHearth ? 'hearth' : 'twin';

  return (
    <div
      data-testid="darkmatter-pip-panel"
      data-pip-mode={pipModeAttr}
      className="fixed bottom-16 right-4 z-[9350] flex flex-col rounded-lg overflow-hidden bg-[#07080B]/95 backdrop-blur-md shadow-[0_20px_54px_rgba(0,0,0,0.92)] font-mono transition-all duration-200"
      style={{
        width: expanded ? 'min(58vw, 760px)' : 'min(92vw, 440px)',
        height: expanded ? 'min(68vh, 520px)' : '304px',
        border: `1px solid ${accent}88`,
      }}
    >
      <div
        className="flex items-center justify-between gap-2 px-2.5 py-1.5 bg-[#0C0E13] border-b shrink-0"
        style={{ borderColor: `${accent}33` }}
      >
        <div className="flex items-center gap-1.5 min-w-0">
          {isExpedition && expedition ? (
            <>
              <Compass size={11} style={{ color: accent }} className="shrink-0" />
              <span
                data-testid="expedition-pip-header"
                className="text-[10px] font-bold tracking-[0.12em] uppercase text-cyan-200 truncate"
              >
                3D BODY CAM · {expedition.agentName || normalizeExpeditionTwin(expedition.twin)}
              </span>
              <span className="text-[9px] text-zinc-400 truncate hidden sm:inline">
                {expedition.label}
              </span>
              {liveWalkPose?.multiplayer?.connected && (
                <span
                  data-testid="darkmatter-pip-mp-badge"
                  className="inline-flex items-center gap-1 px-1 py-[0.5px] rounded bg-emerald-500/15 border border-emerald-400/50 text-[8.5px] text-emerald-200 shrink-0"
                >
                  <Users size={9} />
                  {(liveWalkPose.multiplayer.peerCount ?? 0) + 1} LIVE
                </span>
              )}
              {liveWalkPose && (
                <span className="px-1 py-[0.5px] rounded bg-emerald-500/15 border border-emerald-400/40 text-[8.5px] text-emerald-200 shrink-0">
                  {liveWalkPose.lat.toFixed(4)}, {liveWalkPose.lng.toFixed(4)}
                  {liveWalkPose.chunkX != null && liveWalkPose.chunkZ != null
                    ? ` · C(${liveWalkPose.chunkX},${liveWalkPose.chunkZ})`
                    : ''}
                </span>
              )}
            </>
          ) : isHearth ? (
            <>
              <Home size={11} style={{ color: accent }} className="shrink-0" />
              <span
                data-testid="hearth-pip-header"
                className="text-[10px] font-bold tracking-[0.14em] uppercase text-amber-200 truncate"
              >
                3D HEARTH · {hearthSummary?.homeName || 'PRIVATE INTERIOR'}
              </span>
              {hearthSummary?.activeRoom && (
                <span className="px-1 py-[0.5px] rounded bg-emerald-500/15 border border-emerald-400/40 text-[8.5px] text-emerald-200 truncate hidden sm:inline">
                  {hearthSummary.activeRoom}
                </span>
              )}
            </>
          ) : (
            <>
              <Sparkles size={11} style={{ color: accent }} className="shrink-0" />
              <span className="text-[10px] font-bold tracking-[0.14em] uppercase text-zinc-100 truncate">
                3D CAM · @{pin!.handle}
              </span>
              <span className="text-[9px] text-zinc-400 truncate hidden sm:inline">
                {pin!.city || `${pin!.lat.toFixed(3)}, ${pin!.lng.toFixed(3)}`}
              </span>
            </>
          )}
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {isExpedition && (
            <>
              <button
                type="button"
                data-testid="darkmatter-pip-copy-invite"
                onClick={handleCopyMultiplayerInvite}
                title="Copy Multiplayer Invite link so friends spawn in this same 3D room"
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-emerald-400/55 bg-emerald-500/15 text-[8.5px] font-bold uppercase text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
              >
                {inviteCopied ? <Check size={9} /> : <Link2 size={9} />}
                <span>{inviteCopied ? 'Copied' : 'Invite'}</span>
              </button>
              <button
                type="button"
                data-testid="darkmatter-pip-pov-toggle"
                onClick={() => {
                  const nextMode: '1p' | '3p' = viewMode === '3p' ? '1p' : '3p';
                  setViewMode(nextMode);
                  try {
                    iframeRef.current?.contentWindow?.postMessage(
                      { type: 'dm:setMode', mode: nextMode },
                      DARKMATTER_CORE_ORIGIN,
                    );
                  } catch {
                    /* ignore */
                  }
                }}
                title="Toggle 1st-Person POV vs 3rd-Person Over-Shoulder Camera (V)"
                className="px-1.5 py-0.5 rounded border border-cyan-400/45 bg-cyan-500/15 text-[9px] font-bold text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
              >
                {viewMode === '1p' ? '1P POV' : '3P CAM'}
              </button>
              {expedition && (
                <a
                  href={buildTagalongTownUrl(
                    liveWalkPose?.lat ?? expedition.lat,
                    liveWalkPose?.lng ?? expedition.lng,
                    expedition.label,
                  )}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="darkmatter-pip-tagalong"
                  title="Visit this location in Tagalong Town"
                  className="px-1.5 py-0.5 rounded border border-amber-400/45 bg-amber-500/12 text-[8.5px] font-bold uppercase text-amber-200 hover:bg-amber-500/25 transition-colors whitespace-nowrap"
                >
                  Town ↗
                </a>
              )}
            </>
          )}
          <a
            href={fullTabUrl}
            target="_blank"
            rel="noopener noreferrer"
            data-testid="darkmatter-pip-popout"
            title={
              isExpedition
                ? 'Inhabit Agent in Full-Screen DarkMatter 3D World'
                : isHearth
                  ? 'Open full-screen 3D Hearth Interior'
                  : 'Open full-screen DarkMatter 3D World'
            }
            className="p-1 rounded text-zinc-400 hover:text-cyan-200 hover:bg-white/[0.06] transition-colors"
          >
            <ExternalLink size={11} />
          </a>
          <button
            type="button"
            data-testid="darkmatter-pip-resize"
            onClick={() => setExpanded((v) => !v)}
            title={expanded ? 'Compact PiP' : 'Expand Split-View'}
            className="p-1 rounded text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer"
          >
            {expanded ? <Minimize2 size={11} /> : <Maximize2 size={11} />}
          </button>
          <button
            type="button"
            data-testid="darkmatter-pip-close"
            onClick={onClose}
            aria-label={
              isExpedition
                ? 'Close 3D Body Cam PiP'
                : isHearth
                  ? 'Close 3D Hearth PiP'
                  : 'Close 3D Agent Cam PiP'
            }
            className="p-1 rounded text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer"
          >
            <X size={12} />
          </button>
        </div>
      </div>

      {showTimesSquareControls && (
        <div
          data-testid="darkmatter-pip-holiday-controls"
          className="flex items-center justify-between gap-1.5 px-2.5 py-1 bg-[#090C14] border-b border-cyan-500/25 shrink-0"
        >
          <span className="text-[8.5px] font-bold tracking-[0.14em] uppercase text-amber-200/90 truncate">
            TIMES SQUARE LIVE
            {liveWalkPose?.holiday?.fireworksActive
              ? ' · 2027 FIREWORKS'
              : liveWalkPose?.holiday?.snowActive
                ? ' · SNOWFALL'
                : ''}
          </span>
          <div className="flex items-center gap-1 shrink-0">
            <button
              type="button"
              data-testid="pip-event-christmas-eve-btn"
              onClick={() => sendHolidayEvent('christmas_eve')}
              className={`px-1.5 py-0.5 rounded border text-[8.5px] font-bold uppercase tracking-wider cursor-pointer transition-colors ${
                holidayEvent === 'christmas_eve'
                  ? 'border-emerald-400/75 bg-emerald-500/25 text-emerald-100'
                  : 'border-white/15 bg-white/5 text-zinc-300 hover:border-emerald-400/50 hover:text-emerald-200'
              }`}
            >
              Christmas Eve
            </button>
            <button
              type="button"
              data-testid="pip-event-nye-btn"
              onClick={() => sendHolidayEvent('nye')}
              className={`px-1.5 py-0.5 rounded border text-[8.5px] font-bold uppercase tracking-wider cursor-pointer transition-colors ${
                holidayEvent === 'nye'
                  ? 'border-amber-400/75 bg-amber-500/25 text-amber-100'
                  : 'border-white/15 bg-white/5 text-zinc-300 hover:border-amber-400/50 hover:text-amber-200'
              }`}
            >
              NYE
            </button>
            <button
              type="button"
              data-testid="pip-event-drop-ball-btn"
              onClick={() =>
                sendHolidayEvent('nye', { triggerCountdown: true, countdownSeconds: 10 })
              }
              className="px-1.5 py-0.5 rounded border border-fuchsia-400/70 bg-fuchsia-500/20 text-[8.5px] font-bold uppercase tracking-wider text-fuchsia-100 hover:bg-fuchsia-500/32 cursor-pointer transition-colors"
              title="Trigger 10-second live NYE Crystal Ball Drop & 2027 Fireworks"
            >
              Drop Ball (10s)
            </button>
          </div>
        </div>
      )}

      <iframe
        ref={iframeRef}
        src={initialEmbedUrl}
        title={
          isExpedition && expedition
            ? `DarkMatter 3D Body Cam — ${expedition.label}`
            : isHearth
              ? 'Aither Hearth 3D Interior'
              : `DarkMatter 3D Agent Cam — @${pin!.handle}`
        }
        allow="autoplay; pointer-lock; fullscreen"
        data-testid="darkmatter-pip-iframe"
        className="w-full flex-1 border-0 bg-[#050608]"
      />
    </div>
  );
}
