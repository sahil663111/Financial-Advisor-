'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import { AccentTheme, useTheme } from '@/contexts/ThemeContext';
import { businessOrg as orgApi } from '@/lib/api';
import { dispatchUIAction, PageAdapter } from '@/lib/jarvis/actions';
import { jarvisApi } from '@/lib/jarvis/api';
import { DoubleClapDetector, TransientEvent } from '@/lib/jarvis/audio/clapDetector';
import {
  BrowserTTSProvider,
  playAckChime,
  WebSpeechSTTProvider,
} from '@/lib/jarvis/audio/providers';
import { ROUTE_PATHS } from '@/lib/jarvis/routes';
import type {
  ApprovalProposal,
  FrontendContextEnvelope,
  JarvisChartSpec,
  JarvisEventRecord,
  JarvisMessage,
  JarvisPreferences,
  JarvisRuntimeState,
  JarvisStepResult,
  ProactiveAlert,
  UIActionDirective,
} from '@/lib/jarvis/types';

const DEFAULT_PREFS: JarvisPreferences = {
  voice_enabled: false,
  tts_enabled: false,
  clap_wake_enabled: false,
  wake_word_enabled: false,
  wake_word: 'hey jarvis',
  sensitivity: 0.65,
  min_clap_interval_ms: 150,
  max_clap_interval_ms: 700,
  cooldown_ms: 2000,
  quiet_mode: false,
  speaking_rate: 1.05,
  verbosity: 'BALANCED',
  language: 'en-IN',
  realtime_voice_provider: 'browser',
  consent_mic_background: false,
  preferred_date_range: 'this_month',
  preferred_report_format: 'pdf',
};

function inferPageKey(pathname: string): string {
  for (const [key, path] of Object.entries(ROUTE_PATHS)) {
    if (pathname === path) return key;
  }
  if (pathname.startsWith('/business/')) return 'business_dashboard';
  if (pathname.startsWith('/individual/')) return 'individual_dashboard';
  return 'unknown';
}

interface JarvisContextValue {
  open: boolean;
  setOpen: (v: boolean) => void;
  runtimeState: JarvisRuntimeState;
  micPermission: 'unknown' | 'granted' | 'denied' | 'unsupported';
  micLevel: number;
  noiseFloor: number;
  lastTransients: TransientEvent[];
  lastPairGapMs: number | null;
  calibrationTestOnly: boolean;
  setCalibrationTestOnly: (v: boolean) => void;
  interimTranscript: string;
  messages: JarvisMessage[];
  events: JarvisEventRecord[];
  activeRunId: string | null;
  approvals: ApprovalProposal[];
  proactiveAlerts: ProactiveAlert[];
  prefs: JarvisPreferences;
  capabilities: Record<string, unknown> | null;
  activeOrgId: string | null;
  setActiveOrgId: (id: string | null) => void;
  frontendFilters: Record<string, unknown>;
  setFrontendFilters: (f: Record<string, unknown>) => void;
  selectedRecord: { id: string; type: string; values?: Record<string, unknown> } | null;
  setSelectedRecord: (rec: { id: string; type: string; values?: Record<string, unknown> } | null) => void;
  registerPageAdapter: (adapter: PageAdapter) => () => void;
  submitCommand: (
    text: string,
    mode?: 'text' | 'voice' | 'clap_voice' | 'wake_word',
    voiceConf?: number,
  ) => Promise<void>;
  decideApproval: (
    approvalId: string,
    decision: 'APPROVE' | 'REJECT',
    editedArgs?: Record<string, unknown>,
  ) => Promise<void>;
  cancelActiveRun: () => Promise<void>;
  stopSpeechAndMic: () => void;
  startPushToTalk: () => void;
  armAudioStandby: (withConsent?: boolean) => Promise<boolean>;
  disarmAudioStandby: () => void;
  updatePrefs: (partial: Partial<JarvisPreferences>) => Promise<void>;
  refreshProactive: () => Promise<void>;
  clearConversation: () => Promise<void>;
}

const JarvisContext = createContext<JarvisContextValue | null>(null);

