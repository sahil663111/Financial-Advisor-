'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useReducer,
  useState,
} from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import { AccentTheme, useTheme } from '@/contexts/ThemeContext';
import { businessOrg as orgApi } from '@/lib/api';
import { dispatchUIAction, PageAdapter } from '@/lib/jarvis/actions';
import { jarvisApi } from '@/lib/jarvis/api';
import {
  CalibrationPairSample,
  CalibrationRecommendation,
  computeCalibrationRecommendation,
  DoubleClapDetector,
  TransientEvent,
} from '@/lib/jarvis/audio/clapDetector';
import {
  BrowserTTSProvider,
  playAckChime,
  WebSpeechSTTProvider,
  WebSpeechWakeWordProvider,
} from '@/lib/jarvis/audio/providers';
import { ROUTE_PATHS } from '@/lib/jarvis/routes';
import { avatarReducer, initialAvatarState, type AvatarState } from '@/lib/jarvis/avatar/state';
import type {
  ApprovalProposal,
  AudioDiagnosticsSnapshot,
  AudioInputDeviceInfo,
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
  min_clap_interval_ms: 140,
  max_clap_interval_ms: 750,
  cooldown_ms: 2000,
  quiet_mode: false,
  speaking_rate: 1.05,
  verbosity: 'BALANCED',
  language: 'en-IN',
  realtime_voice_provider: 'browser',
  consent_mic_background: false,
  preferred_date_range: 'this_month',
  preferred_report_format: 'pdf',
  preferred_name: null,
  tone_style: 'WARM',
  inactivity_timeout_sec: 45,
  clap_echo_cancellation: false,
  clap_auto_gain: false,
  clap_noise_suppression: false,
  preferred_mic_device_id: null,
};

const INITIAL_DIAGNOSTICS: AudioDiagnosticsSnapshot = {
  deviceId: null,
  deviceLabel: 'None',
  trackState: 'none',
  trackMuted: false,
  sampleRate: 48000,
  contextState: 'none',
  captureMode: 'none',
  appliedConstraints: {},
  frameCount: 0,
  framesPerSec: 0,
  msSinceLastFrame: null,
  rms: 0,
  peak: 0,
  noiseFloor: 0.004,
  snrDb: 0,
  crestFactor: 1,
  gated: false,
  inCooldown: false,
  lastRejectionReason: null,
  lastWakeTimestamp: null,
  lastWakeSource: null,
  sttSupported: false,
  wakeWordStatus: 'disabled',
  permission: 'unknown',
  lastError: null,
};

export interface CalibrationWizardState {
  phase: 'IDLE' | 'AMBIENT' | 'CLAP_PAIRS' | 'DONE' | 'FAILED';
  ambientSecondsLeft: number;
  pairsCollected: number;
  targetPairs: number;
  recommendation: CalibrationRecommendation | null;
}

const INITIAL_CALIBRATION_WIZARD: CalibrationWizardState = {
  phase: 'IDLE',
  ambientSecondsLeft: 0,
  pairsCollected: 0,
  targetPairs: 5,
  recommendation: null,
};

function inferPageKey(pathname: string): string {
  for (const [key, path] of Object.entries(ROUTE_PATHS)) {
    if (pathname === path) return key;
  }
  if (pathname.startsWith('/business/')) return 'business_dashboard';
  if (pathname.startsWith('/individual/')) return 'individual_dashboard';
  return 'unknown';
}

function buildGreetingText(fullName?: string | null, preferredName?: string | null, toneStyle?: string): string {
  const hour = new Date().getHours();
  const period = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const rawName = (preferredName || fullName || '').trim();
  const displayName = rawName ? rawName.split(/\s+/)[0] : '';
  const namePart = displayName ? `, ${displayName}` : '';
  if (toneStyle === 'FORMAL') {
    return `${period}${namePart}. Financial OS is ready. How may I assist you?`;
  }
  if (toneStyle === 'DIRECT') {
    return `${period}${namePart}. I'm ready — what would you like to check or do?`;
  }
  return `${period}${namePart}. I'm here. What can I help you with?`;
}

interface JarvisContextValue {
  avatar: AvatarState;
  open: boolean;
  setOpen: (v: boolean) => void;
  runtimeState: JarvisRuntimeState;
  micPermission: 'unknown' | 'granted' | 'denied' | 'unsupported';
  micLevel: number;
  noiseFloor: number;
  lastTransients: TransientEvent[];
  lastPairGapMs: number | null;
  testWakeCount: number;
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
  audioDiagnostics: AudioDiagnosticsSnapshot;
  audioInputDevices: AudioInputDeviceInfo[];
  calibrationWizard: CalibrationWizardState;
  registerPageAdapter: (adapter: PageAdapter) => () => void;
  submitCommand: (
    text: string,
    mode?: 'text' | 'voice' | 'clap_voice' | 'wake_word',
    voiceConf?: number,
  ) => Promise<void>;
  activateAssistant: (source: 'double_clap' | 'wake_word' | 'manual', trailingCommand?: string) => void;
  decideApproval: (
    approvalId: string,
    decision: 'APPROVE' | 'REJECT',
    editedArgs?: Record<string, unknown>,
  ) => Promise<void>;
  cancelActiveRun: () => Promise<void>;
  stopSpeechAndMic: () => void;
  startPushToTalk: () => void;
  armAudioStandby: (withConsent?: boolean, deviceIdOverride?: string | null) => Promise<boolean>;
  reconnectMicrophone: () => Promise<boolean>;
  refreshAudioDevices: () => Promise<AudioInputDeviceInfo[]>;
  disarmAudioStandby: () => void;
  startCalibrationWizard: () => Promise<void>;
  cancelCalibrationWizard: () => void;
  applyCalibrationRecommendation: () => Promise<void>;
  exportAudioDiagnosticsJson: () => string;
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
  const [testWakeCount, setTestWakeCount] = useState(0);
  const [calibrationTestOnly, setCalibrationTestOnly] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState('');

  const [threadId, setThreadId] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [messages, setMessages] = useState<JarvisMessage[]>([]);
  const [events, setEvents] = useState<JarvisEventRecord[]>([]);
  const [avatar, present] = useReducer(avatarReducer, initialAvatarState);
  const speechGeneration = useRef(0);
  const commandGeneration = useRef(0);
  const sessionGeneration = useRef(0);
  const feedReady = useRef<Promise<void>>(Promise.resolve());
  const invalidatePresentation = useCallback(() => { speechGeneration.current++; sessionGeneration.current++; }, []);
  const acceptEvent = useCallback((event: JarvisEventRecord) => {
    present({ type: 'event', event });
    if (event.type === 'run.started') setActiveRunId(event.run_id);
    setEvents(prev => prev.some(e => e.run_id === event.run_id && e.seq === event.seq) ? prev : [...prev.slice(-80), event]);
  }, []);

