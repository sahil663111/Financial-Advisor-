'use client';

import { useState } from 'react';
import { usePathname } from 'next/navigation';
import { useAuth } from '@/contexts/AuthContext';
import { useJarvis } from '@/contexts/JarvisContext';
import JarvisOrb from './JarvisOrb';
import ClapCalibration from './ClapCalibration';
import JarvisAvatarPanel from './avatar/JarvisAvatarPanel';
import './avatar/avatar.css';
import { formatINR } from '@/lib/utils';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  Mic,
  Send,
  ShieldCheck,
  Sliders,
  Square,
  Terminal,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';

const QUICK_COMMANDS = [
  'Hi Jarvis',
  'What can you do?',
  'Open expenses and show only food from last month',
  'Compare monthly spending with last month',
  'Can I hire 2 people at ₹30k each for 6 months if sales fall 15%?',
];

export default function JarvisOverlay() {
  const { user, loading } = useAuth();
  const pathname = usePathname() || '/';
  const {
    open,
    setOpen,
    runtimeState,
    micLevel,
    interimTranscript,
    messages,
    events,
    approvals,
    proactiveAlerts,
    activeOrgId,
    frontendFilters,
    submitCommand,
    decideApproval,
    cancelActiveRun,
    stopSpeechAndMic,
    startPushToTalk,
    refreshProactive,
    clearConversation,
  } = useJarvis();

  const [tab, setTab] = useState<'console' | 'approvals' | 'timeline' | 'alerts' | 'calibration'>('console');
  const [inputText, setInputText] = useState('');
  const [editedAmountMap, setEditedAmountMap] = useState<Record<string, string>>({});
  const [decidingId, setDecidingId] = useState<string | null>(null);

  if (loading || !user || pathname === '/login') {
    return null;
  }

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim()) return;
    const cmd = inputText.trim();
    setInputText('');
    await submitCommand(cmd, 'text');
  };

  const handleApprove = async (appId: string, toolName: string, currentArgs: Record<string, unknown>) => {
    setDecidingId(appId);
    try {
      const editedStr = editedAmountMap[appId];
      let editedArgs: Record<string, unknown> | undefined;
      if (editedStr && !Number.isNaN(Number(editedStr)) && Number(editedStr) > 0) {
        if (toolName === 'expense.commit_create') editedArgs = { amount: Number(editedStr) };
        else if (toolName === 'budget.commit_upsert') editedArgs = { monthly_limit: Number(editedStr) };
        else if (toolName === 'goal.commit_create') editedArgs = { target_amount: Number(editedStr) };
      } else if (currentArgs.amount) {
        editedArgs = undefined;
      }
      await decideApproval(appId, 'APPROVE', editedArgs);
    } finally {
      setDecidingId(null);
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-50 flex flex-col items-end gap-3" data-testid="jarvis-shell">
      {open && (
        <section
          aria-label="JARVIS Financial OS Controller"
          className="w-[min(94vw,470px)] h-[min(82vh,640px)] flex flex-col rounded-2xl bg-slate-950/95 backdrop-blur-xl border border-cyan-500/35 shadow-2xl overflow-hidden text-slate-100"
        >
          {/* HUD Top Bar */}
          <header className="px-4 py-3 border-b border-slate-800/90 flex items-center justify-between bg-gradient-to-r from-slate-900 via-slate-950 to-cyan-950/30">
            <div className="flex items-center gap-2.5">
              <div className="w-2.5 h-2.5 rounded-full bg-cyan-400 animate-pulse" />
              <div>
                <h2 className="text-sm font-bold tracking-wide text-white">JARVIS CONTROLLER</h2>
                <p className="text-[10px] font-mono text-cyan-300/90">
                  {runtimeState} · {pathname}{activeOrgId ? ` · Org ${activeOrgId.slice(-6)}` : ''}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1.5">
              {(['LISTENING', 'SPEAKING', 'GREETING', 'ACTIVATING', 'THINKING', 'EXECUTING'] as string[]).includes(runtimeState) && (
                <button
                  type="button"
                  onClick={() => (runtimeState === 'SPEAKING' || runtimeState === 'GREETING' || runtimeState === 'LISTENING') ? stopSpeechAndMic() : cancelActiveRun()}
                  title="Stop / Barge-in"
                  className="px-2 py-1 rounded-lg bg-rose-500/20 border border-rose-500/40 text-rose-300 text-[11px] flex items-center gap-1 cursor-pointer"
                >
                  <Square size={11} /> Stop
                </button>
              )}
              <button
                type="button"
                onClick={clearConversation}
                title="Clear conversation thread"
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
              >
                <Trash2 size={14} />
              </button>
              <button
                type="button"
                aria-label="Close JARVIS panel"
                onClick={() => setOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
              >
                <X size={16} />
              </button>
            </div>
          </header>

          {/* Navigation Tabs */}
          <nav className="flex border-b border-slate-800 bg-slate-900/60 px-2 pt-1.5 gap-1 text-[11px]">
            {[
              { id: 'console', label: 'Console' },
              { id: 'approvals', label: `Approvals${approvals.length ? ` (${approvals.length})` : ''}` },
              { id: 'timeline', label: 'Timeline' },
              { id: 'alerts', label: `Alerts${proactiveAlerts.length ? ` (${proactiveAlerts.length})` : ''}` },
              { id: 'calibration', label: 'Voice & Diag' },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id as typeof tab)}
                className={`px-2.5 py-1.5 rounded-t-lg font-medium transition-colors cursor-pointer ${
                  tab === t.id
                    ? 'bg-slate-950 text-cyan-300 border-t border-x border-cyan-500/30'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>

          {/* Active Context Pill Strip */}
          {Object.keys(frontendFilters).length > 0 && (
            <div className="px-3 py-1.5 bg-cyan-950/30 border-b border-cyan-500/20 text-[10px] font-mono text-cyan-200 truncate">
              Active filters: {JSON.stringify(frontendFilters)}
            </div>
          )}

          {tab === 'console' && <JarvisAvatarPanel key={user.id} />}
          {/* Body Content */}
          <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
            {tab === 'console' && (
              <>
                {messages.length === 0 && (
                  <div className="space-y-3 py-2">
                    <p className="text-xs text-slate-400">
                      Command Financial OS using voice, double-clap, or text. Writes always preview for your confirmation first.
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {QUICK_COMMANDS.map((cmd) => (
                        <button
                          key={cmd}
                          type="button"
                          onClick={() => submitCommand(cmd, 'text')}
                          className="text-left text-[11px] px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-700/80 hover:border-cyan-500/50 text-slate-300 hover:text-white cursor-pointer"
                        >
                          {cmd}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-xl p-3 text-xs space-y-2 ${
                      m.role === 'user'
                        ? 'bg-indigo-600/25 border border-indigo-500/40 ml-8 text-white'
                        : m.role === 'system'
                        ? 'bg-amber-950/30 border border-amber-500/30 text-amber-200'
                        : 'bg-slate-900 border border-slate-800 mr-4 text-slate-200'
                    }`}
                  >
                    <p className="whitespace-pre-wrap leading-relaxed">{m.content}</p>

                    {/* Rendered Charts */}
                    {m.charts && m.charts.length > 0 && m.charts.map((c, ci) => (
                      <div key={ci} id={m.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5">
                        <p className="text-[11px] font-semibold text-cyan-300">{c.title}</p>
                        <div className="h-36 w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={c.data}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                              <XAxis dataKey="category" stroke="#64748b" tick={{ fontSize: 10 }} />
                              <YAxis stroke="#64748b" tick={{ fontSize: 10 }} />
                              <Tooltip
                                contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }}
                                formatter={(v) => formatINR(Number(v ?? 0))}
                              />
                              {(c.series || []).map((sName, si) => (
                                <Bar key={sName} dataKey={sName} fill={si === 0 ? '#64748b' : '#06b6d4'} radius={[4, 4, 0, 0]} />
                              ))}
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    ))}

                    {/* Tool Step Badges */}
                    {m.step_results && m.step_results.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {m.step_results.map((st, idx) => (
                          <span
                            key={idx}
                            className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${
                              st.status === 'SUCCEEDED'
                                ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                                : st.status === 'AWAITING_APPROVAL'
                                ? 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                                : 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                            }`}
                          >
                            {st.tool}: {st.status}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}

                {/* Inline Pending Approval CTA inside Console */}
                {approvals.length > 0 && (
                  <div className="p-3 rounded-xl bg-amber-950/25 border border-amber-500/40 space-y-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                      <ShieldCheck size={14} /> Confirmation Required ({approvals.length})
                    </div>
                    {approvals.slice(0, 2).map((ap) => (
                      <div key={ap.id} className="p-2.5 rounded-lg bg-slate-900/90 border border-slate-700 space-y-2 text-xs">
                        <div className="flex justify-between items-start gap-2">
                          <span className="font-medium text-white">{ap.summary}</span>
                          <span className="text-[10px] font-mono text-amber-400">v{ap.version}</span>
                        </div>
                        <div className="flex items-center gap-2">
                          {('amount' in ap.arguments || 'monthly_limit' in ap.arguments) && (
                            <input
                              type="number"
                              min={1}
                              placeholder="Edit ₹"
                              value={editedAmountMap[ap.id] ?? ''}
                              onChange={(e) => setEditedAmountMap((p) => ({ ...p, [ap.id]: e.target.value }))}
                              className="input py-1 px-2 text-xs w-28"
                            />
                          )}
                          <button
                            type="button"
                            disabled={decidingId === ap.id}
                            onClick={() => handleApprove(ap.id, ap.tool_name, ap.arguments)}
                            className="btn-primary py-1 px-3 text-xs"
                          >
                            <CheckCircle2 size={12} /> Confirm
                          </button>
                          <button
                            type="button"
                            disabled={decidingId === ap.id}
                            onClick={() => decideApproval(ap.id, 'REJECT')}
                            className="btn-secondary py-1 px-2.5 text-xs text-rose-300"
                          >
                            <XCircle size={12} /> Reject
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {interimTranscript && (
                  <div className="p-2 rounded-lg bg-cyan-950/40 border border-cyan-500/30 text-xs italic text-cyan-200" aria-live="polite">
                    Listening: &ldquo;{interimTranscript}&rdquo;
                  </div>
                )}
              </>
            )}

            {tab === 'approvals' && (
              <div className="space-y-2.5">
                {approvals.length === 0 ? (
                  <p className="text-xs text-slate-400 py-6 text-center">No pending mutation proposals.</p>
                ) : (
                  approvals.map((ap) => (
                    <div key={ap.id} className="p-3 rounded-xl bg-slate-900 border border-amber-500/30 space-y-2 text-xs">
                      <div className="flex justify-between">
                        <span className="font-mono text-amber-300">{ap.tool_name}</span>
                        <span className="text-[10px] text-slate-400">{ap.risk_class} · v{ap.version}</span>
                      </div>
                      <p className="text-white">{ap.summary}</p>
                      <pre className="p-2 rounded bg-slate-950 text-[10px] font-mono text-slate-400 overflow-x-auto">
                        {JSON.stringify(ap.arguments, null, 2)}
                      </pre>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleApprove(ap.id, ap.tool_name, ap.arguments)}
                          className="btn-primary py-1.5 px-3 text-xs"
                        >
                          Approve &amp; Commit
                        </button>
                        <button
                          type="button"
                          onClick={() => decideApproval(ap.id, 'REJECT')}
                          className="btn-secondary py-1.5 px-3 text-xs text-rose-300"
                        >
                          Reject
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            {tab === 'timeline' && (
              <div className="space-y-2">
                {events.length === 0 ? (
                  <p className="text-xs text-slate-400 py-6 text-center">No live execution events yet.</p>
                ) : (
                  events.slice().reverse().map((ev, i) => (
                    <div key={`${ev.run_id}-${ev.seq}-${i}`} className="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-[11px] space-y-1">
                      <div className="flex justify-between font-mono">
                        <span className="text-cyan-300 flex items-center gap-1">
                          <Terminal size={11} /> #{ev.seq} {ev.type}
                        </span>
                        <span className="text-slate-500">{ev.step_id || 'graph'}</span>
                      </div>
                      <p className="text-slate-300 truncate">{JSON.stringify(ev.payload)}</p>
                    </div>
                  ))
                )}
              </div>
            )}

            {tab === 'alerts' && (
              <div className="space-y-2.5">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-semibold text-slate-300">Proactive Intelligence Feed</span>
                  <button type="button" onClick={refreshProactive} className="btn-secondary py-1 px-2.5 text-[11px]">
                    <Bell size={11} /> Refresh
                  </button>
                </div>
                {proactiveAlerts.length === 0 ? (
                  <p className="text-xs text-slate-400 py-6 text-center">No active financial warnings or drift alerts.</p>
                ) : (
                  proactiveAlerts.map((al, idx) => (
                    <div key={idx} className="p-3 rounded-xl bg-slate-900 border border-slate-800 space-y-1 text-xs">
                      <div className="flex items-center justify-between gap-1.5 font-semibold text-amber-300">
                        <span className="flex items-center gap-1.5"><AlertTriangle size={13} /> {al.title}</span>
                        {al.quiet_hours_suppressed && (
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                            Quiet hours
                          </span>
                        )}
                      </div>
                      <p className="text-slate-300 text-[11px]">{al.message}</p>
                    </div>
                  ))
                )}
              </div>
            )}

            {tab === 'calibration' && <ClapCalibration />}
          </div>

          {/* Input Footer */}
          <form onSubmit={handleSend} className="p-3 border-t border-slate-800 bg-slate-900/80 flex items-center gap-2">
            <button
              type="button"
              onClick={runtimeState === 'LISTENING' ? stopSpeechAndMic : startPushToTalk}
              title="Push-to-talk (Ctrl+Shift+Space)"
              aria-label="Push-to-talk microphone"
              className={`p-2.5 rounded-xl border transition-colors cursor-pointer ${
                runtimeState === 'LISTENING'
                  ? 'bg-cyan-500 text-slate-950 border-cyan-400'
                  : 'bg-slate-800 text-cyan-300 border-slate-700 hover:border-cyan-500/50'
              }`}
            >
              <Mic size={16} />
            </button>
            <input
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder="Command JARVIS (Ctrl+J)..."
              aria-label="JARVIS command input"
              className="input flex-1 text-xs py-2"
            />
            <button
              type="button"
              onClick={() => setTab('calibration')}
              title="Voice & Clap Calibration"
              className="p-2 rounded-xl bg-slate-800 text-slate-300 hover:text-white border border-slate-700 cursor-pointer"
            >
              <Sliders size={14} />
            </button>
            <button type="submit" aria-label="Send command to JARVIS" className="btn-primary py-2 px-3 text-xs">
              <Send size={14} />
            </button>
          </form>
        </section>
      )}

      {/* Floating Trigger Orb */}
      <div className="flex items-center gap-2">
        {!open && approvals.length > 0 && (
          <button
            type="button"
            onClick={() => { setOpen(true); setTab('approvals'); }}
            className="px-2.5 py-1 rounded-full bg-amber-500 text-slate-950 text-[11px] font-bold shadow-lg cursor-pointer"
          >
            {approvals.length} Approval Pending
          </button>
        )}
        <JarvisOrb
          state={runtimeState}
          micLevel={micLevel}
          onClick={() => setOpen(!open)}
        />
      </div>
    </div>
  );
}