export function JarvisProvider({ children }: { children: React.ReactNode }) {
  const { user, loading: authLoading } = useAuth();
  const pathname = usePathname() || '/individual/dashboard';
  const router = useRouter();
  const {
    privacyMode,
    setColorMode,
    setAccent,
    togglePrivacyMode,
  } = useTheme();

  const [open, setOpen] = useState(false);
  const [runtimeState, setRuntimeState] = useState<JarvisRuntimeState>('DISABLED');
  const [micPermission, setMicPermission] = useState<'unknown' | 'granted' | 'denied' | 'unsupported'>('unknown');
  const [micLevel, setMicLevel] = useState(0);
  const [noiseFloor, setNoiseFloor] = useState(0.004);
  const [lastTransients, setLastTransients] = useState<TransientEvent[]>([]);
  const [lastPairGapMs, setLastPairGapMs] = useState<number | null>(null);
  const [calibrationTestOnly, setCalibrationTestOnly] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState('');

  const [threadId, setThreadId] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [messages, setMessages] = useState<JarvisMessage[]>([]);
  const [events, setEvents] = useState<JarvisEventRecord[]>([]);
  const [approvals, setApprovals] = useState<ApprovalProposal[]>([]);
  const [proactiveAlerts, setProactiveAlerts] = useState<ProactiveAlert[]>([]);
  const [prefs, setPrefs] = useState<JarvisPreferences>(DEFAULT_PREFS);
  const [capabilities, setCapabilities] = useState<Record<string, unknown> | null>(null);

  const [activeOrgId, setActiveOrgId] = useState<string | null>(null);
  const [frontendFilters, setFrontendFilters] = useState<Record<string, unknown>>({});
  const [selectedRecord, setSelectedRecord] = useState<{ id: string; type: string; values?: Record<string, unknown> } | null>(null);

  const adaptersRef = useRef<Map<string, PageAdapter>>(new Map());
  const adapterWaitersRef = useRef<Map<string, Set<() => void>>>(new Map());
  const sttRef = useRef<WebSpeechSTTProvider | null>(null);
  const ttsRef = useRef<BrowserTTSProvider | null>(null);
  const clapDetectorRef = useRef<DoubleClapDetector>(new DoubleClapDetector(DEFAULT_PREFS));
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const activeOrgRef = useRef<string | null>(null);
  const sseAbortRef = useRef<AbortController | null>(null);
  const lastCommandRef = useRef<{ text: string; key: string; ts: number } | null>(null);
  const testOnlyRef = useRef(false);

  useEffect(() => {
    activeOrgRef.current = activeOrgId;
  }, [activeOrgId]);

  useEffect(() => {
    testOnlyRef.current = calibrationTestOnly;
  }, [calibrationTestOnly]);

  useEffect(() => {
    if (!sttRef.current) sttRef.current = new WebSpeechSTTProvider();
    if (!ttsRef.current) ttsRef.current = new BrowserTTSProvider();
  }, []);

  const stopAudioTracks = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    sttRef.current?.stopListening();
    clapDetectorRef.current.reset();
  }, []);

  const disarmAudioStandby = useCallback(() => {
    stopAudioTracks();
    setMicLevel(0);
    setRuntimeState((prev) => (prev === 'DISABLED' ? 'DISABLED' : 'STANDBY'));
  }, [stopAudioTracks]);

  const refreshProactive = useCallback(async () => {
    if (!user) return;
    try {
      const res = await jarvisApi.getProactive(activeOrgRef.current);
      setProactiveAlerts(res.alerts || []);
    } catch {}
  }, [user]);

  // Initial authenticated hydration (microphone ALWAYS defaults off unless consented)
  useEffect(() => {
    if (authLoading || !user) {
      stopAudioTracks();
      Promise.resolve().then(() => {
        setMicLevel(0);
        setRuntimeState('DISABLED');
      });
      return;
    }
    let cancelled = false;
    Promise.all([
      jarvisApi.getPreferences().catch(() => DEFAULT_PREFS),
      jarvisApi.getCapabilities().catch(() => null),
      jarvisApi.getApprovals().catch(() => []),
      orgApi.listOrganizations().catch(() => []),
    ]).then(([p, caps, apps, orgs]) => {
      if (cancelled) return;
      setRuntimeState('STANDBY');
      setPrefs(p);
      setCapabilities(caps);
      setApprovals(apps);
      clapDetectorRef.current.updateConfig({
        sensitivity: p.sensitivity,
        minClapIntervalMs: p.min_clap_interval_ms,
        maxClapIntervalMs: p.max_clap_interval_ms,
        cooldownMs: p.cooldown_ms,
      });
      const list = orgs as Array<{ id?: string; _id?: string }>;
      if (Array.isArray(list) && list.length > 0 && !activeOrgRef.current) {
        const oid = list[0].id || list[0]._id || null;
        setActiveOrgId(oid);
      }
      refreshProactive();
    });
    return () => { cancelled = true; };
  }, [authLoading, user, stopAudioTracks, refreshProactive]);

  // Cleanly release mic on logout / unmount
  useEffect(() => () => stopAudioTracks(), [stopAudioTracks]);

  const registerPageAdapter = useCallback((adapter: PageAdapter) => {
    adaptersRef.current.set(adapter.pageKey, adapter);
    const waiters = adapterWaitersRef.current.get(adapter.pageKey);
    if (waiters) {
      waiters.forEach((resolve) => resolve());
      adapterWaitersRef.current.delete(adapter.pageKey);
    }
    return () => {
      adaptersRef.current.delete(adapter.pageKey);
    };
  }, []);

  const waitForAdapter = useCallback((pageKey: string, timeoutMs = 4500): Promise<PageAdapter | undefined> => {
    const existing = adaptersRef.current.get(pageKey);
    if (existing) return Promise.resolve(existing);
    if (!pageKey) return Promise.resolve(undefined);
    return new Promise((resolve) => {
      let settled = false;
      const onReady = () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        setTimeout(() => resolve(adaptersRef.current.get(pageKey)), 30);
      };
      const timer = setTimeout(() => {
        if (settled) return;
        settled = true;
        adapterWaitersRef.current.get(pageKey)?.delete(onReady);
        resolve(adaptersRef.current.get(pageKey));
      }, timeoutMs);
      const set = adapterWaitersRef.current.get(pageKey) || new Set();
      set.add(onReady);
      adapterWaitersRef.current.set(pageKey, set);
    });
  }, []);

  const speakIfEnabled = useCallback((summary: string) => {
    if (!prefs.tts_enabled || prefs.quiet_mode || privacyMode || !summary.trim()) return;
    clapDetectorRef.current.setGated(true);
    ttsRef.current?.speak(summary, {
      rate: prefs.speaking_rate,
      onStart: () => setRuntimeState('SPEAKING'),
      onEnd: () => {
        setTimeout(() => {
          clapDetectorRef.current.setGated(false);
          setRuntimeState(streamRef.current ? 'ARMED_IN_BROWSER' : 'STANDBY');
        }, 250);
      },
    });
  }, [prefs.tts_enabled, prefs.quiet_mode, prefs.speaking_rate, privacyMode]);

  const buildContextEnvelope = useCallback((): FrontendContextEnvelope => ({
    version: 1,
    page_key: inferPageKey(pathname),
    current_path: pathname,
    active_org_id: activeOrgId,
    selected_record_id: selectedRecord?.id || null,
    selected_record_type: selectedRecord?.type || null,
    filters: frontendFilters,
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Kolkata',
    selected_values: selectedRecord?.values || {},
  }), [pathname, activeOrgId, selectedRecord, frontendFilters]);

  const executeUIActions = useCallback(async (runId: string, actions: UIActionDirective[]) => {
    let activeKey = inferPageKey(pathname);
    for (const act of actions) {
      const explicitKey = typeof act.params?.page_key === 'string' && act.params.page_key ? act.params.page_key : '';
      const targetKey = explicitKey || activeKey;
      const needsAdapter = ['ui.set_filter', 'ui.set_date_range', 'ui.open_modal', 'ui.refresh'].includes(act.tool);
      if (needsAdapter && targetKey && !adaptersRef.current.get(targetKey)) {
        await waitForAdapter(targetKey);
      }
      const res = await dispatchUIAction(act, {
        navigate: (url) => router.push(url),
        setTheme: (mode, accent) => {
          if (mode) setColorMode(mode);
          if (accent) setAccent(accent as AccentTheme);
        },
        setPrivacy: (enabled) => {
          if (enabled !== privacyMode) togglePrivacyMode();
        },
        downloadReport: (url, fname) => jarvisApi.downloadReportWithAuth(url, fname),
        closeOverlay: () => setOpen(false),
        getAdapter: (k) => adaptersRef.current.get(k || targetKey),
        activePageKey: targetKey,
      });
      if (act.tool === 'ui.navigate' && res.status === 'SUCCEEDED' && explicitKey) {
        activeKey = explicitKey;
      }
      if (act.requires_ack) {
        jarvisApi.sendUIReceipt(runId, {
          action_id: act.action_id,
          tool: act.tool,
          status: res.status,
          detail: res.detail,
        }).catch(() => {});
      }
    }
  }, [pathname, privacyMode, router, setAccent, setColorMode, togglePrivacyMode, waitForAdapter]);

  const submitCommand = useCallback(async (
    text: string,
    mode: 'text' | 'voice' | 'clap_voice' | 'wake_word' = 'text',
    voiceConf?: number,
  ) => {
    const cleaned = text.trim();
    if (!cleaned || !user) return;

    setOpen(true);
    setInterimTranscript('');
    setRuntimeState('THINKING');

    // Reuse idempotency key for identical rapid duplicate speech/click within 10s
    const nowTs = Date.now();
    let idemKey: string;
    if (
      lastCommandRef.current &&
      lastCommandRef.current.text.toLowerCase() === cleaned.toLowerCase() &&
      nowTs - lastCommandRef.current.ts < 10_000
    ) {
      idemKey = lastCommandRef.current.key;
    } else {
      idemKey = `cmd_${nowTs}_${Math.random().toString(36).slice(2, 8)}`;
      lastCommandRef.current = { text: cleaned, key: idemKey, ts: nowTs };
    }

    const userMsg: JarvisMessage = {
      id: `m_${nowTs}_u`,
      role: 'user',
      content: cleaned,
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);

    try {
      const run = await jarvisApi.sendCommand({
        text: cleaned,
        thread_id: threadId,
        idempotency_key: idemKey,
        input_mode: mode,
        frontend_context: buildContextEnvelope(),
        voice_confidence: voiceConf,
      });

      setThreadId(run.thread_id);
      setActiveRunId(run.run_id);

      // Stream SSE timeline events with sequence cursor replay
      sseAbortRef.current?.abort();
      const ac = new AbortController();
      sseAbortRef.current = ac;
      jarvisApi.streamRunEvents(
        run.run_id,
        0,
        (evt) => {
          setEvents((prev) => {
            if (prev.some((e) => e.run_id === evt.run_id && e.seq === evt.seq)) return prev;
            return [...prev.slice(-80), evt];
          });
        },
        ac.signal,
      );

      if (run.ui_actions?.length) {
        setRuntimeState('EXECUTING');
        await executeUIActions(run.run_id, run.ui_actions);
      }

      if (run.pending_approvals?.length) {
        const latestApps = await jarvisApi.getApprovals().catch(() => run.pending_approvals);
        setApprovals(latestApps);
        setRuntimeState('AWAITING_APPROVAL');
      } else {
        setRuntimeState(streamRef.current ? 'ARMED_IN_BROWSER' : 'STANDBY');
      }

      const displayText = privacyMode && run.spoken_summary
        ? `${run.final_response} (Privacy masking active for voice output)`
        : run.final_response;

      const assistantMsg: JarvisMessage = {
        id: `m_${Date.now()}_a`,
        role: 'assistant',
        content: displayText,
        run_id: run.run_id,
        timestamp: new Date().toISOString(),
        charts: run.charts as JarvisChartSpec[],
        step_results: run.step_results as JarvisStepResult[],
        status: run.status,
      };
      setMessages((prev) => [...prev, assistantMsg]);
      speakIfEnabled(run.spoken_summary);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Command execution failed';
      setRuntimeState('ERROR');
      setMessages((prev) => [
        ...prev,
        {
          id: `m_${Date.now()}_err`,
          role: 'assistant',
          content: `Execution error: ${msg}`,
          timestamp: new Date().toISOString(),
          status: 'FAILED',
        },
      ]);
    }
  }, [user, threadId, buildContextEnvelope, executeUIActions, privacyMode, speakIfEnabled]);

  const stopSpeechAndMic = useCallback(() => {
    ttsRef.current?.stop();
    sttRef.current?.stopListening();
    clapDetectorRef.current.setGated(false);
    setInterimTranscript('');
    setRuntimeState(streamRef.current ? 'ARMED_IN_BROWSER' : 'STANDBY');
  }, []);

  const startPushToTalk = useCallback(() => {
    if (!user) return;
    // Barge-in: immediately interrupt active TTS
    ttsRef.current?.stop();
    clapDetectorRef.current.setGated(true);
    setOpen(true);

    if (!sttRef.current?.isSupported()) {
      setRuntimeState('STANDBY');
      setMessages((prev) => [
        ...prev,
        {
          id: `m_${Date.now()}_stt`,
          role: 'system',
          content: 'Browser SpeechRecognition is not available in this environment. Continue with text commands below.',
          timestamp: new Date().toISOString(),
        },
      ]);
      return;
    }

    setRuntimeState('LISTENING');
    sttRef.current.startListening({
      language: prefs.language || 'en-IN',
      onInterim: (t) => setInterimTranscript(t),
      onFinal: (finalText, conf) => {
        setInterimTranscript('');
        clapDetectorRef.current.setGated(false);
        submitCommand(finalText, 'voice', conf);
      },
      onError: (code, message) => {
        if (code === 'MIC_PERMISSION_DENIED') setMicPermission('denied');
        clapDetectorRef.current.setGated(false);
        setRuntimeState('ERROR');
        setMessages((prev) => [
          ...prev,
          { id: `m_${Date.now()}_merr`, role: 'system', content: message, timestamp: new Date().toISOString() },
        ]);
      },
      onEnd: () => {
        clapDetectorRef.current.setGated(false);
        setRuntimeState((prev) => (prev === 'LISTENING' ? (streamRef.current ? 'ARMED_IN_BROWSER' : 'STANDBY') : prev));
      },
    });
  }, [user, prefs.language, submitCommand]);

  const armAudioStandby = useCallback(async (withConsent = false): Promise<boolean> => {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      setMicPermission('unsupported');
      return false;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: false, // keep transients intact for clap detection
          autoGainControl: true,
        },
      });
      setMicPermission('granted');
      streamRef.current = stream;

      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AC();
      audioCtxRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);

      const handlePcmFrame = (samples: Float32Array) => {
        const res = clapDetectorRef.current.processFrame(samples, performance.now());
        setMicLevel(Math.min(1, res.rms * 6));
        setNoiseFloor(res.noiseFloor);
        if (res.transient) {
          setLastTransients((prev) => [res.transient!, ...prev].slice(0, 6));
        }
        if (res.state === 'FIRST_CLAP') {
          setRuntimeState('FIRST_CLAP');
        }
        if (res.wakeTriggered) {
          setLastPairGapMs(res.elapsedPairMs);
          playAckChime(prefs.quiet_mode);
          if (!testOnlyRef.current) {
            setTimeout(() => startPushToTalk(), 160);
          }
        }
      };

      // Prefer off-UI-thread AudioWorklet when supported; fall back to AnalyserNode
      let workletLoaded = false;
      if (ctx.audioWorklet) {
        try {
          await ctx.audioWorklet.addModule('/worklets/clap-processor.js');
          const node = new AudioWorkletNode(ctx, 'clap-processor');
          node.port.onmessage = (ev) => {
            if (ev.data?.samples) handlePcmFrame(ev.data.samples as Float32Array);
          };
          source.connect(node);
          workletLoaded = true;
        } catch {}
      }

      if (!workletLoaded) {
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        source.connect(analyser);
        const buf = new Float32Array(analyser.fftSize);
        const tick = () => {
          if (!streamRef.current) return;
          analyser.getFloatTimeDomainData(buf);
          handlePcmFrame(buf);
          rafRef.current = requestAnimationFrame(tick);
        };
        rafRef.current = requestAnimationFrame(tick);
      }

      setRuntimeState('ARMED_IN_BROWSER');
      if (withConsent && !prefs.consent_mic_background) {
        const updated = await jarvisApi.updatePreferences({
          clap_wake_enabled: true,
          consent_mic_background: true,
        }).catch(() => null);
        if (updated) setPrefs(updated);
      }
      return true;
    } catch {
      setMicPermission('denied');
      setRuntimeState('STANDBY');
      return false;
    }
  }, [prefs.consent_mic_background, prefs.quiet_mode, startPushToTalk]);

  // Handle browser tab backgrounding / visibility changes honestly
  useEffect(() => {
    const onVis = () => {
      if (!streamRef.current) return;
      if (document.hidden) {
        clapDetectorRef.current.setGated(true);
        setRuntimeState('PAUSED_BY_BROWSER');
      } else {
        clapDetectorRef.current.setGated(false);
        audioCtxRef.current?.resume().catch(() => {});
        setRuntimeState('ARMED_IN_BROWSER');
      }
    };
    document.addEventListener('visibilitychange', onVis);
    return () => document.removeEventListener('visibilitychange', onVis);
  }, []);

  // Keyboard shortcuts: Ctrl+J toggle console, Ctrl+Shift+Space push-to-talk
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!user) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'j') {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.ctrlKey && e.shiftKey && e.code === 'Space') {
        e.preventDefault();
        startPushToTalk();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [user, startPushToTalk]);

  const decideApproval = useCallback(async (
    approvalId: string,
    decision: 'APPROVE' | 'REJECT',
    editedArgs?: Record<string, unknown>,
  ) => {
    const res = await jarvisApi.decideApproval(approvalId, decision, undefined, editedArgs);
    setApprovals((prev) => prev.filter((a) => a.id !== approvalId));
    if (decision === 'REJECT') {
      setMessages((prev) => [
        ...prev,
        { id: `m_${Date.now()}_rej`, role: 'assistant', content: 'Proposal rejected. No financial records were changed.', timestamp: new Date().toISOString() },
      ]);
      setRuntimeState(streamRef.current ? 'ARMED_IN_BROWSER' : 'STANDBY');
      return;
    }
    const summary = String((res.result || {}).summary || 'Approved action committed successfully.');
    const actions = ((res.result || {}).ui_actions || []) as UIActionDirective[];
    if (actions.length && res.approval?.run_id) {
      await executeUIActions(res.approval.run_id, actions);
    }
    setMessages((prev) => [
      ...prev,
      { id: `m_${Date.now()}_ok`, role: 'assistant', content: summary, run_id: res.approval?.run_id, timestamp: new Date().toISOString(), status: 'COMPLETED' },
    ]);
    setRuntimeState(streamRef.current ? 'ARMED_IN_BROWSER' : 'STANDBY');
    speakIfEnabled(summary);
  }, [executeUIActions, speakIfEnabled]);

  const cancelActiveRun = useCallback(async () => {
    stopSpeechAndMic();
    if (!activeRunId) return;
    try {
      const res = await jarvisApi.cancelRun(activeRunId);
      setApprovals((prev) => prev.filter((a) => a.run_id !== activeRunId));
      setMessages((prev) => [
        ...prev,
        { id: `m_${Date.now()}_can`, role: 'assistant', content: res.message, run_id: activeRunId, timestamp: new Date().toISOString(), status: 'CANCELLED' },
      ]);
    } catch {}
  }, [activeRunId, stopSpeechAndMic]);

  const updatePrefs = useCallback(async (partial: Partial<JarvisPreferences>) => {
    const updated = await jarvisApi.updatePreferences(partial);
    setPrefs(updated);
    clapDetectorRef.current.updateConfig({
      sensitivity: updated.sensitivity,
      minClapIntervalMs: updated.min_clap_interval_ms,
      maxClapIntervalMs: updated.max_clap_interval_ms,
      cooldownMs: updated.cooldown_ms,
    });
  }, []);

  const clearConversation = useCallback(async () => {
    if (threadId) {
      await jarvisApi.deleteThread(threadId).catch(() => {});
    }
    setThreadId(null);
    setActiveRunId(null);
    setMessages([]);
    setEvents([]);
  }, [threadId]);

  const value = useMemo<JarvisContextValue>(() => ({
    open,
    setOpen,
    runtimeState,
    micPermission,
    micLevel,
    noiseFloor,
    lastTransients,
    lastPairGapMs,
    calibrationTestOnly,
    setCalibrationTestOnly,
    interimTranscript,
    messages,
    events,
    activeRunId,
    approvals,
    proactiveAlerts,
    prefs,
    capabilities,
    activeOrgId,
    setActiveOrgId,
    frontendFilters,
    setFrontendFilters,
    selectedRecord,
    setSelectedRecord,
    registerPageAdapter,
    submitCommand,
    decideApproval,
    cancelActiveRun,
    stopSpeechAndMic,
    startPushToTalk,
    armAudioStandby,
    disarmAudioStandby,
    updatePrefs,
    refreshProactive,
    clearConversation,
  }), [
    open, runtimeState, micPermission, micLevel, noiseFloor, lastTransients,
    lastPairGapMs, calibrationTestOnly, interimTranscript, messages, events,
    activeRunId, approvals, proactiveAlerts, prefs, capabilities, activeOrgId,
    frontendFilters, selectedRecord, registerPageAdapter, submitCommand,
    decideApproval, cancelActiveRun, stopSpeechAndMic, startPushToTalk,
    armAudioStandby, disarmAudioStandby, updatePrefs, refreshProactive, clearConversation,
  ]);

  return (
    <JarvisContext.Provider value={value}>
      {children}
    </JarvisContext.Provider>
  );
}

export function useJarvis() {
  const ctx = useContext(JarvisContext);
  if (!ctx) throw new Error('useJarvis must be used inside JarvisProvider');
  return ctx;
}
