import { tokenStore } from '@/lib/api';
import type { UIReceiptStatus } from './actions';
import type {
  ApprovalProposal,
  FrontendContextEnvelope,
  JarvisEventRecord,
  JarvisPreferences,
  JarvisRunResponse,
  ProactiveAlert,
} from './types';

const API_BASE = '/api/v1/jarvis';

async function jarvisFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = tokenStore.get();
  const headers: Record<string, string> = {
    ...(init.body ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { 'X-Access-Token': token } : {}),
    ...((init.headers as Record<string, string>) || {}),
  };
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: 'include',
  });
  if (!res.ok) {
    let msg = `JARVIS API error (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch {}
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const jarvisApi = {
  /** Live user feed is established before commands; run SSE remains the replay path. */
  observeEvents: async (onEvent: (event: JarvisEventRecord) => void, signal: AbortSignal, onConnected: () => void): Promise<void> => {
    const token = tokenStore.get();
    const response = await fetch(`${API_BASE}/events`, { headers: token ? { 'X-Access-Token': token } : {}, credentials: 'include', signal });
    if (!response.ok || !response.body) throw new Error('Live presentation feed unavailable');
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    try {
      while (!signal.aborted) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        if (buffer.length > 1_000_000) throw new Error('Event frame too large');
        const frames = buffer.split('\n\n'); buffer = frames.pop() || '';
        for (const frame of frames) {
          const line = frame.split('\n').find(x => x.startsWith('data: '));
          if (!line) continue;
          let event;
          try { event = JSON.parse(line.slice(6)); } catch { continue; }
          if (event.type === 'stream.connected') onConnected();
          else if (event.run_id && event.seq) onEvent(event);
        }
      }
    } finally { reader.releaseLock(); }
  },
  sendCommand: (payload: {
    text: string;
    thread_id?: string | null;
    idempotency_key?: string;
    input_mode?: 'text' | 'voice' | 'clap_voice' | 'wake_word' | 'alert';
    frontend_context: FrontendContextEnvelope;
    voice_confidence?: number;
  }) =>
    jarvisFetch<JarvisRunResponse>('/commands', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getRun: (runId: string) => jarvisFetch<JarvisRunResponse & { events: JarvisEventRecord[] }>(`/runs/${runId}`),

  cancelRun: (runId: string) =>
    jarvisFetch<{ run_id: string; status: string; message: string }>(`/runs/${runId}/cancel`, {
      method: 'POST',
    }),

  sendUIReceipt: (
    runId: string,
    body: {
      action_id: string;
      tool: string;
      status: UIReceiptStatus;
      detail?: string;
      verified_state?: Record<string, unknown>;
    },
  ) =>
    jarvisFetch<{ recorded: boolean }>(`/runs/${runId}/ui-receipts`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  getApprovals: () => jarvisFetch<ApprovalProposal[]>('/approvals'),

  decideApproval: (
    approvalId: string,
    decision: 'APPROVE' | 'REJECT',
    note?: string,
    edited_arguments?: Record<string, unknown>,
  ) =>
    jarvisFetch<{ approval: ApprovalProposal; executed: boolean; result: Record<string, unknown> | null }>(
      `/approvals/${approvalId}/decision`,
      {
        method: 'POST',
        body: JSON.stringify({ decision, note, edited_arguments }),
      },
    ),

  getCapabilities: () => jarvisFetch<Record<string, unknown>>('/capabilities'),
  getPreferences: () => jarvisFetch<JarvisPreferences>('/preferences'),
  updatePreferences: (prefs: Partial<JarvisPreferences>) =>
    jarvisFetch<JarvisPreferences>('/preferences', {
      method: 'PUT',
      body: JSON.stringify(prefs),
    }),

  listThreads: () => jarvisFetch<Array<{ id: string; title: string; updated_at: string }>>('/threads'),
  getThread: (threadId: string) =>
    jarvisFetch<{ id: string; title: string; messages: Array<{ id: string; role: string; content: string; run_id?: string; created_at: string }> }>(
      `/threads/${threadId}`,
    ),
  deleteThread: (threadId: string) => jarvisFetch<{ deleted: boolean }>(`/threads/${threadId}`, { method: 'DELETE' }),

  listAlerts: () => jarvisFetch<Array<Record<string, unknown>>>('/alerts'),
  createAlert: (rule: Record<string, unknown>) =>
    jarvisFetch<Record<string, unknown>>('/alerts', { method: 'POST', body: JSON.stringify(rule) }),
  patchAlert: (id: string, body: Record<string, unknown>) =>
    jarvisFetch<Record<string, unknown>>(`/alerts/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteAlert: (id: string) => jarvisFetch<{ deleted: boolean }>(`/alerts/${id}`, { method: 'DELETE' }),

  getProactive: (orgId?: string | null) =>
    jarvisFetch<{ alert_count: number; alerts: ProactiveAlert[]; checked_at: string }>(
      `/proactive${orgId ? `?org_id=${encodeURIComponent(orgId)}` : ''}`,
    ),

  createRealtimeVoiceSession: () =>
    jarvisFetch<Record<string, unknown>>('/voice/session?provider=openai_realtime', { method: 'POST' }),

  listDevices: () => jarvisFetch<Array<Record<string, unknown>>>('/devices'),
  startDevicePairing: () => jarvisFetch<{ pairing_code: string; expires_at: string }>('/devices/pair/start', { method: 'POST' }),
  revokeDevice: (deviceId: string) => jarvisFetch<{ revoked: boolean }>(`/devices/${deviceId}`, { method: 'DELETE' }),

  /** Download report cleanly using header-authenticated fetch (never puts tokens in URLs). */
  downloadReportWithAuth: async (url: string, filename: string): Promise<boolean> => {
    const token = tokenStore.get();
    const res = await fetch(url, {
      headers: token ? { 'X-Access-Token': token } : {},
      credentials: 'include',
    });
    if (!res.ok) return false;
    const blob = await res.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(objUrl);
    return true;
  },

  /** Authenticated header-based SSE subscription with sequence cursor replay. */
  streamRunEvents: (
    runId: string,
    sinceSeq: number,
    onEvent: (evt: JarvisEventRecord) => void,
    signal: AbortSignal,
  ): Promise<void> => {
    const token = tokenStore.get();
    return fetch(`${API_BASE}/runs/${runId}/events?since_seq=${sinceSeq}`, {
      headers: token ? { 'X-Access-Token': token } : {},
      credentials: 'include',
      signal,
    }).then(async (res) => {
      if (!res.ok || !res.body) return;
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split('\n\n');
        buf = parts.pop() || '';
        for (const chunk of parts) {
          const dataLine = chunk.split('\n').find((l) => l.startsWith('data: '));
          if (!dataLine) continue;
          try {
            const parsed = JSON.parse(dataLine.slice(6)) as JarvisEventRecord;
            onEvent(parsed);
          } catch {}
        }
      }
    }).catch(() => {});
  },
};
