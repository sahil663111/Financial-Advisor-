'use client';

import { useEffect, useState } from 'react';
import { businessOrg as orgApi, goals as goalsApi, twinApi } from '@/lib/api';
import { formatINR } from '@/lib/utils';
import {
  GitMerge, Link2, Link2Off, Play, ShieldAlert, CheckCircle2,
  XCircle, Database, Sparkles, RefreshCw, AlertTriangle
} from 'lucide-react';
import {
  ResponsiveContainer, ComposedChart, Line, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, Legend
} from 'recharts';

interface OrgSummary {
  id?: string;
  _id?: string;
  name: string;
}

interface GoalSummary {
  _id: string;
  name: string;
}

interface TwinLink {
  org_id: string;
  org_name?: string;
  is_active: boolean;
}

interface ProposalItem {
  id: string;
  title: string;
  rationale: string;
  impact_inr: number;
  status: string;
  proposal_type: string;
}

interface TwinSimulationResult {
  org_name: string;
  verdict: 'SAFE' | 'CONDITIONAL' | 'UNSAFE';
  verdict_summary: string;
  safe_withdrawal_recommended: number;
  safe_withdrawal_max: number;
  safety_buffer_required: number;
  business_min_projected_cash: number;
  business_shortage_month: number | null;
  personal_shortage_month: number | null;
  timeline: Array<{
    month_index: number;
    business_ending_cash: number;
    effective_owner_draw: number;
    personal_net_cumulative: number;
  }>;
  goal_impact?: {
    goal_name: string;
    baseline_success_probability: number;
    twin_success_probability: number;
    p50_baseline: number;
    p50_twin: number;
  } | null;
  evidence_graph: {
    nodes: Array<{ id: string; domain: string; label: string; value: number; detail?: string }>;
    edges: Array<{ from: string; to: string; relation: string }>;
    data_freshness: string;
  };
  proposals: ProposalItem[];
}

