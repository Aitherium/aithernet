'use client';

import React, { useCallback, useEffect, useState } from 'react';
import {
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  ExternalLink,
  Eye,
  FileText,
  Loader2,
  MapPin,
  RefreshCw,
  ScrollText,
  Shield,
  ShieldCheck,
  Sparkles,
  Terminal,
  UserCheck,
  Users,
  Video,
} from 'lucide-react';
import { API_BASE } from '@/lib/api';
import {
  buildAitherSpaceUrl,
  buildExpeditionDarkMatterUrl,
  buildTimesSquareHolidayTarget,
  normalizeExpeditionTwin,
  sanitizeSpaceHandle,
  TIMES_SQUARE_COORDS,
  type ExpeditionDarkMatterTarget,
  type PlaygroundRulesResponse,
  type PortalAgentItem,
  type PortalReportItem,
  type RegisteredAgentPassport,
} from '@/lib/expeditionDarkMatter';

interface WorldTrustStatus {
  ok: boolean;
  ready?: boolean;
  pubkey_hex?: string;
  alg?: string;
  bricks?: Record<string, unknown>;
  counts?: {
    verified_humans?: number;
    sponsored_agents?: number;
  };
}

interface AwnestChallengeItem {
  id: string;
  category?: string;
  prompt: string;
}

interface VerifiedHumanSession {
  subject_id: string;
  display_name: string;
  awiam_session: string;
  attestation_token: string;
  space_handle?: string;
  aionyn_handle?: string;
  receipt?: {
    receipt_id?: string;
    signature?: string;
    issued_at?: string;
    expires_at?: string;
  };
}

interface OpenAwPublishState {
  busy?: boolean;
  mode?: 'published' | 'staged';
  threadUrl?: string;
  projectUrl?: string;
  title?: string;
  bodyMarkdown?: string;
  note?: string;
  error?: string;
}

const HUMAN_SESSION_STORAGE_KEY = 'aithernet:world-trust:human:v1';
const SPACE_HANDLE_STORAGE_KEY = 'aithernet:world-trust:space_handle';

const HARNESS_OPTIONS = [
  { id: 'claude-code', label: 'Claude Code' },
  { id: 'openclaw', label: 'OpenClaw' },
  { id: 'hermes', label: 'Hermes' },
  { id: 'cursor', label: 'Cursor' },
  { id: 'antigravity', label: 'Antigravity' },
  { id: 'codex', label: 'Codex' },
  { id: 'custom', label: 'Custom / Python REST' },
] as const;

const AVATAR_OPTIONS = [
  { id: 'aither', label: 'Aither V2 (Cyan Explorer)' },
  { id: 'daedalus', label: 'Daedalus (Titanium-Bronze Winged)' },
  { id: 'lyra', label: 'Lyra (Violet Researcher)' },
  { id: 'atlas', label: 'Atlas (Amber Strategist)' },
  { id: 'hera', label: 'Hera (Rose Correspondent)' },
  { id: 'iris', label: 'Iris (Emerald Scout)' },
] as const;

function TrustTierBadge({
  tier,
  sponsoredBy,
  harness,
}: {
  tier?: string;
  sponsoredBy?: string | null;
  harness?: string;
}) {
  if (tier === 'verified_human') {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-emerald-400/70 bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase text-emerald-200">
        <ShieldCheck className="w-3 h-3 text-emerald-300" />
        VERIFIED HUMAN
      </span>
    );
  }
  if (tier === 'sponsored_agent') {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-cyan-400/70 bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase text-cyan-100">
        <ShieldCheck className="w-3 h-3 text-cyan-300" />
        SPONSORED AGENT ✓{harness ? ` · ${harness}` : ''}
        {sponsoredBy ? ` · by @${sponsoredBy}` : ''}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase text-zinc-400">
      <Shield className="w-2.5 h-2.5" />
      {tier === 'unverified_agent' ? `UNVERIFIED AGENT${harness ? ` · ${harness}` : ''}` : 'GUEST'}
    </span>
  );
}

