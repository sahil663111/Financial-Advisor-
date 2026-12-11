'use client';

import { useEffect, useState, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { auth } from '@/lib/api';
import { ShieldCheck, Trash2, LogOut, RefreshCw, Monitor, CheckCircle2 } from 'lucide-react';

interface AuthSession {
  session_id: string;
  user_agent?: string;
  ip_address?: string;
  created_at: string;
  last_used_at?: string;
  expires_at: string;
  is_current: boolean;
  is_revoked: boolean;
}

export default function SecurityPage() {
  const router = useRouter();
  const [sessions, setSessions] = useState<AuthSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await auth.sessions();
      setSessions(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load active sessions');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    auth.sessions()
      .then((data) => {
        if (active) setSessions(Array.isArray(data) ? data : []);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Unable to load active sessions');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleRevoke = async (sessionId: string) => {
    setBusyId(sessionId);
    try {
      await auth.revokeSession(sessionId);
      await loadSessions();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to revoke session');
    } finally {
      setBusyId(null);
    }
  };

  const handleLogoutAll = async () => {
    setBusyId('ALL');
    try {
      await auth.logoutAll();
      router.push('/login');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to revoke all sessions');
      setBusyId(null);
    }
  };

  const activeCount = sessions.filter((s) => !s.is_revoked).length;

  return (
    <div className="p-6 md:p-8 max-w-4xl mx-auto space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <ShieldCheck size={24} className="text-emerald-400" />
            Account Security &amp; Sessions
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Review active refresh sessions, detect unusual devices, and revoke access anytime.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => void loadSessions()} disabled={loading} className="btn-secondary text-sm py-2 px-3">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
          </button>
          <button
            onClick={handleLogoutAll}
            disabled={busyId === 'ALL' || activeCount === 0}
            className="btn-secondary text-sm py-2 px-3 text-red-400 border-red-500/30 hover:bg-red-500/10"
          >
            <LogOut size={14} /> Revoke All Sessions
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="card space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">Active &amp; Recent Sessions</h2>
          <span className="badge-info text-xs">{activeCount} active</span>
        </div>

        {loading ? (
          <div className="space-y-3">
            {Array.from({ length: 3 }).map((_, idx) => (
              <div key={idx} className="skeleton h-16 rounded-xl" />
            ))}
          </div>
        ) : sessions.length === 0 ? (
          <p className="text-slate-400 text-sm py-6 text-center">No tracked sessions found.</p>
        ) : (
          <div className="space-y-3">
            {sessions.map((s) => (
              <div
                key={s.session_id}
                className={`rounded-xl border p-4 flex items-center justify-between gap-4 ${
                  s.is_revoked
                    ? 'border-slate-800 bg-slate-900/40 opacity-60'
                    : 'border-slate-700 bg-slate-800/40'
                }`}
              >
                <div className="flex items-start gap-3 min-w-0">
                  <Monitor size={18} className={s.is_revoked ? 'text-slate-600 mt-0.5' : 'text-indigo-400 mt-0.5'} />
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-medium text-white truncate max-w-md">
                        {s.user_agent || 'Web / API Client'}
                      </span>
                      {s.is_current && !s.is_revoked && (
                        <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                          <CheckCircle2 size={10} /> Current
                        </span>
                      )}
                      {s.is_revoked && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-red-500/15 text-red-400 border border-red-500/30">
                          Revoked
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-400 mt-1">
                      IP: {s.ip_address || 'unknown'} · Last active:{' '}
                      {new Date(s.last_used_at || s.created_at).toLocaleString()}
                    </p>
                  </div>
                </div>

                {!s.is_revoked && (
                  <button
                    onClick={() => void handleRevoke(s.session_id)}
                    disabled={busyId === s.session_id}
                    className="btn-secondary text-xs py-1.5 px-3 text-red-400 hover:bg-red-500/10 shrink-0"
                  >
                    <Trash2 size={13} /> {busyId === s.session_id ? 'Revoking...' : 'Revoke'}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