export default function FinancialTwinPage() {
  const [orgs, setOrgs] = useState<OrgSummary[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string>('');
  const [links, setLinks] = useState<TwinLink[]>([]);
  const [goals, setGoals] = useState<GoalSummary[]>([]);
  const [proposals, setProposals] = useState<ProposalItem[]>([]);
  const [simResult, setSimResult] = useState<TwinSimulationResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [error, setError] = useState('');

  // Simulator parameters
  const [withdrawal, setWithdrawal] = useState('50000');
  const [newHire, setNewHire] = useState('0');
  const [goalId, setGoalId] = useState('');
  const [revShock, setRevShock] = useState('0');
  const [delayShock, setDelayShock] = useState('0');
  const [personalShock, setPersonalShock] = useState('0');
  const [lastSimSig, setLastSimSig] = useState('');

  const currentSig = `${selectedOrgId}|${withdrawal}|${newHire}|${goalId}|${revShock}|${delayShock}|${personalShock}`;
  const isDirty = Boolean(simResult && lastSimSig && lastSimSig !== currentSig);

  const loadContext = async () => {
    setLoading(true);
    setError('');
    try {
      const [orgRes, linkRes, goalRes, propRes] = await Promise.all([
        orgApi.listOrganizations().catch(() => []),
        twinApi.listLinks().catch(() => []),
        goalsApi.list().catch(() => []),
        twinApi.listProposals().catch(() => []),
      ]);
      const orgList = Array.isArray(orgRes) ? (orgRes as OrgSummary[]) : [];
      const linkList = Array.isArray(linkRes) ? (linkRes as TwinLink[]) : [];
      const goalList = Array.isArray(goalRes) ? (goalRes as GoalSummary[]) : [];
      const propList = Array.isArray(propRes) ? (propRes as ProposalItem[]) : [];

      setOrgs(orgList);
      setLinks(linkList);
      setGoals(goalList);
      setProposals(propList);

      if (orgList.length > 0 && !selectedOrgId) {
        setSelectedOrgId(orgList[0].id || orgList[0]._id || '');
      }
      if (goalList.length > 0 && !goalId) {
        setGoalId(goalList[0]._id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load Financial Twin context');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      orgApi.listOrganizations().catch(() => []),
      twinApi.listLinks().catch(() => []),
      goalsApi.list().catch(() => []),
      twinApi.listProposals().catch(() => []),
    ])
      .then(([orgRes, linkRes, goalRes, propRes]) => {
        if (!active) return;
        const orgList = Array.isArray(orgRes) ? (orgRes as OrgSummary[]) : [];
        const linkList = Array.isArray(linkRes) ? (linkRes as TwinLink[]) : [];
        const goalList = Array.isArray(goalRes) ? (goalRes as GoalSummary[]) : [];
        const propList = Array.isArray(propRes) ? (propRes as ProposalItem[]) : [];

        setOrgs(orgList);
        setLinks(linkList);
        setGoals(goalList);
        setProposals(propList);
        const initOrg = orgList.length > 0 ? (orgList[0].id || orgList[0]._id || '') : '';
        const initGoal = goalList.length > 0 ? goalList[0]._id : '';
        if (initOrg) setSelectedOrgId(initOrg);
        if (initGoal) setGoalId(initGoal);
        const isLinked = Boolean(initOrg && linkList.some((l) => l.org_id === initOrg && l.is_active));
        if (isLinked) {
          twinApi.simulate({
            org_id: initOrg,
            proposed_owner_withdrawal_monthly: 50000,
            proposed_new_hire_monthly: 0,
            personal_goal_id: initGoal || undefined,
            revenue_shock_pct: 0,
            invoice_delay_extra_days: 0,
            personal_expense_shock_monthly: 0,
            horizon_months: 6,
            create_proposals: false,
          }).then((res) => {
            if (!active) return;
            setSimResult(res as TwinSimulationResult);
            setLastSimSig(`${initOrg}|50000|0|${initGoal}|0|0|0`);
          }).catch(() => {});
        }
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Failed to load Financial Twin context');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const activeLink = links.find((l) => l.org_id === selectedOrgId && l.is_active);

  const handleToggleLink = async () => {
    if (!selectedOrgId) return;
    setError('');
    try {
      if (activeLink) {
        await twinApi.revokeLink(selectedOrgId);
      } else {
        await twinApi.upsertLink({
          org_id: selectedOrgId,
          allow_personal_to_business_reads: true,
          allow_business_to_personal_reads: true,
        });
      }
      const updated = await twinApi.listLinks();
      setLinks(Array.isArray(updated) ? (updated as TwinLink[]) : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to update permissioned Twin link');
    }
  };

  const handleSimulate = async () => {
    if (!selectedOrgId) return;
    setSimulating(true);
    setError('');
    try {
      const res = (await twinApi.simulate({
        org_id: selectedOrgId,
        proposed_owner_withdrawal_monthly: parseFloat(withdrawal) || 0,
        proposed_new_hire_monthly: parseFloat(newHire) || 0,
        personal_goal_id: goalId || undefined,
        revenue_shock_pct: parseFloat(revShock) || 0,
        invoice_delay_extra_days: parseInt(delayShock, 10) || 0,
        personal_expense_shock_monthly: parseFloat(personalShock) || 0,
        horizon_months: 6,
        create_proposals: true,
      })) as TwinSimulationResult;
      setSimResult(res);
      setLastSimSig(`${selectedOrgId}|${withdrawal}|${newHire}|${goalId}|${revShock}|${delayShock}|${personalShock}`);
      const updatedProps = await twinApi.listProposals(selectedOrgId);
      setProposals(Array.isArray(updatedProps) ? (updatedProps as ProposalItem[]) : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Simulation failed');
    } finally {
      setSimulating(false);
    }
  };

  const handleProposalDecision = async (id: string, decision: 'APPROVE' | 'REJECT') => {
    try {
      await twinApi.decideProposal(id, { decision });
      setProposals((prev) =>
        prev.map((p) => (p.id === id ? { ...p, status: decision === 'APPROVE' ? 'APPROVED' : 'REJECTED' } : p))
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to update proposal');
    }
  };

  const verdictBadge =
    simResult?.verdict === 'SAFE'
      ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
      : simResult?.verdict === 'CONDITIONAL'
      ? 'bg-amber-500/15 text-amber-400 border-amber-500/30'
      : 'bg-red-500/15 text-red-400 border-red-500/30';

  return (
    <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <GitMerge size={24} className="text-indigo-400" />
            Personal–Business Financial Twin
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Simulate owner withdrawals, new hires, and personal goals together — keeping both sets of books strictly separate.
          </p>
        </div>
        <button onClick={() => void loadContext()} disabled={loading} className="btn-secondary text-sm py-2 px-3">
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300 flex items-center gap-2">
          <AlertTriangle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* Permissioned Organization Link */}
      <div className="card">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Link2 size={16} className="text-indigo-400" />
              Permissioned Twin Connection
            </h2>
            <p className="text-xs text-slate-400">
              Select an authorized business organization to link with your personal profile for read-only cross-domain simulation.
            </p>
          </div>
          <div className="flex items-center gap-3 flex-wrap">
            {orgs.length > 0 ? (
              <>
                <select
                  value={selectedOrgId}
                  onChange={(e) => {
                    setSelectedOrgId(e.target.value);
                    setSimResult(null);
                  }}
                  className="input text-sm py-2"
                >
                  {orgs.map((o) => {
                    const oid = o.id || o._id || '';
                    return (
                      <option key={oid} value={oid}>
                        {o.name}
                      </option>
                    );
                  })}
                </select>
                <button
                  onClick={() => void handleToggleLink()}
                  className={activeLink ? 'btn-secondary text-sm text-amber-300 border-amber-500/30' : 'btn-primary text-sm'}
                >
                  {activeLink ? (
                    <>
                      <Link2Off size={14} /> Revoke Link
                    </>
                  ) : (
                    <>
                      <Link2 size={14} /> Authorize Twin Link
                    </>
                  )}
                </button>
              </>
            ) : (
              <a href="/business/profile" className="btn-primary text-sm">
                Create / Join Business Organization
              </a>
            )}
          </div>
        </div>
      </div>

      {/* Simulator Controls */}
      <div className="card space-y-5">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Sparkles size={16} className="text-indigo-400" />
            Decision &amp; Shock Simulator
          </h2>
          <span className="text-xs text-slate-400">
            Example: &ldquo;Can I withdraw ₹50,000/mo &amp; hire at ₹40,000/mo without risking payroll or my house goal?&rdquo;
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="input-label">Owner Withdrawal (₹/month)</label>
            <input type="number" className="input" value={withdrawal} onChange={(e) => setWithdrawal(e.target.value)} />
          </div>
          <div>
            <label className="input-label">New Hire Cost (₹/month)</label>
            <input type="number" className="input" value={newHire} onChange={(e) => setNewHire(e.target.value)} />
          </div>
          <div>
            <label className="input-label">Linked Personal Goal</label>
            <select className="input" value={goalId} onChange={(e) => setGoalId(e.target.value)}>
              <option value="">Auto-select nearest goal</option>
              {goals.map((g) => (
                <option key={g._id} value={g._id}>
                  {g.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="input-label">Business Revenue Shock (%)</label>
            <input type="number" className="input" value={revShock} onChange={(e) => setRevShock(e.target.value)} />
          </div>
          <div>
            <label className="input-label">Customer Invoice Delay (+days)</label>
            <input type="number" className="input" value={delayShock} onChange={(e) => setDelayShock(e.target.value)} />
          </div>
          <div>
            <label className="input-label">Personal Expense Shock (₹/mo)</label>
            <input type="number" className="input" value={personalShock} onChange={(e) => setPersonalShock(e.target.value)} />
          </div>
        </div>

        <div className="flex items-center justify-between flex-wrap gap-3">
          {isDirty ? (
            <span className="text-xs text-amber-300">
              Parameters updated — click Run Financial Twin Simulation to refresh results.
            </span>
          ) : (
            <span className="text-xs text-slate-500">
              Adjust any parameter above and run to compare scenarios.
            </span>
          )}
          <button
            onClick={() => void handleSimulate()}
            disabled={!activeLink || simulating}
            className="btn-primary flex items-center gap-2 disabled:opacity-50"
          >
            {simulating ? <RefreshCw size={14} className="animate-spin" /> : <Play size={14} />}
            {simulating ? 'Simulating Twin...' : 'Run Financial Twin Simulation'}
          </button>
        </div>
      </div>

      {/* Results */}
      {simResult && (
        <div className="space-y-6">
          {/* Verdict + Key Limits */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="card md:col-span-2 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs uppercase tracking-wider text-slate-400">Twin Verdict</span>
                <span className={`badge border text-xs font-semibold ${verdictBadge}`}>{simResult.verdict}</span>
              </div>
              <p className="text-sm text-slate-200 leading-relaxed">{simResult.verdict_summary}</p>
            </div>
            <div className="card">
              <p className="text-xs text-slate-400">Recommended Safe Draw</p>
              <p className="text-2xl font-bold text-emerald-400 mt-1">
                {formatINR(simResult.safe_withdrawal_recommended, true)}/mo
              </p>
              <p className="text-xs text-slate-500 mt-1">
                Hard cap: {formatINR(simResult.safe_withdrawal_max, true)}/mo
              </p>
            </div>
            <div className="card">
              <p className="text-xs text-slate-400">Required Business Buffer</p>
              <p className="text-2xl font-bold text-white mt-1">
                {formatINR(simResult.safety_buffer_required, true)}
              </p>
              <p className="text-xs text-slate-500 mt-1">
                Min projected cash: {formatINR(simResult.business_min_projected_cash, true)}
              </p>
            </div>
          </div>

          {/* Trajectory + Goal Impact */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="card lg:col-span-2">
              <h3 className="text-sm font-semibold text-white mb-4">6-Month Linked Cash Trajectory</h3>
              <ResponsiveContainer width="100%" height={260}>
                <ComposedChart data={simResult.timeline}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgb(51,65,85)" />
                  <XAxis dataKey="month_index" tickFormatter={(v) => `M${v}`} tick={{ fontSize: 11, fill: '#94a3b8' }} />
                  <YAxis yAxisId="biz" tickFormatter={(v) => formatINR(Number(v), true)} tick={{ fontSize: 11, fill: '#94a3b8' }} width={72} />
                  <YAxis yAxisId="personal" orientation="right" tickFormatter={(v) => formatINR(Number(v), true)} tick={{ fontSize: 11, fill: '#10b981' }} width={68} />
                  <Tooltip
                    contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 12 }}
                    formatter={(v) => formatINR(Number(v ?? 0))}
                  />
                  <Legend />
                  <Line yAxisId="biz" type="monotone" dataKey="business_ending_cash" name="Business Cash (L)" stroke="#6366f1" strokeWidth={2} />
                  <Line yAxisId="personal" type="monotone" dataKey="personal_net_cumulative" name="Personal Net (R)" stroke="#10b981" strokeWidth={2} />
                  <Bar yAxisId="personal" dataKey="effective_owner_draw" name="Owner Draw (R)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            <div className="card space-y-4">
              <h3 className="text-sm font-semibold text-white">Personal Goal Co-Feasibility</h3>
              {simResult.goal_impact ? (
                <div className="space-y-3">
                  <p className="text-sm font-medium text-indigo-300">{simResult.goal_impact.goal_name}</p>
                  <div className="rounded-xl bg-slate-800/60 p-3 flex justify-between items-center">
                    <span className="text-xs text-slate-400">Baseline Success Prob.</span>
                    <span className="text-sm font-bold text-white">
                      {simResult.goal_impact.baseline_success_probability}%
                    </span>
                  </div>
                  <div className="rounded-xl bg-slate-800/60 p-3 flex justify-between items-center">
                    <span className="text-xs text-slate-400">With Safe Twin Draw</span>
                    <span className="text-sm font-bold text-emerald-400">
                      {simResult.goal_impact.twin_success_probability}%
                    </span>
                  </div>
                  <p className="text-xs text-slate-500">
                    Median projected corpus improves from {formatINR(simResult.goal_impact.p50_baseline, true)} to{' '}
                    {formatINR(simResult.goal_impact.p50_twin, true)}.
                  </p>
                </div>
              ) : (
                <p className="text-xs text-slate-500 py-6">
                  Create an active personal goal to evaluate joint business-to-personal goal impact.
                </p>
              )}
            </div>
          </div>

          {/* Evidence Graph */}
          <div className="card space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Database size={16} className="text-indigo-400" />
                Financial Evidence Graph
              </h3>
              <span className="text-xs text-slate-500">
                Freshness: {new Date(simResult.evidence_graph.data_freshness).toLocaleString()}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {simResult.evidence_graph.nodes.map((n) => (
                <div key={n.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                  <span className="text-[10px] uppercase tracking-wider text-indigo-400 font-semibold">{n.domain}</span>
                  <p className="text-xs text-slate-300 mt-1">{n.label}</p>
                  <p className="text-base font-bold text-white mt-1 font-mono">{formatINR(n.value, true)}</p>
                  {n.detail && <p className="text-[11px] text-slate-500 mt-1">{n.detail}</p>}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Controlled Action Proposals */}
      <div className="card space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <ShieldAlert size={16} className="text-amber-400" />
            Controlled Action Proposals (Approval Required)
          </h2>
          <span className="text-xs text-slate-400">No financial action executes without your explicit approval</span>
        </div>

        {proposals.length === 0 ? (
          <p className="text-sm text-slate-500 py-4">Run a Financial Twin simulation to generate actionable proposals.</p>
        ) : (
          <div className="space-y-3">
            {proposals.map((p) => (
              <div key={p.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 flex items-center justify-between gap-4 flex-wrap">
                <div className="space-y-1 max-w-2xl">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-white">{p.title}</span>
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded-full border ${
                        p.status === 'APPROVED'
                          ? 'text-emerald-400 border-emerald-500/30 bg-emerald-500/10'
                          : p.status === 'REJECTED'
                          ? 'text-red-400 border-red-500/30 bg-red-500/10'
                          : 'text-amber-400 border-amber-500/30 bg-amber-500/10'
                      }`}
                    >
                      {p.status}
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">{p.rationale}</p>
                </div>

                {p.status === 'PENDING_APPROVAL' && (
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => void handleProposalDecision(p.id, 'APPROVE')}
                      className="btn-primary text-xs py-1.5 px-3 flex items-center gap-1"
                    >
                      <CheckCircle2 size={13} /> Approve
                    </button>
                    <button
                      onClick={() => void handleProposalDecision(p.id, 'REJECT')}
                      className="btn-secondary text-xs py-1.5 px-3 text-red-400 flex items-center gap-1"
                    >
                      <XCircle size={13} /> Reject
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
