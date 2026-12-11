import type { JarvisEventRecord, JarvisRunResponse } from '../types';

export type Phase = 'STANDBY' | 'GREETING' | 'LISTENING' | 'THINKING' | 'SPEAKING' | 'WORKING' | 'WAITING_APPROVAL' | 'WAITING' | 'CLARIFYING' | 'PRESENTING' | 'RECOVERING' | 'DISABLED';
export type Task = 'none' | 'running' | 'waiting' | 'approval' | 'succeeded' | 'failed' | 'cancelled';
export interface AvatarState {
  conversation: 'idle' | 'greeting' | 'listening' | 'thinking';
  task: Task;
  runId?: string;
  utteranceId?: string;
  activationId?: string;
  activationAt: number;
  clarification: boolean;
  disabled: boolean;
  interrupted: boolean;
  cursors: Record<string, number>;
  terminal: string[];
  pendingUI: Record<string, string>;
  failedStep: boolean;
}
export const initialAvatarState: AvatarState = { conversation: 'idle', task: 'none', activationAt: 0, clarification: false, disabled: false, interrupted: false, cursors: {}, terminal: [], pendingUI: {}, failedStep: false };
export type AvatarInput =
  | { type: 'reset'; disabled?: boolean }
  | { type: 'wake'; id: string; at: number }
  | { type: 'conversation'; value: AvatarState['conversation'] }
  | { type: 'speech.start'; id: string }
  | { type: 'speech.end'; id: string }
  | { type: 'speech.stop' }
  | { type: 'interrupt' }
  | { type: 'select'; runId: string }
  | { type: 'outcome'; runId: string; status: string }
  | { type: 'event'; event: JarvisEventRecord }
  | { type: 'snapshot'; run: JarvisRunResponse }
  | { type: 'receipt'; runId: string; actionId: string; status: string };

function finish(s: AvatarState, status: string): AvatarState {
  if (status === 'AWAITING_APPROVAL') return { ...s, task: 'approval' };
  if (status === 'CLARIFICATION_REQUIRED') return { ...s, task: 'waiting', clarification: true };
  if (['FAILED', 'BLOCKED'].includes(status)) return { ...s, task: 'failed' };
  if (status === 'CANCELLED') return { ...s, task: 'cancelled' };
  if (status !== 'COMPLETED') return s;
  const receipts = Object.values(s.pendingUI);
  if (s.task === 'none' && receipts.length === 0) return s;
  return { ...s, task: s.failedStep || receipts.some(x => !['PENDING', 'SUCCEEDED'].includes(x)) ? 'failed' : receipts.includes('PENDING') ? 'waiting' : 'succeeded' };
}