  useEffect(() => {
    const generation = ++sessionGeneration.current;
    const controller = new AbortController();
    present({ type: 'reset', disabled: !user });
    if (!user) return;
    let ready: () => void = () => {};
    feedReady.current = new Promise<void>(resolve => { ready = resolve; });
    const reconnect = async () => {
      while (!controller.signal.aborted) {
        try {
          await jarvisApi.observeEvents(event => {
            if (generation === sessionGeneration.current) acceptEvent(event);
          }, controller.signal, ready);
        } catch { /* Existing command response/replay remains available offline. */ }
        if (!controller.signal.aborted) await new Promise<void>(resolve => {
          const finish = () => { clearTimeout(timer); controller.signal.removeEventListener('abort', finish); resolve(); };
          const timer = setTimeout(finish, 1500);
          controller.signal.addEventListener('abort', finish, { once: true });
        });
      }
    };
    void reconnect();
    return () => { controller.abort(); invalidatePresentation(); };
  }, [user, acceptEvent, invalidatePresentation]);
  const [approvals, setApprovals] = useState<ApprovalProposal[]>([]);
  const [proactiveAlerts, setProactiveAlerts] = useState<ProactiveAlert[]>([]);
  const [prefs, setPrefs] = useState<JarvisPreferences>(DEFAULT_PREFS);
  const [capabilities, setCapabilities] = useState<Record<string, unknown> | null>(null);

  const [activeOrgId, setActiveOrgId] = useState<string | null>(null);
  const [frontendFilters, setFrontendFilters] = useState<Record<string, unknown>>({});
  const [selectedRecord, setSelectedRecord] = useState<{ id: string; type: string; values?: Record<string, unknown> } | null>(null);
  const [audioDiagnostics, setAudioDiagnostics] = useState<AudioDiagnosticsSnapshot>(INITIAL_DIAGNOSTICS);
  const [audioInputDevices, setAudioInputDevices] = useState<AudioInputDeviceInfo[]>([]);
  const [calibrationWizard, setCalibrationWizard] = useState<CalibrationWizardState>(INITIAL_CALIBRATION_WIZARD);

  const adaptersRef = useRef<Map<string, PageAdapter>>(new Map());
  const adapterWaitersRef = useRef<Map<string, Set<() => void>>>(new Map());
  const sttRef = useRef<WebSpeechSTTProvider | null>(null);
  const ttsRef = useRef<BrowserTTSProvider | null>(null);
  const wakeWordRef = useRef<WebSpeechWakeWordProvider | null>(null);
  const clapDetectorRef = useRef<DoubleClapDetector>(new DoubleClapDetector(DEFAULT_PREFS));

  // Explicit retained audio graph & lifecycle refs (never leaked across re-arms)
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const sourceNodeRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const workletNodeRef = useRef<AudioWorkletNode | null>(null);
  const gainSinkRef = useRef<GainNode | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const rafRef = useRef<number | null>(null);
  const watchdogTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activationTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inactivityTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const armGenerationRef = useRef(0);

  // Refs avoiding stale closures in high-frequency audio callbacks & STT handlers
  const userRef = useRef(user);
  const prefsRef = useRef(prefs);
  const privacyRef = useRef(privacyMode);
  const pathnameRef = useRef(pathname);
  const activeOrgRef = useRef<string | null>(null);
  const testOnlyRef = useRef(false);
  const activeConversationRef = useRef(false);
  const sseAbortRef = useRef<AbortController | null>(null);
  const lastCommandRef = useRef<{ text: string; key: string; ts: number } | null>(null);
  const diagMutableRef = useRef<AudioDiagnosticsSnapshot>(INITIAL_DIAGNOSTICS);
  const lastUiEmitMsRef = useRef(0);
  const fpsWindowStartRef = useRef(0);
  const fpsWindowFramesRef = useRef(0);
  const lastFramePerfRef = useRef<number | null>(null);
  const lastAnalyserTsRef = useRef(0);
  const calPhaseRef = useRef<'IDLE' | 'AMBIENT' | 'CLAP_PAIRS' | 'DONE' | 'FAILED'>('IDLE');
  const calAmbientRmsRef = useRef<number[]>([]);
  const calAmbientPeaksRef = useRef<number[]>([]);
  const calPairsRef = useRef<CalibrationPairSample[]>([]);
  const calTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const activateAssistantRef = useRef<(source: 'double_clap' | 'wake_word' | 'manual', trailingCommand?: string) => void>(() => {});
  const startPushToTalkRef = useRef<(fromConversationLoop?: boolean) => void>(() => {});

  useEffect(() => { userRef.current = user; }, [user]);
  useEffect(() => { prefsRef.current = prefs; }, [prefs]);
  useEffect(() => { privacyRef.current = privacyMode; }, [privacyMode]);
  useEffect(() => { pathnameRef.current = pathname; }, [pathname]);
  useEffect(() => { activeOrgRef.current = activeOrgId; }, [activeOrgId]);
  useEffect(() => { testOnlyRef.current = calibrationTestOnly; }, [calibrationTestOnly]);

  useEffect(() => {
    if (!sttRef.current) sttRef.current = new WebSpeechSTTProvider();
    if (!ttsRef.current) ttsRef.current = new BrowserTTSProvider();
    if (!wakeWordRef.current) wakeWordRef.current = new WebSpeechWakeWordProvider();
    diagMutableRef.current.sttSupported = sttRef.current.isSupported();
    setAudioDiagnostics((prev) => ({ ...prev, sttSupported: Boolean(sttRef.current?.isSupported()) }));
  }, []);

  const clearInactivityTimer = useCallback(() => {
    if (inactivityTimerRef.current !== null) {
      clearTimeout(inactivityTimerRef.current);
      inactivityTimerRef.current = null;
    }
  }, []);