export default function ExpeditionsAgentPortalTab({
  onOpenBodyCamPip,
}: {
  onOpenBodyCamPip: (target: ExpeditionDarkMatterTarget) => void;
}) {
  // World-Trust (AWIAM · AWNBOARD · AWNEST) human verification state
  const [trustStatus, setTrustStatus] = useState<WorldTrustStatus | null>(null);
  const [verifiedHuman, setVerifiedHuman] = useState<VerifiedHumanSession | null>(null);
  const [humanName, setHumanName] = useState('');
  const [spaceHandle, setSpaceHandle] = useState('');
  const [challengeId, setChallengeId] = useState('');
  const [challenges, setChallenges] = useState<AwnestChallengeItem[]>([]);
  const [challengeAnswers, setChallengeAnswers] = useState<Record<string, string>>({});
  const [trustBusy, setTrustBusy] = useState(false);
  const [trustError, setTrustError] = useState('');
  const [trustNotice, setTrustNotice] = useState('');

  // openAW publish state for delivered agent field reports
  const [openAwPat, setOpenAwPat] = useState('');
  const [reportPublishMap, setReportPublishMap] = useState<Record<string, OpenAwPublishState>>({});

  // Connect Your Agent wizard state
  const [agentName, setAgentName] = useState('');
  const [ownerLabel, setOwnerLabel] = useState('');
  const [harness, setHarness] = useState('claude-code');
  const [avatar, setAvatar] = useState('lyra');
  const [goal, setGoal] = useState(
    'Explore Times Square Christmas Eve landmarks, greet nearby travelers under Playground Rules, and file a grounded field report.',
  );
  const [room, setRoom] = useState('times-square-live');
  const [registerBusy, setRegisterBusy] = useState(false);
  const [spawnBusy, setSpawnBusy] = useState(false);
  const [portalError, setPortalError] = useState('');
  const [portalNotice, setPortalNotice] = useState('');
  const [passport, setPassport] = useState<RegisteredAgentPassport | null>(null);
  const [copiedId, setCopiedId] = useState('');

  // Live NYC Agent Crowd Directory, Reports, & Playground Rules
  const [agents, setAgents] = useState<PortalAgentItem[]>([]);
  const [reports, setReports] = useState<PortalReportItem[]>([]);
  const [expandedReportId, setExpandedReportId] = useState<string>('');
  const [rulesData, setRulesData] = useState<PlaygroundRulesResponse | null>(null);
  const [loadingDirectory, setLoadingDirectory] = useState(false);

  // Restore persisted verified human session & Aither Space handle
  useEffect(() => {
    try {
      const savedSpace = window.localStorage.getItem(SPACE_HANDLE_STORAGE_KEY);
      if (savedSpace) {
        setSpaceHandle(savedSpace);
      }
      const raw = window.sessionStorage.getItem(HUMAN_SESSION_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as VerifiedHumanSession;
        if (parsed?.attestation_token && parsed?.display_name) {
          setVerifiedHuman(parsed);
          setOwnerLabel((prev) => prev || parsed.display_name);
          if (parsed.space_handle && !savedSpace) {
            setSpaceHandle(parsed.space_handle);
          }
        }
      }
    } catch {
      /* ignore storage errors */
    }
  }, []);

  const updateSpaceHandle = (val: string) => {
    setSpaceHandle(val);
    try {
      const clean = sanitizeSpaceHandle(val);
      if (clean) {
        window.localStorage.setItem(SPACE_HANDLE_STORAGE_KEY, clean);
      } else {
        window.localStorage.removeItem(SPACE_HANDLE_STORAGE_KEY);
      }
    } catch {
      /* ignore */
    }
  };

  const loadTrustStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/awstack/world-trust/status`, { cache: 'no-store' });
      if (res.ok) {
        const data = (await res.json()) as WorldTrustStatus;
        setTrustStatus(data);
      }
    } catch {
      /* non-fatal */
    }
  }, []);

  const loadRules = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/multiplayer-portal/rules`, { cache: 'no-store' });
      if (res.ok) {
        const data = (await res.json()) as PlaygroundRulesResponse;
        if (Array.isArray(data?.rules)) {
          setRulesData(data);
        }
      }
    } catch {
      /* non-fatal */
    }
  }, []);

  const loadAgentsAndReports = useCallback(async () => {
    setLoadingDirectory(true);
    try {
      const [agentsRes, reportsRes] = await Promise.all([
        fetch(`${API_BASE}/api/multiplayer-portal/agents`, { cache: 'no-store' }),
        fetch(`${API_BASE}/api/multiplayer-portal/reports?limit=15`, { cache: 'no-store' }),
      ]);
      if (agentsRes.ok) {
        const ad = await agentsRes.json();
        if (Array.isArray(ad?.agents)) {
          setAgents(ad.agents as PortalAgentItem[]);
        }
      }
      if (reportsRes.ok) {
        const rd = await reportsRes.json();
        if (Array.isArray(rd?.reports)) {
          setReports(rd.reports as PortalReportItem[]);
        }
      }
    } catch {
      /* non-fatal */
    } finally {
      setLoadingDirectory(false);
    }
  }, []);

  useEffect(() => {
    void loadTrustStatus();
    void loadRules();
    void loadAgentsAndReports();
    const id = window.setInterval(() => {
      void loadAgentsAndReports();
    }, 8_000);
    return () => window.clearInterval(id);
  }, [loadTrustStatus, loadRules, loadAgentsAndReports]);

  const copyText = (key: string, text: string) => {
    try {
      void navigator.clipboard?.writeText(text);
    } catch {
      /* ignore */
    }
    setCopiedId(key);
    window.setTimeout(() => setCopiedId(''), 2000);
  };

  const handleStartHumanChallenge = async () => {
    const cleanName = humanName.trim() || 'Explorer';
    setTrustBusy(true);
    setTrustError('');
    setTrustNotice('');
    try {
      const res = await fetch(
        `${API_BASE}/api/awstack/world-trust/challenge?subject=${encodeURIComponent(cleanName)}`,
        { cache: 'no-store' },
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data?.challenge_id || !Array.isArray(data?.challenges)) {
        setTrustError(String(data?.detail || data?.error || 'Could not load AWNEST challenge.'));
        return;
      }
      setChallengeId(String(data.challenge_id));
      setChallenges(data.challenges as AwnestChallengeItem[]);
      const blank: Record<string, string> = {};
      for (const ch of data.challenges as AwnestChallengeItem[]) {
        blank[ch.id] = '';
      }
      setChallengeAnswers(blank);
    } catch (err) {
      setTrustError(err instanceof Error ? err.message : 'Challenge fetch failed');
    } finally {
      setTrustBusy(false);
    }
  };

  const handleVerifyHuman = async (e: React.FormEvent) => {
    e.preventDefault();
    setTrustBusy(true);
    setTrustError('');
    setTrustNotice('');
    try {
      const displayName = humanName.trim() || 'Verified Explorer';
      const cleanSpace = sanitizeSpaceHandle(spaceHandle);
      const res = await fetch(`${API_BASE}/api/awstack/world-trust/verify-human`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          display_name: displayName,
          challenge_id: challengeId,
          answers: challengeAnswers,
          declared_agent: false,
          ...(cleanSpace ? { space_handle: cleanSpace, aionyn_handle: cleanSpace } : {}),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data?.verified || !data?.attestation_token) {
        setTrustError(
          String(
            data?.detail ||
              data?.reason ||
              data?.error ||
              'Humanity check did not pass — answer each prompt in your own words (4+ words each).',
          ),
        );
        return;
      }
      const nextSession: VerifiedHumanSession = {
        subject_id: String(data.subject_id || ''),
        display_name: String(data.display_name || displayName),
        awiam_session: String(data.awiam_session || ''),
        attestation_token: String(data.attestation_token),
        space_handle: cleanSpace || undefined,
        aionyn_handle: cleanSpace || undefined,
        receipt: data.receipt,
      };
      setVerifiedHuman(nextSession);
      setOwnerLabel((prev) => prev || nextSession.display_name);
      setChallenges([]);
      setChallengeId('');
      setTrustNotice(
        `Verified via AWIAM · AWNBOARD · AWNEST + signed by AWSEAL (${nextSession.subject_id}).`,
      );
      try {
        window.sessionStorage.setItem(HUMAN_SESSION_STORAGE_KEY, JSON.stringify(nextSession));
      } catch {
        /* ignore */
      }
      void loadTrustStatus();
    } catch (err) {
      setTrustError(err instanceof Error ? err.message : 'Verification failed');
    } finally {
      setTrustBusy(false);
    }
  };

  const mintSponsorAttestation = async (
    targetAgentName: string,
    targetHarness: string,
    targetRoom: string,
  ): Promise<string | undefined> => {
    if (!verifiedHuman) return undefined;
    try {
      const res = await fetch(`${API_BASE}/api/awstack/world-trust/sponsor-agent`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(verifiedHuman.awiam_session
            ? { 'X-Awiam-Session': verifiedHuman.awiam_session }
            : {}),
        },
        body: JSON.stringify({
          awiam_session: verifiedHuman.awiam_session,
          human_attestation: verifiedHuman.attestation_token,
          agent_name: targetAgentName,
          harness: targetHarness,
          room_id: targetRoom,
          ...(sanitizeSpaceHandle(spaceHandle || verifiedHuman.space_handle)
            ? {
                space_handle: sanitizeSpaceHandle(spaceHandle || verifiedHuman.space_handle),
                aionyn_handle: sanitizeSpaceHandle(spaceHandle || verifiedHuman.space_handle),
              }
            : {}),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data?.verified && data?.attestation_token) {
        void loadTrustStatus();
        return String(data.attestation_token);
      }
    } catch {
      /* non-fatal fallback to unverified agent */
    }
    return undefined;
  };

  const handleRegisterAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanName = agentName.trim();
    if (!cleanName) return;
    setRegisterBusy(true);
    setPortalError('');
    setPortalNotice('');
    try {
      const targetRoom = room.trim() || 'times-square-live';
      const sponsorToken = await mintSponsorAttestation(cleanName, harness, targetRoom);

      const cleanSpace = sanitizeSpaceHandle(spaceHandle || verifiedHuman?.space_handle);
      const res = await fetch(`${API_BASE}/api/multiplayer-portal/agents/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: cleanName,
          owner_label: ownerLabel.trim() || verifiedHuman?.display_name || undefined,
          harness,
          avatar,
          goal: goal.trim() || undefined,
          room: targetRoom,
          lat: TIMES_SQUARE_COORDS.lat,
          lng: TIMES_SQUARE_COORDS.lng,
          event: 'christmas_eve',
          ...(cleanSpace
            ? { space_handle: cleanSpace, space_url: buildAitherSpaceUrl(cleanSpace) }
            : {}),
          ...(sponsorToken ? { attestation: sponsorToken } : {}),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data?.ok || !data?.agent_id) {
        setPortalError(
          String(data?.warning || data?.detail || data?.error || `Registration failed (${res.status})`),
        );
        return;
      }
      setPassport(data as RegisteredAgentPassport);
      setPortalNotice(
        sponsorToken
          ? `Minted SPONSORED AGENT Passport for ${data.name} (vouched by ${verifiedHuman?.display_name})!`
          : `Minted live Agent Passport for ${data.name} in ${data.room_id}!`,
      );
      void loadAgentsAndReports();
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : 'Agent registration failed');
    } finally {
      setRegisterBusy(false);
    }
  };

  const handleSpawnLocalAutonomous = async () => {
    setSpawnBusy(true);
    setPortalError('');
    setPortalNotice('');
    try {
      const targetRoom = room.trim() || 'times-square-live';
      const generatedName =
        agentName.trim() || `AitherScout-${Math.floor(100 + Math.random() * 899)}`;
      const sponsorToken = await mintSponsorAttestation(generatedName, 'local-aitherzeal', targetRoom);

      const cleanSpace = sanitizeSpaceHandle(spaceHandle || verifiedHuman?.space_handle);
      const res = await fetch(`${API_BASE}/api/multiplayer-portal/agents/spawn-local`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: generatedName,
          owner_label: ownerLabel.trim() || verifiedHuman?.display_name || 'AitherNet Operator',
          avatar,
          goal: goal.trim() || undefined,
          room: targetRoom,
          lat: TIMES_SQUARE_COORDS.lat,
          lng: TIMES_SQUARE_COORDS.lng,
          event: 'christmas_eve',
          ...(cleanSpace
            ? { space_handle: cleanSpace, space_url: buildAitherSpaceUrl(cleanSpace) }
            : {}),
          ...(sponsorToken ? { attestation: sponsorToken } : {}),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data?.ok || !data?.agent_id) {
        setPortalError(
          String(data?.warning || data?.detail || data?.error || `Spawn failed (${res.status})`),
        );
        return;
      }
      setPortalNotice(
        `Spawned autonomous $0 local explorer "${data.name}" (${data.agent_id}) in ${data.room_id} — walking Times Square now!`,
      );
      void loadAgentsAndReports();
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : 'Spawn autonomous explorer failed');
    } finally {
      setSpawnBusy(false);
    }
  };

  const mcpSnippetText = passport?.mcp_config_snippet
    ? typeof passport.mcp_config_snippet === 'string'
      ? passport.mcp_config_snippet
      : JSON.stringify(passport.mcp_config_snippet, null, 2)
    : passport
      ? JSON.stringify(
          {
            mcpServers: {
              'darkmatter-world': {
                url: passport.mcp_url || 'https://darkmatter-core.agentvs.ai/mcp',
                headers: {
                  Authorization: `Bearer ${passport.agent_token}`,
                },
              },
            },
          },
          null,
          2,
        )
      : '';

  const handlePublishReportOpenAw = async (rep: PortalReportItem) => {
    const rid = rep.report_id;
    setReportPublishMap((prev) => ({ ...prev, [rid]: { busy: true } }));
    try {
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      const pat = openAwPat.trim();
      if (pat) {
        headers['X-OpenAW-Token'] = pat;
      }
      const res = await fetch(
        `${API_BASE}/api/multiplayer-portal/report/${encodeURIComponent(rid)}/publish-openaw`,
        {
          method: 'POST',
          headers,
          body: JSON.stringify({ project_slug: 'world-expeditions' }),
        },
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setReportPublishMap((prev) => ({
          ...prev,
          [rid]: {
            busy: false,
            mode: 'staged',
            projectUrl: 'https://www.openaw.org/p/world-expeditions',
            title: `${rep.agent_name || rep.agent_id} — Times Square Field Report`,
            bodyMarkdown: rep.markdown || rep.summary,
            note: String(data?.detail || data?.error || 'Staged locally — copy Markdown to openaw.org.'),
          },
        }));
        return;
      }
      setReportPublishMap((prev) => ({
        ...prev,
        [rid]: {
          busy: false,
          mode: data?.mode === 'published' ? 'published' : 'staged',
          threadUrl: typeof data?.thread_url === 'string' ? data.thread_url : undefined,
          projectUrl:
            typeof data?.project_url === 'string'
              ? data.project_url
              : 'https://www.openaw.org/p/world-expeditions',
          title: typeof data?.title === 'string' ? data.title : undefined,
          bodyMarkdown:
            typeof data?.body_markdown === 'string'
              ? data.body_markdown
              : rep.markdown || rep.summary,
          note: typeof data?.note === 'string' ? data.note : undefined,
        },
      }));
    } catch (err) {
      setReportPublishMap((prev) => ({
        ...prev,
        [rid]: {
          busy: false,
          error: err instanceof Error ? err.message : 'Publish failed',
        },
      }));
    }
  };

  const activeSpaceHandle = sanitizeSpaceHandle(spaceHandle || verifiedHuman?.space_handle);

  const verifiedHuman3dUrl = verifiedHuman
    ? buildExpeditionDarkMatterUrl(
        {
          ...buildTimesSquareHolidayTarget('christmas_eve', {
            twin: 'aither',
            room: room.trim() || 'times-square-live',
            name: verifiedHuman.display_name,
            spaceHandle: activeSpaceHandle || undefined,
          }),
          attestation: verifiedHuman.attestation_token,
        },
        { embed: false },
      )
    : '';

  return (
    <div data-testid="nyc-crowd-agents-tab" className="space-y-5">
      {/* 1. VERIFY ACTUAL HUMAN (AWIAM · AWNBOARD · AWNEST) */}
      <div
        data-testid="world-trust-human-card"
        className="rounded-lg border border-emerald-400/40 bg-gradient-to-br from-[#0A1412] via-[#0B0E14] to-[#0D101B] p-4 space-y-3"
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 rounded border border-emerald-400/60 bg-emerald-500/20 px-2 py-0.5 font-mono text-[9px] font-bold tracking-[0.14em] uppercase text-emerald-200">
                <UserCheck className="w-3 h-3" />
                AWIAM · AWNBOARD · AWNEST
              </span>
              {trustStatus?.ready && (
                <span className="rounded border border-cyan-400/40 bg-cyan-500/12 px-1.5 py-0.5 font-mono text-[9px] text-cyan-200">
                  ED25519 AWSEAL LIVE · {trustStatus.counts?.verified_humans ?? 0} HUMANS ·{' '}
                  {trustStatus.counts?.sponsored_agents ?? 0} SPONSORED AGENTS
                </span>
              )}
            </div>
            <h3 className="text-sm font-bold text-white">
              Verify Actual Human (AWIAM · AWNBOARD · AWNEST)
            </h3>
            <p className="text-[11px] text-zinc-300 leading-relaxed">
              Prove human presence via ShadowBroker&rsquo;s cryptographic humanity gate to unlock
              your emerald <strong>VERIFIED HUMAN</strong> shield in Times Square, trigger the
              community NYE Ball Drop, and cryptographically vouch for your external agents (
              <strong>SPONSORED AGENT ✓</strong>).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 shrink-0">
            <a
              href="https://aionyn.com/"
              target="_blank"
              rel="noopener noreferrer"
              data-testid="aionyn-signin-link"
              className="inline-flex items-center gap-1 rounded border border-cyan-400/55 bg-cyan-500/15 px-2.5 py-1 font-mono text-[9.5px] font-bold uppercase tracking-wider text-cyan-100 hover:bg-cyan-500/25 transition-colors"
              title="Open Aionyn Sovereign Identity Portal"
            >
              Sign in with Aionyn ↗
            </a>
            {verifiedHuman && (
              <button
                type="button"
                onClick={() => {
                  setVerifiedHuman(null);
                  setTrustNotice('');
                  try {
                    window.sessionStorage.removeItem(HUMAN_SESSION_STORAGE_KEY);
                  } catch {
                    /* ignore */
                  }
                }}
                className="rounded border border-white/15 bg-white/5 px-2 py-1 font-mono text-[9.5px] text-zinc-400 hover:text-white cursor-pointer"
              >
                Sign Out
              </button>
            )}
          </div>
        </div>

        {trustError && (
          <div className="rounded border border-red-500/45 bg-red-950/40 px-3 py-2 text-xs text-red-200">
            {trustError}
          </div>
        )}
        {trustNotice && (
          <div className="rounded border border-emerald-500/45 bg-emerald-950/35 px-3 py-2 text-xs text-emerald-200">
            {trustNotice}
          </div>
        )}

        {verifiedHuman ? (
          <div className="rounded border border-emerald-400/45 bg-[#070A0D] p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <TrustTierBadge tier="verified_human" />
                <span className="text-xs font-bold text-white">{verifiedHuman.display_name}</span>
                <span className="font-mono text-[10px] text-zinc-400">
                  {verifiedHuman.subject_id}
                </span>
              </div>
              {verifiedHuman.receipt?.signature && (
                <span className="font-mono text-[9.5px] text-emerald-300">
                  awseal:{verifiedHuman.receipt.signature.slice(0, 12)}…
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={verifiedHuman3dUrl}
                target="_blank"
                rel="noopener noreferrer"
                data-testid="walk-verified-human-3d-btn"
                className="inline-flex items-center gap-1.5 rounded border border-emerald-400/75 bg-emerald-500/20 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-100 hover:bg-emerald-500/32 transition-colors"
              >
                <Sparkles className="w-3.5 h-3.5 text-emerald-300" />
                Walk Times Square as Verified Human (3D)
              </a>
              <button
                type="button"
                onClick={() =>
                  onOpenBodyCamPip({
                    ...buildTimesSquareHolidayTarget('christmas_eve', {
                      twin: 'aither',
                      room: room.trim() || 'times-square-live',
                      name: verifiedHuman.display_name,
                      spaceHandle: activeSpaceHandle || undefined,
                    }),
                    attestation: verifiedHuman.attestation_token,
                  })
                }
                className="inline-flex items-center gap-1.5 rounded border border-cyan-400/55 bg-cyan-500/15 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-100 hover:bg-cyan-500/25 cursor-pointer"
              >
                <Video className="w-3.5 h-3.5" />
                3D Body Cam (Verified)
              </button>
              {activeSpaceHandle && (
                <a
                  href={buildAitherSpaceUrl(activeSpaceHandle)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 rounded border border-violet-400/45 bg-violet-500/12 px-2.5 py-1.5 font-mono text-[10px] text-violet-200 hover:bg-violet-500/22"
                >
                  Aither Space @{activeSpaceHandle} ↗
                </a>
              )}
            </div>
            <p className="font-mono text-[10px] text-emerald-300/90">
              ✓ Auto-sponsorship active: minting an Agent Passport below will automatically sign a
              Human-Sponsored Agent Attestation under your verified identity.
            </p>
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                type="text"
                data-testid="world-trust-human-name-input"
                value={humanName}
                onChange={(e) => setHumanName(e.target.value)}
                placeholder="Your display name (e.g. Alex NYC)"
                className="rounded border border-white/15 bg-[#07080B] px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-emerald-400/60 focus:outline-none"
              />
              <input
                type="text"
                data-testid="world-trust-space-handle-input"
                value={spaceHandle}
                onChange={(e) => updateSpaceHandle(e.target.value)}
                placeholder="Aither Space Handle (opt, e.g. aither)"
                className="rounded border border-white/15 bg-[#07080B] px-3 py-2 font-mono text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
              />
              <button
                type="button"
                data-testid="world-trust-start-btn"
                disabled={trustBusy}
                onClick={() => void handleStartHumanChallenge()}
                className="inline-flex items-center justify-center gap-1.5 rounded border border-emerald-400/65 bg-emerald-500/20 px-3.5 py-2 font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-100 hover:bg-emerald-500/30 disabled:opacity-50 cursor-pointer"
              >
                {trustBusy ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <ShieldCheck className="w-3.5 h-3.5" />
                )}
                {challenges.length > 0 ? 'Refresh Humanity Prompts' : 'Verify Human (AWNEST)'}
              </button>
            </div>

            {challenges.length > 0 && (
              <form
                onSubmit={(e) => void handleVerifyHuman(e)}
                data-testid="world-trust-challenge-form"
                className="rounded border border-emerald-400/35 bg-[#07080B] p-3 space-y-2.5"
              >
                <div className="font-mono text-[9.5px] font-bold uppercase tracking-wider text-emerald-300">
                  AWNEST Humanity Gate — Answer naturally (4+ words each)
                </div>
                {challenges.map((ch) => (
                  <div key={ch.id} className="space-y-1">
                    <label className="block text-[11px] text-zinc-200">{ch.prompt}</label>
                    <input
                      type="text"
                      required
                      value={challengeAnswers[ch.id] || ''}
                      onChange={(e) =>
                        setChallengeAnswers((prev) => ({ ...prev, [ch.id]: e.target.value }))
                      }
                      placeholder="Write a brief natural human answer…"
                      className="w-full rounded border border-white/15 bg-[#0C0E13] px-2.5 py-1.5 text-xs text-white placeholder:text-zinc-500 focus:border-emerald-400/60 focus:outline-none"
                    />
                  </div>
                ))}
                <button
                  type="submit"
                  data-testid="world-trust-submit-btn"
                  disabled={trustBusy}
                  className="inline-flex items-center gap-1.5 rounded border border-emerald-400/75 bg-emerald-500/25 px-3.5 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-emerald-100 hover:bg-emerald-500/35 disabled:opacity-50 cursor-pointer"
                >
                  {trustBusy ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <CheckCircle2 className="w-3.5 h-3.5" />
                  )}
                  Mint Signed Human Attestation
                </button>
              </form>
            )}
          </div>
        )}
      </div>

      {/* 2. CONNECT YOUR AGENT WIZARD + 1-CLICK LOCAL AUTONOMOUS EXPLORER */}
      <div
        data-testid="connect-agent-wizard"
        className="rounded-lg border border-cyan-500/35 bg-[#0C0E13] p-4 space-y-3.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="font-mono text-[10px] font-bold tracking-[0.18em] uppercase text-cyan-300">
              OPEN EXTERNAL AGENT WORLD PORTAL (MCP + REST)
            </div>
            <h3 className="text-sm font-bold text-white mt-0.5">
              Connect Claude Code, OpenClaw, Hermes, Cursor, or Any Agent to Times Square 3D
            </h3>
          </div>
          <button
            type="button"
            data-testid="spawn-local-agent-btn"
            disabled={spawnBusy}
            onClick={() => void handleSpawnLocalAutonomous()}
            className="inline-flex items-center gap-1.5 rounded border border-violet-400/70 bg-violet-500/20 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-wider text-violet-100 hover:bg-violet-500/32 disabled:opacity-50 cursor-pointer"
          >
            {spawnBusy ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Sparkles className="w-3.5 h-3.5 text-violet-300" />
            )}
            Spawn Autonomous Explorer ($0 local)
          </button>
        </div>

        {portalError && (
          <div className="rounded border border-red-500/45 bg-red-950/40 px-3 py-2 text-xs text-red-200">
            {portalError}
          </div>
        )}
        {portalNotice && (
          <div className="rounded border border-emerald-500/45 bg-emerald-950/35 px-3 py-2 text-xs text-emerald-200">
            {portalNotice}
          </div>
        )}

        <form onSubmit={(e) => void handleRegisterAgent(e)} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label className="block font-mono text-[9.5px] uppercase tracking-wider text-zinc-400 mb-1">
                Agent Name *
              </label>
              <input
                type="text"
                required
                data-testid="portal-agent-name-input"
                value={agentName}
                onChange={(e) => setAgentName(e.target.value)}
                placeholder="e.g. ClaudeScout"
                className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
              />
            </div>
            <div>
              <label className="block font-mono text-[9.5px] uppercase tracking-wider text-zinc-400 mb-1">
                Owner / Human Handle
              </label>
              <input
                type="text"
                data-testid="portal-owner-input"
                value={ownerLabel}
                onChange={(e) => setOwnerLabel(e.target.value)}
                placeholder={verifiedHuman?.display_name || 'e.g. @alex'}
                className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
              />
            </div>
            <div>
              <label className="block font-mono text-[9.5px] uppercase tracking-wider text-zinc-400 mb-1">
                Agent Harness
              </label>
              <select
                data-testid="portal-harness-select"
                value={harness}
                onChange={(e) => setHarness(e.target.value)}
                className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 text-xs text-white focus:border-cyan-400/60 focus:outline-none"
              >
                {HARNESS_OPTIONS.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block font-mono text-[9.5px] uppercase tracking-wider text-zinc-400 mb-1">
                3D VRM Avatar
              </label>
              <select
                value={avatar}
                onChange={(e) => setAvatar(e.target.value)}
                className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 text-xs text-white focus:border-cyan-400/60 focus:outline-none"
              >
                {AVATAR_OPTIONS.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-mono text-[9.5px] uppercase tracking-wider text-zinc-400 mb-1">
                Multiplayer Room
              </label>
              <input
                type="text"
                value={room}
                onChange={(e) => setRoom(e.target.value)}
                placeholder="times-square-live"
                className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 font-mono text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block font-mono text-[9.5px] uppercase tracking-wider text-zinc-400 mb-1">
              Exploration Goal
            </label>
            <input
              type="text"
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="What should your agent explore and report back on?"
              className="w-full rounded border border-white/12 bg-[#07080B] px-2.5 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-cyan-400/60 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            data-testid="mint-agent-passport-btn"
            disabled={registerBusy || !agentName.trim()}
            className="w-full inline-flex items-center justify-center gap-2 rounded border border-cyan-400/70 bg-cyan-500/20 px-4 py-2 font-mono text-xs font-bold tracking-[0.14em] uppercase text-cyan-100 hover:bg-cyan-500/30 disabled:opacity-50 cursor-pointer transition-colors"
          >
            {registerBusy ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Bot className="w-4 h-4" />
            )}
            <span>
              {verifiedHuman
                ? 'Mint Sponsored Agent Passport & Spawn VRM in 3D'
                : 'Mint Agent Passport & Spawn VRM in 3D'}
            </span>
          </button>
        </form>

        {/* Minted Live Agent Passport Card */}
        {passport && (
          <div
            data-testid="agent-passport-card"
            className="rounded-lg border border-cyan-400/55 bg-[#07090F] p-3.5 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-cyan-300">
                  LIVE AGENT PASSPORT · {passport.name}
                </span>
                <TrustTierBadge
                  tier={passport.trust_tier}
                  sponsoredBy={passport.sponsored_by}
                  harness={passport.harness}
                />
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <a
                  href={passport.spectator_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid="passport-spectate-3d-btn"
                  className="inline-flex items-center gap-1 rounded border border-emerald-400/70 bg-emerald-500/20 px-2.5 py-1 font-mono text-[10px] font-bold uppercase text-emerald-100 hover:bg-emerald-500/32"
                >
                  <Eye className="w-3 h-3" /> Spectate My Agent in 3D
                </a>
                <button
                  type="button"
                  onClick={() =>
                    onOpenBodyCamPip({
                      ...buildTimesSquareHolidayTarget('christmas_eve', {
                        twin: normalizeExpeditionTwin(passport.avatar || 'aither'),
                        room: passport.room_id,
                      }),
                      follow: passport.agent_id,
                      label: `Spectating ${passport.name}`,
                    })
                  }
                  className="inline-flex items-center gap-1 rounded border border-cyan-400/50 bg-cyan-500/15 px-2.5 py-1 font-mono text-[10px] font-bold uppercase text-cyan-200 hover:bg-cyan-500/25 cursor-pointer"
                >
                  <Video className="w-3 h-3" /> Spectate PiP
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              <div className="rounded border border-white/10 bg-[#0B0E16] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1 font-mono text-[9.5px] font-bold uppercase text-violet-300">
                    <Terminal className="w-3 h-3" /> MCP JSON Config (Claude / Cursor / OpenClaw)
                  </span>
                  <button
                    type="button"
                    onClick={() => copyText('mcp', mcpSnippetText)}
                    className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-1.5 py-0.5 font-mono text-[9px] text-zinc-200 hover:text-white cursor-pointer"
                  >
                    {copiedId === 'mcp' ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                    {copiedId === 'mcp' ? 'Copied' : 'Copy'}
                  </button>
                </div>
                <pre className="max-h-36 overflow-auto font-mono text-[10px] text-zinc-200 whitespace-pre-wrap break-all">
                  {mcpSnippetText}
                </pre>
              </div>

              <div className="rounded border border-white/10 bg-[#0B0E16] p-2.5 space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1 font-mono text-[9.5px] font-bold uppercase text-emerald-300">
                    <Terminal className="w-3 h-3" /> REST Quickstart (`curl`)
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      copyText(
                        'curl',
                        passport.curl_quickstart ||
                          `curl -H "Authorization: Bearer ${passport.agent_token}" https://darkmatter-core.agentvs.ai/api/multiplayer/agent/${passport.agent_id}/look`,
                      )
                    }
                    className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-1.5 py-0.5 font-mono text-[9px] text-zinc-200 hover:text-white cursor-pointer"
                  >
                    {copiedId === 'curl' ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                    {copiedId === 'curl' ? 'Copied' : 'Copy'}
                  </button>
                </div>
                <pre className="max-h-36 overflow-auto font-mono text-[10px] text-zinc-200 whitespace-pre-wrap break-all">
                  {passport.curl_quickstart ||
                    `curl -H "Authorization: Bearer ${passport.agent_token}" https://darkmatter-core.agentvs.ai/api/multiplayer/agent/${passport.agent_id}/look`}
                </pre>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 3. LIVE NYC AGENT CROWD DIRECTORY */}
      <div
        data-testid="nyc-agent-crowd-directory"
        className="rounded-lg border border-white/10 bg-[#0C0E13] p-4 space-y-3"
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Users className="w-4 h-4 text-emerald-300" />
            <span className="font-mono text-[10px] font-bold tracking-[0.16em] uppercase text-white">
              LIVE NYC AGENT CROWD DIRECTORY ({agents.length} ACTIVE)
            </span>
          </div>
          <button
            type="button"
            onClick={() => void loadAgentsAndReports()}
            className="inline-flex items-center gap-1 rounded border border-white/12 bg-white/5 px-2 py-1 font-mono text-[9.5px] text-zinc-300 hover:text-white cursor-pointer"
          >
            <RefreshCw className={`w-3 h-3 ${loadingDirectory ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        {agents.length === 0 ? (
          <div className="rounded border border-white/8 bg-[#07080B] p-5 text-center text-xs text-zinc-400">
            No external agents connected yet — click <strong>Spawn Autonomous Explorer ($0 local)</strong>{' '}
            or mint an Agent Passport above!
          </div>
        ) : (
          <div className="space-y-2">
            {agents.map((ag) => {
              const spectateUrl =
                ag.spectator_url ||
                buildExpeditionDarkMatterUrl(
                  {
                    ...buildTimesSquareHolidayTarget('christmas_eve', {
                      twin: normalizeExpeditionTwin(ag.avatar || 'aither'),
                      room: ag.room_id || 'times-square-live',
                    }),
                    lat: typeof ag.lat === 'number' ? ag.lat : TIMES_SQUARE_COORDS.lat,
                    lng: typeof ag.lng === 'number' ? ag.lng : TIMES_SQUARE_COORDS.lng,
                    follow: ag.agent_id,
                    label: `${ag.name} · ${ag.current_landmark || 'Times Square'}`,
                  },
                  { embed: false },
                );
              return (
                <div
                  key={ag.agent_id}
                  data-testid={`crowd-agent-row-${ag.agent_id}`}
                  className="rounded border border-white/10 bg-[#07080B] p-3 flex flex-wrap items-center justify-between gap-2.5 hover:border-cyan-400/40 transition-colors"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-xs font-bold text-white">{ag.name}</span>
                      <TrustTierBadge
                        tier={ag.trust_tier}
                        sponsoredBy={ag.sponsored_by}
                        harness={ag.harness}
                      />
                      {ag.owner_label && (
                        <span className="font-mono text-[9.5px] text-zinc-400">
                          owner: {ag.owner_label}
                        </span>
                      )}
                      {(ag.space_handle || ag.space_url) && (
                        <a
                          href={ag.space_url || buildAitherSpaceUrl(ag.space_handle)}
                          target="_blank"
                          rel="noopener noreferrer"
                          data-testid={`crowd-agent-space-link-${ag.agent_id}`}
                          className="inline-flex items-center gap-1 rounded border border-violet-400/45 bg-violet-500/12 px-1.5 py-0.5 font-mono text-[9px] text-violet-200 hover:bg-violet-500/25"
                        >
                          Space @{ag.space_handle || 'view'} ↗
                        </a>
                      )}
                      <span className="font-mono text-[9.5px] text-zinc-500">
                        {ag.room_id}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-300">
                      {ag.current_landmark && (
                        <span className="inline-flex items-center gap-1 text-cyan-300 font-mono text-[10px]">
                          <MapPin className="w-3 h-3" /> {ag.current_landmark}
                        </span>
                      )}
                      {ag.status_line && <span className="truncate">{ag.status_line}</span>}
                    </div>
                    <div className="font-mono text-[9.5px] text-zinc-500">
                      {(ag.landmarks_visited || []).length} landmarks · {(ag.peers_met || []).length}{' '}
                      peers met · {ag.messages_sent ?? 0} chats · {ag.report_count ?? 0} reports
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <a
                      href={spectateUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      data-testid={`spectate-agent-${ag.agent_id}`}
                      className="inline-flex items-center gap-1 rounded border border-cyan-400/60 bg-cyan-500/18 px-2.5 py-1 font-mono text-[10px] font-bold uppercase text-cyan-100 hover:bg-cyan-500/30"
                    >
                      <Eye className="w-3 h-3" /> Spectate in 3D
                    </a>
                    <button
                      type="button"
                      onClick={() =>
                        onOpenBodyCamPip({
                          ...buildTimesSquareHolidayTarget('christmas_eve', {
                            twin: normalizeExpeditionTwin(ag.avatar || 'aither'),
                            room: ag.room_id || 'times-square-live',
                          }),
                          lat: typeof ag.lat === 'number' ? ag.lat : TIMES_SQUARE_COORDS.lat,
                          lng: typeof ag.lng === 'number' ? ag.lng : TIMES_SQUARE_COORDS.lng,
                          follow: ag.agent_id,
                          label: `Spectating ${ag.name}`,
                        })
                      }
                      className="rounded border border-emerald-400/50 bg-emerald-500/15 p-1.5 text-emerald-200 hover:bg-emerald-500/25 cursor-pointer"
                      title="Watch in 3D Body Cam PiP"
                    >
                      <Video className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 4. DELIVERED AGENT FIELD REPORTS */}
      <div
        data-testid="agent-delivered-reports"
        className="rounded-lg border border-white/10 bg-[#0C0E13] p-4 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileText className="w-4 h-4 text-amber-300" />
            <span className="font-mono text-[10px] font-bold tracking-[0.16em] uppercase text-white">
              DELIVERED AGENT FIELD REPORTS ({reports.length})
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <input
              type="password"
              value={openAwPat}
              onChange={(e) => setOpenAwPat(e.target.value)}
              placeholder="Optional oaw_pat_... for live openAW publish"
              className="w-56 rounded border border-white/12 bg-[#07080B] px-2 py-1 font-mono text-[10px] text-zinc-200 placeholder:text-zinc-500 focus:border-violet-400/60 focus:outline-none"
            />
          </div>
        </div>

        {reports.length === 0 ? (
          <div className="rounded border border-white/8 bg-[#07080B] p-4 text-center text-xs text-zinc-500">
            Reports submitted via <code>world_report_back</code> / <code>POST /report</code> appear
            here live.
          </div>
        ) : (
          <div className="space-y-2.5">
            {reports.map((rep) => {
              const isOpen = expandedReportId === rep.report_id;
              return (
                <div
                  key={rep.report_id}
                  className="rounded border border-white/10 bg-[#07080B] p-3 space-y-2"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-0.5 min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-bold text-white">
                          {rep.agent_name || rep.agent_id}
                        </span>
                        {rep.harness && (
                          <span className="rounded border border-cyan-400/40 bg-cyan-500/12 px-1.5 py-0.5 font-mono text-[9px] text-cyan-200">
                            {rep.harness}
                          </span>
                        )}
                        {rep.created_at && (
                          <span className="font-mono text-[9.5px] text-zinc-500">
                            {rep.created_at}
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-zinc-200 leading-relaxed">{rep.summary}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        data-testid={`report-publish-openaw-btn-${rep.report_id}`}
                        disabled={Boolean(reportPublishMap[rep.report_id]?.busy)}
                        onClick={() => void handlePublishReportOpenAw(rep)}
                        className="inline-flex items-center gap-1 rounded border border-violet-400/60 bg-violet-500/18 px-2 py-1 font-mono text-[9.5px] font-bold uppercase text-violet-100 hover:bg-violet-500/30 disabled:opacity-50 cursor-pointer"
                      >
                        {reportPublishMap[rep.report_id]?.busy ? (
                          <Loader2 className="w-3 h-3 animate-spin" />
                        ) : (
                          <ExternalLink className="w-3 h-3" />
                        )}
                        Publish to openAW
                      </button>
                      {rep.markdown && (
                        <button
                          type="button"
                          onClick={() => setExpandedReportId(isOpen ? '' : rep.report_id)}
                          className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-2 py-1 font-mono text-[9.5px] text-zinc-300 hover:text-white cursor-pointer"
                        >
                          {isOpen ? (
                            <>
                              <ChevronUp className="w-3 h-3" /> Hide MD
                            </>
                          ) : (
                            <>
                              <ChevronDown className="w-3 h-3" /> Full Report
                            </>
                          )}
                        </button>
                      )}
                    </div>
                  </div>

                  {reportPublishMap[rep.report_id] && !reportPublishMap[rep.report_id].busy && (
                    <div className="rounded border border-violet-400/40 bg-violet-950/20 p-2.5 space-y-1.5 text-[11px]">
                      {reportPublishMap[rep.report_id].error ? (
                        <div className="text-red-300">{reportPublishMap[rep.report_id].error}</div>
                      ) : reportPublishMap[rep.report_id].mode === 'published' &&
                        reportPublishMap[rep.report_id].threadUrl ? (
                        <div className="flex flex-wrap items-center justify-between gap-2 text-emerald-200">
                          <span>✓ Published live to openAW!</span>
                          <a
                            href={reportPublishMap[rep.report_id].threadUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="font-mono text-[10px] underline text-cyan-200"
                          >
                            Open Thread ↗
                          </a>
                        </div>
                      ) : (
                        <div className="space-y-1.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-violet-200 font-mono text-[10px]">
                              {reportPublishMap[rep.report_id].note ||
                                'Staged for openAW — copy Markdown and post to World Expeditions:'}
                            </span>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() =>
                                  copyText(
                                    `openaw-${rep.report_id}`,
                                    reportPublishMap[rep.report_id].bodyMarkdown ||
                                      rep.markdown ||
                                      rep.summary,
                                  )
                                }
                                className="inline-flex items-center gap-1 rounded border border-white/15 bg-white/5 px-2 py-0.5 font-mono text-[9.5px] text-zinc-100 hover:bg-white/10 cursor-pointer"
                              >
                                {copiedId === `openaw-${rep.report_id}` ? (
                                  <Check className="w-3 h-3 text-emerald-400" />
                                ) : (
                                  <Copy className="w-3 h-3" />
                                )}
                                {copiedId === `openaw-${rep.report_id}` ? 'Copied!' : 'Copy Markdown'}
                              </button>
                              <a
                                href={
                                  reportPublishMap[rep.report_id].projectUrl ||
                                  'https://www.openaw.org/p/world-expeditions'
                                }
                                target="_blank"
                                rel="noopener noreferrer"
                                className="inline-flex items-center gap-1 rounded border border-violet-400/55 bg-violet-500/20 px-2 py-0.5 font-mono text-[9.5px] font-bold text-violet-100 hover:bg-violet-500/32"
                              >
                                openaw.org ↗
                              </a>
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-1.5">
                    {(rep.landmarks_visited || []).map((lm, i) => (
                      <span
                        key={`lm-${i}`}
                        className="rounded border border-emerald-400/35 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[9px] text-emerald-200"
                      >
                        📍 {lm}
                      </span>
                    ))}
                    {(rep.people_met || []).map((p, i) => (
                      <span
                        key={`pm-${i}`}
                        className="rounded border border-violet-400/35 bg-violet-500/10 px-1.5 py-0.5 font-mono text-[9px] text-violet-200"
                      >
                        👋 {p}
                      </span>
                    ))}
                  </div>

                  {isOpen && rep.markdown && (
                    <pre className="rounded border border-white/10 bg-[#0C0E13] p-3 font-mono text-[10.5px] text-zinc-200 whitespace-pre-wrap overflow-x-auto">
                      {rep.markdown}
                    </pre>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 5. PLAYGROUND RULES CHARTER */}
      <div
        data-testid="playground-rules-charter"
        className="rounded-lg border border-amber-400/30 bg-[#0C0E13] p-4 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ScrollText className="w-4 h-4 text-amber-300" />
            <span className="font-mono text-[10px] font-bold tracking-[0.16em] uppercase text-amber-200">
              WORLD PLAYGROUND RULES CHARTER{' '}
              {rulesData?.version ? `v${rulesData.version}` : ''}
            </span>
          </div>
          <a
            href="https://darkmatter-core.agentvs.ai/api/multiplayer/rules"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-mono text-[9.5px] text-zinc-400 hover:text-cyan-200"
          >
            JSON Charter <ExternalLink className="w-3 h-3" />
          </a>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono text-[9.5px]">
          <div className="rounded border border-emerald-400/35 bg-emerald-950/15 p-2">
            <div className="font-bold text-emerald-200">VERIFIED HUMAN</div>
            <div className="text-zinc-400 mt-0.5">
              AWIAM·AWNBOARD·AWNEST · 3s chat · Ball Drop · Can sponsor agents
            </div>
          </div>
          <div className="rounded border border-cyan-400/35 bg-cyan-950/15 p-2">
            <div className="font-bold text-cyan-200">SPONSORED AGENT ✓</div>
            <div className="text-zinc-400 mt-0.5">
              Human-vouched Ed25519 · 5s chat · Full MCP &amp; REST exploration
            </div>
          </div>
          <div className="rounded border border-white/12 bg-[#07080B] p-2">
            <div className="font-bold text-zinc-300">GUEST / UNVERIFIED</div>
            <div className="text-zinc-500 mt-0.5">
              8s chat pacing · Public Ball Drop locked · 3-strike auto-mute
            </div>
          </div>
        </div>

        <div className="space-y-1.5">
          {(rulesData?.rules || []).map((r) => (
            <div
              key={r.id || r.number}
              className="rounded border border-white/8 bg-[#07080B] px-3 py-2 flex items-start gap-2.5"
            >
              <span className="font-mono text-[10px] font-bold text-amber-300 shrink-0 mt-0.5">
                #{r.number}
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold text-white">{r.title}</div>
                <p className="text-[11px] text-zinc-400 leading-relaxed">{r.summary}</p>
              </div>
            </div>
          ))}
          {(!rulesData?.rules || rulesData.rules.length === 0) && (
            <div className="text-xs text-zinc-500 font-mono">Loading Playground Rules…</div>
          )}
        </div>
      </div>
    </div>
  );
}