/** Presentation only. No actions, financial values, generated metadata or permissions. */
export function avatarReducer(s: AvatarState, input: AvatarInput): AvatarState {
  if (input.type === 'reset') return { ...initialAvatarState, disabled: Boolean(input.disabled) };
  if (input.type === 'wake') return s.activationId === input.id ? s : { ...s, activationId: input.id, activationAt: input.at, conversation: 'greeting', utteranceId: undefined, interrupted: false };
  if (input.type === 'interrupt') return { ...s, interrupted: true, utteranceId: undefined };
  if (input.type === 'conversation') return { ...s, conversation: input.value };
  if (input.type === 'speech.start') return { ...s, utteranceId: input.id };
  if (input.type === 'speech.end') return s.utteranceId === input.id ? { ...s, utteranceId: undefined, conversation: 'idle' } : s;
  if (input.type === 'speech.stop') return { ...s, utteranceId: undefined, conversation: 'idle' };
  if (input.type === 'select') return s.runId === input.runId ? s : { ...s, runId: input.runId, task: 'none', pendingUI: {}, failedStep: false, clarification: false };
  if (input.type === 'outcome') return s.runId === input.runId ? finish(s, input.status) : s;
  if (input.type === 'receipt') {
    if (s.runId !== input.runId) return s;
    const next = { ...s, pendingUI: { ...s.pendingUI, [input.actionId]: input.status } };
    return s.terminal.includes(input.runId) ? finish(next, 'COMPLETED') : next;
  }
  if (input.type === 'snapshot') {
    const r = input.run;
    // A late HTTP response must not hijack a newer run selected by the live stream.
    if (s.runId && s.runId !== r.run_id) return s;
    const pendingUI = { ...s.pendingUI };
    for (const a of r.ui_actions || []) pendingUI[a.action_id] ??= 'PENDING';
    const failedStep = (r.step_results || []).some(x => !['SUCCEEDED', 'DEDUPLICATED', 'AWAITING_APPROVAL'].includes(x.status));
    const terminal = s.terminal.filter(x => x !== r.run_id);
    if (!['AWAITING_APPROVAL','CLARIFICATION_REQUIRED','RUNNING'].includes(r.status)) terminal.push(r.run_id);
    const task = (r.step_results || []).length > 0 && s.task === 'none' ? 'running' : s.task;
    return finish({ ...s, task, runId: r.run_id, pendingUI, failedStep, terminal: terminal.slice(-32) }, r.status);
  }
  const e = input.event;
  if (!e || typeof e.run_id !== 'string' || e.run_id.length > 100 || !Number.isSafeInteger(e.seq) || e.seq <= (s.cursors[e.run_id] || 0) || !e.payload || typeof e.payload !== 'object') return s;
  const cursors = Object.fromEntries([...Object.entries(s.cursors).filter(([id]) => id !== e.run_id).slice(-31), [e.run_id, e.seq]]);
  let n = { ...s, cursors };
  if (s.terminal.includes(e.run_id)) return n;
  if (e.type === 'run.started') return { ...n, runId: e.run_id, task: 'none', clarification: false, failedStep: false, pendingUI: {} };
  if (s.runId !== e.run_id || s.terminal.includes(e.run_id)) return n;
  const p = e.payload;
  if (s.task === 'approval' && !['approval.executing','approval.resolved','run.failed','run.cancelled','run.completed'].includes(e.type)) return n;
  if (e.type === 'approval.executing') n = { ...n, task: 'running' };
  if (e.type === 'approval.resolved' && p.decision === 'REJECT') n = { ...n, task: 'cancelled' };
  if (e.type === 'step.started') n = { ...n, task: 'running' };
  if (['step.failed','tool.failed'].includes(e.type) || (['step.completed','tool.completed'].includes(e.type) && p.status && !['SUCCEEDED', 'DEDUPLICATED', 'AWAITING_APPROVAL'].includes(String(p.status)))) n = { ...n, failedStep: true, task: 'failed' };
  if (e.type === 'approval.required') n = { ...n, task: 'approval' };
  if (e.type === 'ui.action' && typeof p.action_id === 'string') n = { ...n, pendingUI: { ...n.pendingUI, [p.action_id]: 'PENDING' } };
  if (['run.completed', 'run.failed', 'run.cancelled'].includes(e.type)) {
    n = finish(n, String(p.status || (e.type === 'run.failed' ? 'FAILED' : e.type === 'run.cancelled' ? 'CANCELLED' : 'UNKNOWN')));
    // Approval/clarification are resumable; final HTTP snapshots resolve UI receipts.
    if (!['approval', 'waiting'].includes(n.task)) n = { ...n, terminal: [...n.terminal, e.run_id].slice(-32) };
  }
  return n;
}

export function avatarPhase(s: AvatarState): Phase {
  if (s.disabled) return 'DISABLED';
  if (s.task === 'failed' || s.task === 'cancelled') return 'RECOVERING';
  if (s.conversation === 'listening') return 'LISTENING';
  if (s.task === 'approval') return 'WAITING_APPROVAL';
  if (s.clarification) return 'CLARIFYING';
  if (s.utteranceId) return 'SPEAKING';
  if (s.task === 'waiting') return 'WAITING';
  if (s.conversation === 'greeting') return 'GREETING';
  if (s.task === 'running') return 'WORKING';
  if (s.conversation === 'thinking') return 'THINKING';
  if (s.task === 'succeeded') return 'PRESENTING';
  return 'STANDBY';
}

export const phaseLabels: Record<Phase, string> = { STANDBY: 'Ready', GREETING: 'Greeting', LISTENING: 'Listening', THINKING: 'Thinking', SPEAKING: 'Speaking', WORKING: 'Working — active tool', WAITING: 'Waiting for a verified receipt', WAITING_APPROVAL: 'Waiting for your approval', CLARIFYING: 'More information needed', PRESENTING: 'Verified result available', RECOVERING: 'Work stopped — check the result', DISABLED: 'Assistant off' };