  const refreshAudioDevices = useCallback(async (): Promise<AudioInputDeviceInfo[]> => {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.enumerateDevices) return [];
    try {
      const list = await navigator.mediaDevices.enumerateDevices();
      const inputs = list
        .filter((d) => d.kind === 'audioinput')
        .map((d, idx) => ({
          deviceId: d.deviceId,
          label: d.label || `Microphone ${idx + 1}`,
        }));
      setAudioInputDevices(inputs);
      return inputs;
    } catch {
      return [];
    }
  }, []);

  const syncWakeWordStandby = useCallback((shouldArm: boolean) => {
    const ww = wakeWordRef.current;
    if (!ww) return;
    if (!shouldArm || !prefsRef.current.wake_word_enabled || !prefsRef.current.consent_mic_background) {
      ww.stopMonitoring();
      diagMutableRef.current.wakeWordStatus = prefsRef.current.wake_word_enabled ? 'disarmed' : 'disabled';
      return;
    }
    if (!ww.isSupported()) {
      diagMutableRef.current.wakeWordStatus = 'unsupported_in_browser';
      return;
    }
    ww.startMonitoring({
      wakePhrase: prefsRef.current.wake_word || 'hey jarvis',
      language: prefsRef.current.language || 'en-IN',
      onWake: (trailingCmd) => {
        if (!userRef.current) return;
        activateAssistantRef.current('wake_word', trailingCmd);
      },
      onStatusChange: (status, detail) => {
        diagMutableRef.current.wakeWordStatus = detail ? `${status}:${detail}` : status;
      },
    });
  }, []);

  const stopAudioTracks = useCallback(() => {
    armGenerationRef.current += 1;
    clearInactivityTimer();
    activeConversationRef.current = false;

    if (activationTimerRef.current !== null) {
      clearTimeout(activationTimerRef.current);
      activationTimerRef.current = null;
    }
    if (watchdogTimerRef.current !== null) {
      clearTimeout(watchdogTimerRef.current);
      watchdogTimerRef.current = null;
    }
    if (calTimerRef.current !== null) {
      clearInterval(calTimerRef.current);
      calTimerRef.current = null;
    }
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }

    wakeWordRef.current?.stopMonitoring();
    sttRef.current?.stopListening();
    ttsRef.current?.stop();
    speechGeneration.current++;
    present({ type: 'speech.stop' });

    try { sourceNodeRef.current?.disconnect(); } catch {}
    try { workletNodeRef.current?.disconnect(); } catch {}
    try {
      if (workletNodeRef.current) workletNodeRef.current.port.onmessage = null;
    } catch {}
    try { gainSinkRef.current?.disconnect(); } catch {}
    try { analyserRef.current?.disconnect(); } catch {}

    sourceNodeRef.current = null;
    workletNodeRef.current = null;
    gainSinkRef.current = null;
    analyserRef.current = null;

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => {
        t.onended = null;
        t.onmute = null;
        t.onunmute = null;
        t.stop();
      });
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.onstatechange = null;
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    clapDetectorRef.current.reset(true);
    diagMutableRef.current = {
      ...INITIAL_DIAGNOSTICS,
      permission: diagMutableRef.current.permission,
      sttSupported: Boolean(sttRef.current?.isSupported()),
    };
    setAudioDiagnostics(diagMutableRef.current);
  }, [clearInactivityTimer]);

  const disarmAudioStandby = useCallback(() => {
    stopAudioTracks();
    setMicLevel(0);
    setInterimTranscript('');
    setCalibrationWizard(INITIAL_CALIBRATION_WIZARD);
    calPhaseRef.current = 'IDLE';
    setRuntimeState(userRef.current ? 'STANDBY' : 'DISABLED');
  }, [stopAudioTracks]);

  const refreshProactive = useCallback(async () => {
    if (!userRef.current) return;
    try {
      const res = await jarvisApi.getProactive(activeOrgRef.current);
      setProactiveAlerts(res.alerts || []);
    } catch {}
  }, []);

  // Initial authenticated hydration (microphone ALWAYS defaults off unless user arms it)
  useEffect(() => {
    if (authLoading || !user) {
      stopAudioTracks();
      ttsRef.current?.stop();
      sttRef.current?.stopListening();
      sseAbortRef.current?.abort();
      Promise.resolve().then(() => {
        setMessages([]);
        setEvents([]);
        setThreadId(null);
        setActiveRunId(null);
        setApprovals([]);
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
      const mergedPrefs = { ...DEFAULT_PREFS, ...p };
      setRuntimeState('STANDBY');
      setPrefs(mergedPrefs);
      setCapabilities(caps);
      setApprovals(apps);
      clapDetectorRef.current.updateConfig({
        sensitivity: mergedPrefs.sensitivity,
        minClapIntervalMs: mergedPrefs.min_clap_interval_ms,
        maxClapIntervalMs: mergedPrefs.max_clap_interval_ms,
        cooldownMs: mergedPrefs.cooldown_ms,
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
        setTimeout(() => resolve(adaptersRef.current.get(pageKey)), 35);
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

  const waitForRoute = useCallback(async (targetUrl: string, expectedPath: string): Promise<boolean> => {
    router.push(targetUrl);
    if (typeof window === 'undefined') return false;
    const deadline = Date.now() + 4500;
    while (Date.now() < deadline) {
      if (window.location.pathname === expectedPath) return true;
      await new Promise((r) => setTimeout(r, 40));
    }
    return window.location.pathname === expectedPath;
  }, [router]);

  const returnToStandbyState = useCallback(() => {
    clapDetectorRef.current.setGated(false);
    if (streamRef.current && audioCtxRef.current?.state === 'running') {
      setRuntimeState('ARMED');
      if (prefsRef.current.wake_word_enabled && prefsRef.current.consent_mic_background) {
        syncWakeWordStandby(true);
      }
    } else {
      setRuntimeState(userRef.current ? 'STANDBY' : 'DISABLED');
    }
  }, [syncWakeWordStandby]);

  const scheduleInactivityTimeout = useCallback(() => {
    clearInactivityTimer();
    const sec = Math.min(180, Math.max(15, Number(prefsRef.current.inactivity_timeout_sec || 45)));
    inactivityTimerRef.current = setTimeout(() => {
      activeConversationRef.current = false;
      sttRef.current?.stopListening();
      setInterimTranscript('');
      returnToStandbyState();
    }, sec * 1000);
  }, [clearInactivityTimer, returnToStandbyState]);

  const speakAndThen = useCallback((summary: string, onDone?: () => void) => {
    const generation = ++speechGeneration.current;
    const session = sessionGeneration.current;
    const id = `speech_${generation}`;
    present({ type: 'speech.stop' });
    const p = prefsRef.current;
    if (!p.tts_enabled || p.quiet_mode || privacyRef.current || !summary.trim()) {
      onDone?.();
      return;
    }
    clapDetectorRef.current.setGated(true);
    wakeWordRef.current?.stopMonitoring();
    setRuntimeState('SPEAKING');
    ttsRef.current?.speak(summary, {
      rate: p.speaking_rate,
      language: p.language || 'en-IN',
      onStart: () => {
        if (generation !== speechGeneration.current || session !== sessionGeneration.current) return;
        present({ type: 'speech.start', id });
        setRuntimeState('SPEAKING');
      },
      onEnd: () => {
        if (generation !== speechGeneration.current || session !== sessionGeneration.current) return;
        present({ type: 'speech.end', id });
        setTimeout(() => {
          if (generation !== speechGeneration.current || session !== sessionGeneration.current) return;
          clapDetectorRef.current.setGated(false);
          onDone?.();
        }, 220);
      },
    });
  }, []);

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
    const session = sessionGeneration.current;
    let activeKey = inferPageKey(pathnameRef.current);
    let verified = true;
    for (const act of actions) {
      if (session !== sessionGeneration.current) return false;
      const explicitKey = typeof act.params?.page_key === 'string' && act.params.page_key ? act.params.page_key : '';
      const targetKey = explicitKey || activeKey;
      const needsAdapter = ['ui.set_filter', 'ui.set_date_range', 'ui.open_modal', 'ui.fill_form', 'ui.refresh'].includes(act.tool);
      if (needsAdapter && targetKey && !adaptersRef.current.get(targetKey)) {
        await waitForAdapter(targetKey);
      }
      if (session !== sessionGeneration.current) return false;
      const res = await dispatchUIAction(act, {
        navigate: (url, expectedPath) => waitForRoute(url, expectedPath),
        showChart: async (params) => {
          if (params.chart_type !== 'bar' || typeof params.title !== 'string' || params.title.length > 200 || !Array.isArray(params.data) || params.data.length > 60 || !Array.isArray(params.series) || params.series.length > 6) return false;
          const chart = params as unknown as JarvisChartSpec;
          if (!chart.data.every(row => row && typeof row === 'object' && Object.values(row).every(v => typeof v === 'string' || (typeof v === 'number' && Number.isFinite(v))))) return false;
          const id = `chart_${act.action_id}`;
          setMessages(prev => prev.some(message => message.id === id) ? prev : [...prev, { id, role: 'assistant', content: '', charts: [chart], run_id: runId, timestamp: new Date().toISOString() }]);
          const deadline = performance.now() + 2500;
          while (performance.now() < deadline && session === sessionGeneration.current) {
            const chartElement = document.getElementById(id);
            if (chartElement?.querySelector('svg.recharts-surface')) return true;
            await new Promise(resolve => setTimeout(resolve, 40));
          }
          return false;
        },
        setTheme: (mode, accent) => {
          if (mode) setColorMode(mode);
          if (accent) setAccent(accent as AccentTheme);
          return Boolean(mode || accent);
        },
        setPrivacy: (enabled) => {
          if (enabled !== privacyRef.current) togglePrivacyMode();
          return true;
        },
        downloadReport: (url, fname) => jarvisApi.downloadReportWithAuth(url, fname),
        closeOverlay: () => {
          setOpen(false);
          activeConversationRef.current = false;
          return true;
        },
        disarmMic: () => {
          disarmAudioStandby();
          return true;
        },
        getAdapter: (k) => adaptersRef.current.get(k || targetKey),
        activePageKey: targetKey,
      });
      if (session !== sessionGeneration.current) return false;
      if (act.tool === 'ui.navigate' && res.status === 'SUCCEEDED' && explicitKey) {
        activeKey = explicitKey;
      }
      present({ type: 'receipt', runId, actionId: act.action_id, status: res.status });
      if (res.status !== 'SUCCEEDED') verified = false;
      if (act.requires_ack) {
        jarvisApi.sendUIReceipt(runId, {
          action_id: act.action_id,
          tool: act.tool,
          status: res.status,
          detail: res.detail,
          verified_state: res.verifiedState || {},
        }).catch(() => {});
      }
    }
    return verified;
  }, [disarmAudioStandby, setAccent, setColorMode, togglePrivacyMode, waitForAdapter, waitForRoute]);

  const submitCommand = useCallback(async (
    text: string,
    mode: 'text' | 'voice' | 'clap_voice' | 'wake_word' = 'text',
    voiceConf?: number,
  ) => {
    const cleaned = text.trim();
    if (!cleaned || !userRef.current) return;
    ttsRef.current?.stop();
    speechGeneration.current++;
    sttRef.current?.stopListening();
    const session = sessionGeneration.current;
    present({ type: 'interrupt' });
    present({ type: 'conversation', value: 'thinking' });
    const command = ++commandGeneration.current;

    clearInactivityTimer();
    setOpen(true);
    setInterimTranscript('');
    setRuntimeState('THINKING');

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
      // Bound the wait: text control remains usable if the live feed is unavailable.
      await Promise.race([feedReady.current, new Promise(resolve => setTimeout(resolve, 500))]);
      if (session !== sessionGeneration.current) return;
      const run = await jarvisApi.sendCommand({
        text: cleaned,
        thread_id: threadId,
        idempotency_key: idemKey,
        input_mode: mode,
        frontend_context: buildContextEnvelope(),
        voice_confidence: voiceConf,
      });

      if (session !== sessionGeneration.current || command !== commandGeneration.current) return;
      present({ type: 'select', runId: run.run_id });
      present({ type: 'snapshot', run });
      setThreadId(run.thread_id);
      setActiveRunId(run.run_id);

      sseAbortRef.current?.abort();
      const ac = new AbortController();
      sseAbortRef.current = ac;
      jarvisApi.streamRunEvents(
        run.run_id,
        0,
        (evt) => {
          if (session === sessionGeneration.current) acceptEvent(evt);
        },
        ac.signal,
      );

      let uiVerified = true;
      if (run.ui_actions?.length) {
        setRuntimeState('EXECUTING');
        uiVerified = await executeUIActions(run.run_id, run.ui_actions);
      }
      if (session !== sessionGeneration.current || command !== commandGeneration.current) return;

      if (run.pending_approvals?.length) {
        const latestApps = await jarvisApi.getApprovals().catch(() => run.pending_approvals);
        setApprovals(latestApps);
        setRuntimeState('AWAITING_APPROVAL');
      } else if (run.intent === 'control_standby') {
        activeConversationRef.current = false;
        returnToStandbyState();
      } else if (run.intent === 'control_mic_off') {
        activeConversationRef.current = false;
        disarmAudioStandby();
      }

      const displayText = !uiVerified ? 'The requested interface change could not be verified. Check the timeline before retrying.' : privacyRef.current && run.spoken_summary
        ? `${run.final_response} (Privacy masking active for voice output)`
        : run.final_response;

      const assistantMsg: JarvisMessage = {
        id: `m_${Date.now()}_a`,
        role: 'assistant',
        content: displayText,
        run_id: run.run_id,
        timestamp: new Date().toISOString(),
        charts: run.ui_actions.some(action => action.tool === 'ui.show_chart') ? [] : run.charts as JarvisChartSpec[],
        step_results: run.step_results as JarvisStepResult[],
        status: uiVerified ? run.status : 'FAILED',
      };
      setMessages((prev) => [...prev, assistantMsg]);

      const shouldContinueListening =
        activeConversationRef.current &&
        run.intent !== 'control_standby' &&
        run.intent !== 'control_mic_off' &&
        run.next_turn?.listen_after_speech !== false &&
        Boolean(sttRef.current?.isSupported());

      speakAndThen(uiVerified ? run.spoken_summary : displayText, () => {
        if (run.pending_approvals?.length) {
          setRuntimeState('AWAITING_APPROVAL');
          if (shouldContinueListening) startPushToTalkRef.current(true);
        } else if (shouldContinueListening) {
          startPushToTalkRef.current(true);
        } else {
          returnToStandbyState();
        }
      });
    } catch (err) {
      if (session !== sessionGeneration.current) return;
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
  }, [
    buildContextEnvelope,
    acceptEvent,
    clearInactivityTimer,
    disarmAudioStandby,
    executeUIActions,
    returnToStandbyState,
    speakAndThen,
    threadId,
  ]);

  const stopSpeechAndMic = useCallback(() => {
    present({ type: 'interrupt' });
    clearInactivityTimer();
    activeConversationRef.current = false;
    ttsRef.current?.stop();
    speechGeneration.current++;
    present({ type: 'speech.stop' });
    sttRef.current?.stopListening();
    clapDetectorRef.current.setGated(false);
    setInterimTranscript('');
    returnToStandbyState();
  }, [clearInactivityTimer, returnToStandbyState]);

  const startPushToTalk = useCallback((fromConversationLoop = false) => {
    if (!userRef.current) return;
    if (!fromConversationLoop) present({ type: 'interrupt' });
    // Barge-in: stop active TTS & wake-word before opening single STT instance
    ttsRef.current?.stop();
    speechGeneration.current++;
    present({ type: 'speech.stop' });
    wakeWordRef.current?.stopMonitoring();
    clapDetectorRef.current.setGated(true);
    setOpen(true);

    if (!sttRef.current?.isSupported()) {
      activeConversationRef.current = false;
      clapDetectorRef.current.setGated(false);
      returnToStandbyState();
      if (!fromConversationLoop) {
        setMessages((prev) => [
          ...prev,
          {
            id: `m_${Date.now()}_stt`,
            role: 'system',
            content: 'Browser SpeechRecognition is unavailable here. Use the text input below.',
            timestamp: new Date().toISOString(),
          },
        ]);
      }
      return;
    }

    activeConversationRef.current = true;
    scheduleInactivityTimeout();
    setRuntimeState('LISTENING');
    present({ type: 'conversation', value: 'listening' });
    sttRef.current.startListening({
      language: prefsRef.current.language || 'en-IN',
      onInterim: (t) => { present({ type: 'interrupt' }); setInterimTranscript(t); },
      onFinal: (finalText, conf) => {
        clearInactivityTimer();
        setInterimTranscript('');
        clapDetectorRef.current.setGated(false);
        submitCommand(finalText, 'voice', conf);
      },
      onError: (code, message) => {
        const hasLiveStandby = Boolean(streamRef.current && audioCtxRef.current?.state === 'running');
        if (code === 'MIC_PERMISSION_DENIED' && !hasLiveStandby) {
          setMicPermission('denied');
          activeConversationRef.current = false;
        }
        clapDetectorRef.current.setGated(false);
        clearInactivityTimer();
        const nonFatalInLoop =
          fromConversationLoop ||
          hasLiveStandby ||
          code === 'NO-SPEECH' ||
          code === 'NETWORK' ||
          code === 'AUDIO-CAPTURE' ||
          code === 'STT_SERVICE_UNAVAILABLE' ||
          code === 'LANGUAGE-NOT-SUPPORTED';
        if (nonFatalInLoop) {
          activeConversationRef.current = false;
          returnToStandbyState();
          if (!fromConversationLoop) {
            setMessages((prev) => [
              ...prev,
              { id: `m_${Date.now()}_merr`, role: 'system', content: `${message} Use the text input below to command JARVIS.`, timestamp: new Date().toISOString() },
            ]);
          }
          return;
        }
        setRuntimeState('ERROR');
        setMessages((prev) => [
          ...prev,
          { id: `m_${Date.now()}_merr`, role: 'system', content: message, timestamp: new Date().toISOString() },
        ]);
      },
      onEnd: () => {
        clapDetectorRef.current.setGated(false);
        setRuntimeState((prev) => {
          if (prev !== 'LISTENING') return prev;
          if (streamRef.current && audioCtxRef.current?.state === 'running') {
            if (prefsRef.current.wake_word_enabled && prefsRef.current.consent_mic_background) {
              syncWakeWordStandby(true);
            }
            return 'ARMED';
          }
          return 'STANDBY';
        });
      },
    });
  }, [clearInactivityTimer, returnToStandbyState, scheduleInactivityTimeout, submitCommand, syncWakeWordStandby]);

  useEffect(() => { startPushToTalkRef.current = startPushToTalk; }, [startPushToTalk]);

  const activateAssistant = useCallback((
    source: 'double_clap' | 'wake_word' | 'manual',
    trailingCommand?: string,
  ) => {
    if (!userRef.current) return;
    if (activationTimerRef.current !== null) {
      clearTimeout(activationTimerRef.current);
      activationTimerRef.current = null;
    }

    wakeWordRef.current?.stopMonitoring();
    ttsRef.current?.stop();
    speechGeneration.current++;
    present({ type: 'speech.stop' });
    setOpen(true);
    setRuntimeState('ACTIVATING');
    present({ type: 'wake', id: crypto.randomUUID(), at: Date.now() });
    activeConversationRef.current = true;
    diagMutableRef.current.lastWakeTimestamp = new Date().toISOString();
    diagMutableRef.current.lastWakeSource = source;
    setAudioDiagnostics({ ...diagMutableRef.current });

    if (source !== 'manual') {
      playAckChime(prefsRef.current.quiet_mode);
    }

    if (trailingCommand && trailingCommand.trim()) {
      submitCommand(trailingCommand.trim(), source === 'wake_word' ? 'wake_word' : 'clap_voice');
      return;
    }

    const greeting = buildGreetingText(
      userRef.current?.full_name,
      prefsRef.current.preferred_name,
      prefsRef.current.tone_style,
    );
    setRuntimeState('GREETING');
    setMessages((prev) => [
      ...prev,
      {
        id: `m_${Date.now()}_greet`,
        role: 'assistant',
        content: greeting,
        timestamp: new Date().toISOString(),
        status: 'COMPLETED',
      },
    ]);

    speakAndThen(greeting, () => {
      if (sttRef.current?.isSupported()) {
        startPushToTalk(true);
      } else {
        returnToStandbyState();
      }
    });
  }, [returnToStandbyState, speakAndThen, startPushToTalk, submitCommand]);

  useEffect(() => { activateAssistantRef.current = activateAssistant; }, [activateAssistant]);

  const startCalibrationWizard = useCallback(async () => {
    if (!streamRef.current || audioCtxRef.current?.state !== 'running') {
      const ok = await navigator.mediaDevices?.getUserMedia ? true : false;
      if (!ok) return;
    }
    if (calTimerRef.current !== null) {
      clearInterval(calTimerRef.current);
      calTimerRef.current = null;
    }
    calAmbientRmsRef.current = [];
    calAmbientPeaksRef.current = [];
    calPairsRef.current = [];
    calPhaseRef.current = 'AMBIENT';
    setCalibrationTestOnly(true);
    setCalibrationWizard({
      phase: 'AMBIENT',
      ambientSecondsLeft: 4,
      pairsCollected: 0,
      targetPairs: 5,
      recommendation: null,
    });

    let left = 4;
    calTimerRef.current = setInterval(() => {
      left -= 1;
      if (left > 0) {
        setCalibrationWizard((prev) => ({ ...prev, ambientSecondsLeft: left }));
      } else {
        if (calTimerRef.current !== null) {
          clearInterval(calTimerRef.current);
          calTimerRef.current = null;
        }
        calPhaseRef.current = 'CLAP_PAIRS';
        setCalibrationWizard((prev) => ({
          ...prev,
          phase: 'CLAP_PAIRS',
          ambientSecondsLeft: 0,
        }));
      }
    }, 1000);
  }, []);

  const cancelCalibrationWizard = useCallback(() => {
    if (calTimerRef.current !== null) {
      clearInterval(calTimerRef.current);
      calTimerRef.current = null;
    }
    calPhaseRef.current = 'IDLE';
    setCalibrationWizard(INITIAL_CALIBRATION_WIZARD);
  }, []);

  const applyCalibrationRecommendation = useCallback(async () => {
    const rec = calibrationWizard.recommendation;
    if (!rec || !rec.ready) return;
    const updated = await jarvisApi.updatePreferences({
      sensitivity: rec.recommendedSensitivity,
      min_clap_interval_ms: rec.recommendedMinIntervalMs,
      max_clap_interval_ms: rec.recommendedMaxIntervalMs,
    });
    const merged = { ...DEFAULT_PREFS, ...updated };
    setPrefs(merged);
    clapDetectorRef.current.updateConfig({
      sensitivity: rec.recommendedSensitivity,
      minClapIntervalMs: rec.recommendedMinIntervalMs,
      maxClapIntervalMs: rec.recommendedMaxIntervalMs,
      maxTransientDurationMs: rec.recommendedMaxDurationMs,
      minPeakAmplitude: rec.recommendedMinPeak,
    });
    calPhaseRef.current = 'IDLE';
    setCalibrationTestOnly(false);
    setCalibrationWizard(INITIAL_CALIBRATION_WIZARD);
  }, [calibrationWizard.recommendation]);

  const armAudioStandby = useCallback(async (withConsent = false, deviceIdOverride?: string | null): Promise<boolean> => {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      setMicPermission('unsupported');
      diagMutableRef.current.permission = 'unsupported';
      diagMutableRef.current.lastError = 'navigator.mediaDevices.getUserMedia is unsupported in this browser context (requires HTTPS or localhost).';
      setAudioDiagnostics({ ...diagMutableRef.current });
      return false;
    }

    stopAudioTracks();
    const myGen = armGenerationRef.current;
    setRuntimeState('ARMING');
    const targetDeviceId = deviceIdOverride !== undefined ? deviceIdOverride : prefsRef.current.preferred_mic_device_id;

    try {
      const audioConstraints: MediaTrackConstraints = {
        echoCancellation: Boolean(prefsRef.current.clap_echo_cancellation ?? false),
        noiseSuppression: Boolean(prefsRef.current.clap_noise_suppression ?? false),
        autoGainControl: Boolean(prefsRef.current.clap_auto_gain ?? false),
        channelCount: 1,
        ...(targetDeviceId ? { deviceId: { exact: targetDeviceId } } : {}),
      };
      const stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints });
      if (myGen !== armGenerationRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return false;
      }

      setMicPermission('granted');
      streamRef.current = stream;
      const track = stream.getAudioTracks()[0];
      const trackSettings = track?.getSettings?.() || {};

      await refreshAudioDevices();

      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AC();
      audioCtxRef.current = ctx;

      try {
        await ctx.resume();
      } catch {}

      if (ctx.state !== 'running') {
        diagMutableRef.current = {
          ...diagMutableRef.current,
          deviceId: trackSettings.deviceId || null,
          deviceLabel: track?.label || 'Default Microphone',
          trackState: track?.readyState === 'live' ? 'live' : 'ended',
          trackMuted: Boolean(track?.muted),
          sampleRate: ctx.sampleRate || 48000,
          contextState: ctx.state,
          permission: 'granted',
          lastError: 'AudioContext remained suspended due to browser autoplay policy. Click Reconnect Microphone.',
        };
        setAudioDiagnostics({ ...diagMutableRef.current });
        setRuntimeState('ERROR');
        return false;
      }

      ctx.onstatechange = () => {
        if (myGen !== armGenerationRef.current) return;
        diagMutableRef.current.contextState = ctx.state;
        if (ctx.state === 'suspended' || ctx.state === 'interrupted') {
          clapDetectorRef.current.reset();
          setRuntimeState('PAUSED');
        }
        setAudioDiagnostics({ ...diagMutableRef.current });
      };

      if (track) {
        track.onended = () => {
          if (myGen !== armGenerationRef.current) return;
          diagMutableRef.current.trackState = 'ended';
          diagMutableRef.current.lastError = 'Microphone track ended unexpectedly (device unplugged or permission revoked).';
          setAudioDiagnostics({ ...diagMutableRef.current });
          setRuntimeState('ERROR');
        };
        track.onmute = () => {
          diagMutableRef.current.trackMuted = true;
          setAudioDiagnostics({ ...diagMutableRef.current });
        };
        track.onunmute = () => {
          diagMutableRef.current.trackMuted = false;
          setAudioDiagnostics({ ...diagMutableRef.current });
        };
      }

      clapDetectorRef.current.updateConfig({ sampleRate: ctx.sampleRate || 48000 });
      fpsWindowStartRef.current = performance.now();
      fpsWindowFramesRef.current = 0;
      lastFramePerfRef.current = null;

      diagMutableRef.current = {
        ...diagMutableRef.current,
        deviceId: trackSettings.deviceId || null,
        deviceLabel: track?.label || 'Default Microphone',
        trackState: track?.readyState === 'live' ? 'live' : 'ended',
        trackMuted: Boolean(track?.muted),
        sampleRate: ctx.sampleRate || 48000,
        contextState: ctx.state,
        appliedConstraints: trackSettings as Record<string, unknown>,
        frameCount: 0,
        framesPerSec: 0,
        permission: 'granted',
        lastError: null,
      };

      let receivedFirstFrame = false;
      let resolveFirstFrame: ((ok: boolean) => void) | null = null;
      const firstFramePromise = new Promise<boolean>((r) => { resolveFirstFrame = r; });

      const handlePcmFrame = (samples: Float32Array, timestampMs: number, frameSeq?: number) => {
        if (myGen !== armGenerationRef.current) return;
        const nowPerf = performance.now();
        if (!receivedFirstFrame) {
          receivedFirstFrame = true;
          resolveFirstFrame?.(true);
        }

        fpsWindowFramesRef.current += 1;
        const elapsedWin = nowPerf - fpsWindowStartRef.current;
        if (elapsedWin >= 1000) {
          diagMutableRef.current.framesPerSec = Number(((fpsWindowFramesRef.current * 1000) / elapsedWin).toFixed(1));
          fpsWindowStartRef.current = nowPerf;
          fpsWindowFramesRef.current = 0;
        }
        diagMutableRef.current.frameCount += 1;
        diagMutableRef.current.msSinceLastFrame = lastFramePerfRef.current !== null ? Math.round(nowPerf - lastFramePerfRef.current) : 0;
        lastFramePerfRef.current = nowPerf;

        const res = clapDetectorRef.current.processFrame(samples, timestampMs, frameSeq);

        // Calibration sampling if guided wizard active
        if (calPhaseRef.current === 'AMBIENT') {
          calAmbientRmsRef.current.push(res.rms);
          calAmbientPeaksRef.current.push(res.peak);
        } else if (calPhaseRef.current === 'CLAP_PAIRS' && res.transient && res.transient.accepted) {
          calPairsRef.current.push({
            peak: res.transient.peak,
            snrDb: res.transient.snrDb,
            crestFactor: res.transient.crestFactor,
            durationMs: res.transient.durationMs,
            gapMs: res.elapsedPairMs,
          });
          if (res.wakeTriggered) {
            const count = calPairsRef.current.filter((p) => p.gapMs !== null).length;
            if (count >= 5) {
              calPhaseRef.current = 'DONE';
              const rec = computeCalibrationRecommendation(
                calAmbientRmsRef.current,
                calAmbientPeaksRef.current,
                calPairsRef.current,
              );
              setCalibrationWizard({
                phase: 'DONE',
                ambientSecondsLeft: 0,
                pairsCollected: count,
                targetPairs: 5,
                recommendation: rec,
              });
            } else {
              setCalibrationWizard((prev) => ({ ...prev, pairsCollected: count }));
            }
          }
        }

        diagMutableRef.current.rms = Number(res.rms.toFixed(4));
        diagMutableRef.current.peak = Number(res.peak.toFixed(4));
        diagMutableRef.current.noiseFloor = Number(res.noiseFloor.toFixed(4));
        diagMutableRef.current.snrDb = res.snrDb;
        diagMutableRef.current.crestFactor = res.crestFactor;
        diagMutableRef.current.gated = clapDetectorRef.current.isGated();
        diagMutableRef.current.inCooldown = clapDetectorRef.current.isInCooldown(timestampMs);
        diagMutableRef.current.lastRejectionReason = res.lastRejectionReason;

        if (res.transient) {
          setLastTransients((prev) => [res.transient!, ...prev].slice(0, 8));
        }
        if (res.state === 'FIRST_CLAP') {
          setRuntimeState((prev) => (prev === 'ARMED' ? 'FIRST_CLAP' : prev));
        } else if (!res.wakeTriggered) {
          setRuntimeState((prev) => (prev === 'FIRST_CLAP' ? 'ARMED' : prev));
        }

        if (res.wakeTriggered) {
          setLastPairGapMs(res.elapsedPairMs);
          if (testOnlyRef.current) {
            playAckChime(prefsRef.current.quiet_mode);
            setTestWakeCount((c) => c + 1);
          } else {
            activateAssistant('double_clap');
          }
        }

        // Throttle high-frequency UI telemetry updates to ~15Hz
        if (nowPerf - lastUiEmitMsRef.current >= 66 || res.transient || res.wakeTriggered) {
          lastUiEmitMsRef.current = nowPerf;
          setMicLevel(Math.min(1, res.rms * 6));
          setNoiseFloor(res.noiseFloor);
          setAudioDiagnostics({ ...diagMutableRef.current });
        }
      };

      const source = ctx.createMediaStreamSource(stream);
      sourceNodeRef.current = source;

      const startAnalyserFallback = () => {
        if (myGen !== armGenerationRef.current) return;
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        source.connect(analyser);
        analyserRef.current = analyser;
        diagMutableRef.current.captureMode = 'analyser';
        const buf = new Float32Array(analyser.fftSize);
        const tick = () => {
          if (myGen !== armGenerationRef.current || !streamRef.current) return;
          const now = performance.now();
          if (now - lastAnalyserTsRef.current >= 10) {
            lastAnalyserTsRef.current = now;
            analyser.getFloatTimeDomainData(buf);
            handlePcmFrame(buf, now);
          }
          rafRef.current = requestAnimationFrame(tick);
        };
        rafRef.current = requestAnimationFrame(tick);
      };

      let workletLoaded = false;
      if (ctx.audioWorklet) {
        try {
          await ctx.audioWorklet.addModule('/worklets/clap-processor.js');
          if (myGen !== armGenerationRef.current) return false;
          const node = new AudioWorkletNode(ctx, 'clap-processor', {
            numberOfInputs: 1,
            numberOfOutputs: 1,
            outputChannelCount: [1],
          });
          // Pull the Web Audio graph reliably through a zero-gain sink (strictly silent)
          const zeroSink = ctx.createGain();
          zeroSink.gain.value = 0;
          node.port.onmessage = (ev) => {
            const payload = ev.data;
            if (!payload?.samples) return;
            const sr = typeof payload.sampleRate === 'number' && payload.sampleRate > 0 ? payload.sampleRate : ctx.sampleRate || 48000;
            const tsMs = typeof payload.sampleIndex === 'number'
              ? (payload.sampleIndex / sr) * 1000
              : performance.now();
            handlePcmFrame(payload.samples as Float32Array, tsMs, typeof payload.frameSeq === 'number' ? payload.frameSeq : undefined);
          };
          source.connect(node);
          node.connect(zeroSink);
          zeroSink.connect(ctx.destination);
          workletNodeRef.current = node;
          gainSinkRef.current = zeroSink;
          diagMutableRef.current.captureMode = 'worklet';
          workletLoaded = true;
        } catch (err) {
          diagMutableRef.current.lastError = `AudioWorklet unavailable (${err instanceof Error ? err.message : 'fallback'}); switching to AnalyserNode.`;
        }
      }

      if (!workletLoaded) {
        startAnalyserFallback();
      } else {
        // Watchdog: if AudioWorklet loads cleanly yet emits 0 frames within 850ms, fall back automatically
        watchdogTimerRef.current = setTimeout(() => {
          if (myGen !== armGenerationRef.current || receivedFirstFrame) return;
          diagMutableRef.current.lastError = 'AudioWorklet yielded 0 frames in 850ms; falling back to AnalyserNode.';
          try { workletNodeRef.current?.disconnect(); } catch {}
          try { gainSinkRef.current?.disconnect(); } catch {}
          workletNodeRef.current = null;
          gainSinkRef.current = null;
          startAnalyserFallback();
        }, 850);
      }

      const gotFrames = await Promise.race([
        firstFramePromise,
        new Promise<boolean>((r) => setTimeout(() => r(receivedFirstFrame), 1900)),
      ]);
      if (myGen !== armGenerationRef.current) return false;

      if (!gotFrames) {
        diagMutableRef.current.lastError = 'Microphone track active but 0 PCM frames arrived within 1.9s.';
        setAudioDiagnostics({ ...diagMutableRef.current });
        setRuntimeState('ERROR');
        return false;
      }

      setRuntimeState('ARMED');
      syncWakeWordStandby(true);
      setAudioDiagnostics({ ...diagMutableRef.current });

      if (withConsent && (!prefsRef.current.consent_mic_background || !prefsRef.current.clap_wake_enabled)) {
        const updated = await jarvisApi.updatePreferences({
          clap_wake_enabled: true,
          consent_mic_background: true,
        }).catch(() => null);
        if (updated) setPrefs({ ...DEFAULT_PREFS, ...updated });
      }
      return true;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Microphone access failed or denied.';
      setMicPermission('denied');
      diagMutableRef.current.permission = 'denied';
      diagMutableRef.current.lastError = msg;
      setAudioDiagnostics({ ...diagMutableRef.current });
      setRuntimeState('ERROR');
      return false;
    }
  }, [activateAssistant, refreshAudioDevices, stopAudioTracks, syncWakeWordStandby]);

  const reconnectMicrophone = useCallback(async (): Promise<boolean> => {
    return armAudioStandby(false, prefsRef.current.preferred_mic_device_id);
  }, [armAudioStandby]);

  // Tab visibility / OS background suspension handling
  useEffect(() => {
    const onVis = () => {
      if (!streamRef.current) return;
      if (document.hidden) {
        clapDetectorRef.current.setGated(true);
        clapDetectorRef.current.reset();
        wakeWordRef.current?.stopMonitoring();
        setRuntimeState('PAUSED');
      } else {
        clapDetectorRef.current.reset();
        clapDetectorRef.current.setGated(false);
        audioCtxRef.current?.resume().then(() => {
          setRuntimeState(audioCtxRef.current?.state === 'running' ? 'ARMED' : 'PAUSED');
          syncWakeWordStandby(true);
        }).catch(() => {
          setRuntimeState('PAUSED');
        });
      }
    };
    document.addEventListener('visibilitychange', onVis);
    return () => document.removeEventListener('visibilitychange', onVis);
  }, [syncWakeWordStandby]);

  // Global hotkeys: Ctrl+J toggle HUD, Ctrl+Shift+Space push-to-talk
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!user) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'j') {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.ctrlKey && e.shiftKey && e.code === 'Space') {
        e.preventDefault();
        startPushToTalk(false);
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
    const session = sessionGeneration.current;
    const runId = approvals.find(a => a.id === approvalId)?.run_id;
    const res = await jarvisApi.decideApproval(approvalId, decision, undefined, editedArgs).catch(error => {
      if (session === sessionGeneration.current && runId) {
        present({ type: 'outcome', runId, status: 'FAILED' });
        setMessages(prev => [...prev, { id: crypto.randomUUID(), role: 'assistant', content: 'The approval could not be committed. Review the proposal and timeline before retrying.', timestamp: new Date().toISOString(), status: 'FAILED' }]);
      }
      throw error;
    });
    if (session !== sessionGeneration.current) return;
    setApprovals((prev) => prev.filter((a) => a.id !== approvalId));
    if (decision === 'REJECT') {
      if (runId) present({ type: 'outcome', runId, status: 'CANCELLED' });
      setMessages((prev) => [
        ...prev,
        { id: `m_${Date.now()}_rej`, role: 'assistant', content: 'Proposal cancelled. No financial records were changed.', timestamp: new Date().toISOString() },
      ]);
      returnToStandbyState();
      return;
    }
    if (!res.executed || !res.result) {
      if (runId) present({ type: 'outcome', runId, status: 'FAILED' });
      return;
    }
    let summary = String((res.result || {}).summary || 'Approved action has been saved.');
    const actions = ((res.result || {}).ui_actions || []) as UIActionDirective[];
    if (actions.length && res.approval?.run_id) {
      const verified = await executeUIActions(res.approval.run_id, actions);
      if (session !== sessionGeneration.current) return;
      if (!verified) summary += ' The record was committed, but the interface update could not be verified.';
    }
    if (runId) present({ type: 'outcome', runId, status: 'COMPLETED' });
    setMessages((prev) => [
      ...prev,
      { id: `m_${Date.now()}_ok`, role: 'assistant', content: summary, run_id: res.approval?.run_id, timestamp: new Date().toISOString(), status: 'COMPLETED' },
    ]);
    speakAndThen(summary, () => {
      if (activeConversationRef.current && sttRef.current?.isSupported()) {
        startPushToTalk(true);
      } else {
        returnToStandbyState();
      }
    });
  }, [approvals, executeUIActions, returnToStandbyState, speakAndThen, startPushToTalk]);

  const cancelActiveRun = useCallback(async () => {
    const session = sessionGeneration.current;
    stopSpeechAndMic();
    if (!activeRunId) return;
    try {
      const res = await jarvisApi.cancelRun(activeRunId);
      if (session !== sessionGeneration.current) return;
      present({ type: 'outcome', runId: activeRunId, status: res.status });
      setApprovals((prev) => prev.filter((a) => a.run_id !== activeRunId));
      setMessages((prev) => [
        ...prev,
        { id: `m_${Date.now()}_can`, role: 'assistant', content: res.message, run_id: activeRunId, timestamp: new Date().toISOString(), status: 'CANCELLED' },
      ]);
    } catch {}
  }, [activeRunId, stopSpeechAndMic]);

  const updatePrefs = useCallback(async (partial: Partial<JarvisPreferences>) => {
    const updated = await jarvisApi.updatePreferences(partial);
    const merged = { ...DEFAULT_PREFS, ...updated };
    setPrefs(merged);
    prefsRef.current = merged;
    clapDetectorRef.current.updateConfig({
      sensitivity: merged.sensitivity,
      minClapIntervalMs: merged.min_clap_interval_ms,
      maxClapIntervalMs: merged.max_clap_interval_ms,
      cooldownMs: merged.cooldown_ms,
    });
    if (streamRef.current) {
      syncWakeWordStandby(Boolean(merged.wake_word_enabled && merged.consent_mic_background));
    }
  }, [syncWakeWordStandby]);

  const clearConversation = useCallback(async () => {
    if (threadId) {
      await jarvisApi.deleteThread(threadId).catch(() => {});
    }
    setThreadId(null);
    setActiveRunId(null);
    setMessages([]);
    setEvents([]);
  }, [threadId]);

  const exportAudioDiagnosticsJson = useCallback((): string => {
    return JSON.stringify(
      {
        exported_at: new Date().toISOString(),
        privacy_note: 'No raw microphone PCM audio is included in this diagnostics snapshot.',
        runtime_state: runtimeState,
        detector_config: clapDetectorRef.current.getConfig(),
        diagnostics: diagMutableRef.current,
        recent_transients: lastTransients,
      },
      null,
      2,
    );
  }, [lastTransients, runtimeState]);

  const value = useMemo<JarvisContextValue>(() => ({
    avatar,
    open,
    setOpen,
    runtimeState,
    micPermission,
    micLevel,
    noiseFloor,
    lastTransients,
    lastPairGapMs,
    testWakeCount,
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
    audioDiagnostics,
    audioInputDevices,
    calibrationWizard,
    registerPageAdapter,
    submitCommand,
    activateAssistant,
    decideApproval,
    cancelActiveRun,
    stopSpeechAndMic,
    startPushToTalk: () => startPushToTalk(false),
    armAudioStandby,
    reconnectMicrophone,
    refreshAudioDevices,
    disarmAudioStandby,
    startCalibrationWizard,
    cancelCalibrationWizard,
    applyCalibrationRecommendation,
    exportAudioDiagnosticsJson,
    updatePrefs,
    refreshProactive,
    clearConversation,
  }), [
    avatar, open, runtimeState, micPermission, micLevel, noiseFloor, lastTransients,
    lastPairGapMs, testWakeCount, calibrationTestOnly, interimTranscript, messages, events,
    activeRunId, approvals, proactiveAlerts, prefs, capabilities, activeOrgId,
    frontendFilters, selectedRecord, audioDiagnostics, audioInputDevices, calibrationWizard,
    registerPageAdapter, submitCommand, activateAssistant, decideApproval, cancelActiveRun,
    stopSpeechAndMic, startPushToTalk, armAudioStandby, reconnectMicrophone,
    refreshAudioDevices, disarmAudioStandby, startCalibrationWizard, cancelCalibrationWizard,
    applyCalibrationRecommendation, exportAudioDiagnosticsJson, updatePrefs, refreshProactive, clearConversation,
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
