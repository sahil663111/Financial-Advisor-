export type JarvisRuntimeState =
  | 'DISABLED'
  | 'STANDBY'
  | 'ARMING'
  | 'ARMED'
  | 'PAUSED'
  | 'FIRST_CLAP'
  | 'ACTIVATING'
  | 'GREETING'
  | 'LISTENING'
  | 'TRANSCRIBING'
  | 'THINKING'
  | 'EXECUTING'
  | 'AWAITING_APPROVAL'
  | 'SPEAKING'
  | 'ERROR'
  | 'OFFLINE';

export interface AudioDiagnosticsSnapshot {
  deviceId: string | null;
  deviceLabel: string;
  trackState: 'none' | 'live' | 'ended';
  trackMuted: boolean;
  sampleRate: number;
  contextState: 'none' | 'suspended' | 'running' | 'closed' | 'interrupted';
  captureMode: 'none' | 'worklet' | 'analyser';
  appliedConstraints: Record<string, unknown>;
  frameCount: number;
  framesPerSec: number;
  msSinceLastFrame: number | null;
  rms: number;
  peak: number;
  noiseFloor: number;
  snrDb: number;
  crestFactor: number;
  gated: boolean;
  inCooldown: boolean;
  lastRejectionReason: string | null;
  lastWakeTimestamp: string | null;
  lastWakeSource: string | null;
  sttSupported: boolean;
  wakeWordStatus: string;
  permission: 'unknown' | 'granted' | 'denied' | 'unsupported';
  lastError: string | null;
}

export interface AudioInputDeviceInfo {
  deviceId: string;
  label: string;
}

export interface FrontendContextEnvelope {
  version: number;
  page_key: string;
  current_path: string;
  active_org_id?: string | null;
  selected_record_id?: string | null;
  selected_record_type?: string | null;
  date_range?: {
    start_date?: string | null;
    end_date?: string | null;
    label?: string | null;
  } | null;
  filters: Record<string, unknown>;
  chart_id?: string | null;
  timezone: string;
  selected_values: Record<string, unknown>;
}

export interface UIActionDirective {
  action_id: string;
  tool: string;
  params: Record<string, unknown>;
  requires_ack?: boolean;
}

export interface ApprovalProposal {
  id: string;
  run_id: string;
  thread_id: string;
  step_id: string;
  tool_name: string;
  arguments: Record<string, unknown>;
  org_id?: string | null;
  risk_class: string;
  version: number;
  digest: string;
  summary: string;
  before_after: Record<string, unknown>;
  consequences: string[];
  status: string;
  expires_at: string;
}

export interface JarvisChartSpec {
  title: string;
  chart_type: 'bar' | 'line';
  unit: string;
  period_label: string;
  series?: string[];
  data: Array<Record<string, string | number>>;
}

export interface JarvisStepResult {
  step_id: string;
  tool: string;
  status: string;
  duration_ms?: number;
  error?: string;
  result?: Record<string, unknown>;
}

export interface JarvisRunResponse {
  run_id: string;
  user_id: string;
  thread_id: string;
  mode?: string;
  status: string;
  intent: string;
  assistant_message?: string;
  step_results: JarvisStepResult[];
  ui_actions: UIActionDirective[];
  pending_approvals: ApprovalProposal[];
  charts: JarvisChartSpec[];
  evidence?: Array<Record<string, unknown>>;
  next_turn?: {
    listen_after_speech?: boolean;
    expecting?: string;
  };
  final_response: string;
  spoken_summary: string;
  duration_ms: number;
  deduplicated?: boolean;
}

export interface JarvisPreferences {
  voice_enabled: boolean;
  tts_enabled: boolean;
  clap_wake_enabled: boolean;
  wake_word_enabled: boolean;
  wake_word: string;
  sensitivity: number;
  min_clap_interval_ms: number;
  max_clap_interval_ms: number;
  cooldown_ms: number;
  quiet_mode: boolean;
  speaking_rate: number;
  verbosity: 'CONCISE' | 'BALANCED' | 'DETAILED';
  language: string;
  realtime_voice_provider: 'browser' | 'gemini' | 'openai_realtime' | 'disabled';
  consent_mic_background: boolean;
  preferred_date_range: string;
  preferred_report_format: 'csv' | 'pdf' | 'excel';
  preferred_name?: string | null;
  tone_style?: 'WARM' | 'FORMAL' | 'DIRECT';
  inactivity_timeout_sec?: number;
  clap_echo_cancellation?: boolean;
  clap_auto_gain?: boolean;
  clap_noise_suppression?: boolean;
  preferred_mic_device_id?: string | null;
}

export interface JarvisEventRecord {
  version: number;
  run_id: string;
  seq: number;
  type: string;
  timestamp: string;
  step_id?: string | null;
  payload: Record<string, unknown>;
}

export interface ProactiveAlert {
  source?: string;
  rule_id?: string;
  severity: 'CRITICAL' | 'WARNING' | 'INFO';
  title: string;
  message: string;
  deterministic?: boolean;
  quiet_hours_suppressed?: boolean;
}

export interface JarvisMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  run_id?: string | null;
  timestamp: string;
  charts?: JarvisChartSpec[];
  step_results?: JarvisStepResult[];
  status?: string;
}
