'use client';

import { useCallback, useEffect, useState } from 'react';
import { simulations as simApi } from '@/lib/api';
import { formatINR } from '@/lib/utils';
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, ReferenceLine, Legend
} from 'recharts';
import {
  Activity, Flame, ShieldAlert, Play, Save, Trash2,
  Plus, RotateCcw, Sparkles, CheckCircle2, AlertTriangle
} from 'lucide-react';

interface ShockItem {
  year_offset: number;
  type: 'MARKET_CRASH' | 'JOB_LOSS' | 'LUMP_EXPENSE' | 'WINDFALL';
  magnitude_pct?: number;
  duration_months?: number;
  amount?: number;
  label: string;
}

const SHOCK_PRESETS: { label: string; shock: ShockItem }[] = [
  {
    label: '📉 -35% Market Crash (Y1)',
    shock: { year_offset: 1, type: 'MARKET_CRASH', magnitude_pct: 35, label: 'Year 1 Bear Market (-35%)' },
  },
  {
    label: '💼 6-Month Job Loss (Y2)',
    shock: { year_offset: 2, type: 'JOB_LOSS', duration_months: 6, label: '6-Month Career Pause' },
  },
  {
    label: '🏥 ₹10L Medical Emergency (Y3)',
    shock: { year_offset: 3, type: 'LUMP_EXPENSE', amount: 1_000_000, label: '₹10L Medical Emergency' },
  },
  {
    label: '🏠 ₹25L Home Down Payment (Y4)',
    shock: { year_offset: 4, type: 'LUMP_EXPENSE', amount: 2_500_000, label: '₹25L Home Down Payment' },
  },
  {
    label: '🚀 ₹15L Bonus / ESOP Windfall (Y2)',
    shock: { year_offset: 2, type: 'WINDFALL', amount: 1_500_000, label: '₹15L Liquidity Windfall' },
  },
];

interface SimulationParams {
  current_age: number;
  retirement_age: number;
  life_expectancy: number;
  current_corpus: number;
  monthly_income: number;
  monthly_expenses: number;
  monthly_sip: number;
  annual_sip_stepup_pct: number;
  inflation_rate_pct: number;
  risk_preference: 'CONSERVATIVE' | 'MODERATE' | 'AGGRESSIVE';
  use_age_glide_path: boolean;
  custom_equity_pct: number;
  num_simulations: number;
  shocks: ShockItem[];
}

interface FireMilestones {
  safe_withdrawal_rate_pct: number;
  corpus_multiplier: number;
  lean_fire_target: number;
  regular_fire_target: number;
  fat_fire_target: number;
  coast_fire_target: number;
  coast_fire_achieved: boolean;
  current_fire_progress_pct: number;
  projected_fire_age: number | null;
}

interface SimulationResult {
  success_probability_pct: number;
  survived_paths: number;
  simulations_run: number;
  verdict: string;
  median_ruin_age?: number | null;
  corpus_at_retirement_real: { p10: number; p50: number; p90: number };
  fire_milestones: FireMilestones;
  protection_audit: {
    recommended_term_cover: number;
    recommended_health_cover: number;
    wealth_to_monthly_burn_months: number;
  };
  fan_chart: Array<{ age: number; p10: number; p50: number; p90: number }>;
}

interface SavedScenario {
  id: string;
  name: string;
  params: SimulationParams;
  summary: {
    success_probability_pct: number;
    p10_retirement: number;
    p50_retirement: number;
    projected_fire_age: number | null;
    shocks_count: number;
  };
}

interface BaselineResponse {
  baseline_params: Omit<SimulationParams, 'shocks'>;
  data_status?: {
    is_complete: boolean;
    missing_profile_fields: string[];
    assumptions_applied: string[];
  };
  simulation: SimulationResult;
  saved_scenarios?: SavedScenario[];
}

export default function SimulationsPage() {
  const [params, setParams] = useState<SimulationParams>({
    current_age: 32,
    retirement_age: 52,
    life_expectancy: 85,
    current_corpus: 0,
    monthly_income: 0,
    monthly_expenses: 0,
    monthly_sip: 0,
    annual_sip_stepup_pct: 8,
    inflation_rate_pct: 6,
    risk_preference: 'MODERATE',
    use_age_glide_path: true,
    custom_equity_pct: 65,
    num_simulations: 600,
    shocks: [] as ShockItem[],
  });

  const [sim, setSim] = useState<SimulationResult | null>(null);
  const [dataStatus, setDataStatus] = useState<{
    is_complete: boolean;
    missing_profile_fields: string[];
    assumptions_applied: string[];
  } | null>(null);
  const [savedScenarios, setSavedScenarios] = useState<SavedScenario[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [scenarioName, setScenarioName] = useState('');
  const [saving, setSaving] = useState(false);

  const loadBaseline = useCallback(async () => {
    setLoading(true);
    try {
      const res = (await simApi.baseline()) as unknown as BaselineResponse;
      setParams({ ...res.baseline_params, shocks: [] });
      setDataStatus(res.data_status || null);
      setSim(res.simulation);
      setSavedScenarios(res.saved_scenarios || []);
    } catch {}
    setLoading(false);
  }, []);

  useEffect(() => {
    let active = true;
    (simApi.baseline() as Promise<unknown>)
      .then((raw) => {
        if (!active) return;
        const res = raw as BaselineResponse;
        setParams({ ...res.baseline_params, shocks: [] });
        setDataStatus(res.data_status || null);
        setSim(res.simulation);
        setSavedScenarios(res.saved_scenarios || []);
        setLoading(false);
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const executeRun = async (nextParams = params) => {
    setRunning(true);
    try {
      const res = (await simApi.run(nextParams as unknown as Parameters<typeof simApi.run>[0])) as unknown as SimulationResult;
      setSim(res);
    } finally {
      setRunning(false);
    }
  };

  const addShock = (shock: ShockItem) => {
    const next = { ...params, shocks: [...(params.shocks || []), shock] };
    setParams(next);
    executeRun(next);
  };

  const removeShock = (idx: number) => {
    const next = {
      ...params,
      shocks: (params.shocks || []).filter((_: ShockItem, i: number) => i !== idx),
    };
    setParams(next);
    executeRun(next);
  };

  const handleSaveScenario = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scenarioName.trim() || saving) return;
    setSaving(true);
    try {
      const saved = (await simApi.saveScenario(
        scenarioName.trim(),
        params as unknown as Parameters<typeof simApi.saveScenario>[1],
      )) as unknown as SavedScenario;
      setSavedScenarios((prev) => [saved, ...prev]);
      setScenarioName('');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteScenario = async (id: string) => {
    await simApi.deleteScenario(id);
    setSavedScenarios((prev) => prev.filter((s) => s.id !== id));
  };

  if (loading || !sim) {
    return (
      <div className="p-6 md:p-8 max-w-7xl mx-auto space-y-4">
        <div className="skeleton h-10 w-72 rounded-xl" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => <div key={i} className="skeleton h-28 rounded-2xl" />)}
        </div>
        <div className="skeleton h-96 rounded-2xl" />
      </div>
    );
  }

  const prob = sim.success_probability_pct ?? 0;
  const probColor = prob >= 90 ? 'text-emerald-400' : prob >= 75 ? 'text-amber-400' : 'text-rose-400';
  const fire = sim.fire_milestones;

  return (
    <div className="p-6 md:p-8 space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Activity size={22} className="text-indigo-400" />
            <h1 className="text-2xl font-bold text-white">Monte Carlo FIRE &amp; Stress Lab</h1>
          </div>
          <p className="text-slate-400 text-sm mt-1">
            Simulate {params.num_simulations} randomized market futures in today&apos;s purchasing power, test Black-Swan shocks, and track your FIRE tiers
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button onClick={loadBaseline} className="btn-secondary text-xs py-2 px-3">
            <RotateCcw size={13} /> Reset to My Live Data
          </button>
          <button onClick={() => executeRun(params)} disabled={running} className="btn-primary text-xs py-2 px-4">
            <Play size={13} /> {running ? 'Simulating...' : 'Run Simulation'}
          </button>
        </div>
      </div>

      {/* Data Completeness / Explicit Assumptions Banner */}
      {dataStatus && (!dataStatus.is_complete || dataStatus.assumptions_applied.length > 0) && (
        <div className="card border border-amber-500/30 bg-amber-950/20 space-y-1.5 py-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
            <AlertTriangle size={15} /> Real Financial Data Incomplete — Missing Fields Default to ₹0
          </div>
          {dataStatus.missing_profile_fields.length > 0 && (
            <p className="text-xs text-slate-300">
              Missing records: <span className="font-mono text-amber-200">{dataStatus.missing_profile_fields.join(', ')}</span>.
              Add entries under Income, Expenses, Investments, or Profile/Retirement Plan for personalized accuracy.
            </p>
          )}
          {dataStatus.assumptions_applied.length > 0 && (
            <ul className="list-disc pl-4 text-[11px] text-slate-400 space-y-0.5">
              {dataStatus.assumptions_applied.map((a, i) => <li key={i}>{a}</li>)}
            </ul>
          )}
        </div>
      )}

      {/* Verdict Banner */}
      <div className={`card border flex items-center gap-3 py-3.5 ${
        prob >= 90
          ? 'border-emerald-500/30 bg-emerald-950/20'
          : prob >= 75
          ? 'border-amber-500/30 bg-amber-950/20'
          : 'border-rose-500/30 bg-rose-950/20'
      }`}>
        {prob >= 80 ? (
          <CheckCircle2 size={20} className="text-emerald-400 shrink-0" />
        ) : (
          <AlertTriangle size={20} className="text-amber-400 shrink-0" />
        )}
        <div className="text-sm text-slate-200 flex-1">
          <span className="font-semibold">Verdict:</span> {sim.verdict}
          {sim.median_ruin_age && (
            <span className="text-rose-300 ml-2">(Depleted paths fail around median age {sim.median_ruin_age})</span>
          )}
        </div>
      </div>

      {/* Top KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="metric-card">
          <p className="metric-label">Plan Survival Probability</p>
          <p className={`metric-value ${probColor}`}>{prob}%</p>
          <p className="text-xs text-slate-400">{sim.survived_paths} / {sim.simulations_run} paths funded to age {params.life_expectancy}</p>
        </div>

        <div className="metric-card">
          <p className="metric-label">Median Retirement Corpus (P50)</p>
          <p className="metric-value text-white" data-sensitive="true">{formatINR(sim.corpus_at_retirement_real.p50, true)}</p>
          <p className="text-xs text-slate-400">Real ₹ at age {params.retirement_age}</p>
        </div>

        <div className="metric-card">
          <p className="metric-label">Bear-Case Floor (P10)</p>
          <p className="metric-value text-amber-400" data-sensitive="true">{formatINR(sim.corpus_at_retirement_real.p10, true)}</p>
          <p className="text-xs text-slate-400">Worst-10% sequence outcome</p>
        </div>

        <div className="metric-card">
          <p className="metric-label">Projected Regular FIRE Age</p>
          <p className="metric-value text-indigo-400">
            {fire.projected_fire_age ? `Age ${fire.projected_fire_age}` : 'Age 85+'}
          </p>
          <p className="text-xs text-slate-400">{fire.current_fire_progress_pct}% of {formatINR(fire.regular_fire_target, true)} funded</p>
        </div>
      </div>

      {/* Main Grid: Controls + Fan Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Controls & Shocks Panel */}
        <div className="card space-y-5">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Flame size={16} className="text-amber-400" /> Simulation Controls
          </h2>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="input-label">Current Age</label>
              <input
                type="number" min={18} max={75}
                className="input text-sm"
                value={params.current_age}
                onChange={(e) => setParams({ ...params, current_age: Number(e.target.value) })}
              />
            </div>
            <div>
              <label className="input-label">Target FIRE Age</label>
              <input
                type="number" min={25} max={78}
                className="input text-sm"
                value={params.retirement_age}
                onChange={(e) => setParams({ ...params, retirement_age: Number(e.target.value) })}
              />
            </div>
            <div>
              <label className="input-label">Current Corpus (₹)</label>
              <input
                type="number" min={0} step={50000}
                className="input text-sm"
                value={params.current_corpus}
                onChange={(e) => setParams({ ...params, current_corpus: Number(e.target.value) })}
              />
            </div>
            <div>
              <label className="input-label">Monthly Expenses (₹)</label>
              <input
                type="number" min={0} step={1000}
                className="input text-sm"
                value={params.monthly_expenses}
                onChange={(e) => setParams({ ...params, monthly_expenses: Number(e.target.value) })}
              />
            </div>
            <div>
              <label className="input-label">Monthly SIP (₹)</label>
              <input
                type="number" min={0} step={2500}
                className="input text-sm"
                value={params.monthly_sip}
                onChange={(e) => setParams({ ...params, monthly_sip: Number(e.target.value) })}
              />
            </div>
            <div>
              <label className="input-label">Annual Step-Up (%)</label>
              <input
                type="number" min={0} max={30} step={1}
                className="input text-sm"
                value={params.annual_sip_stepup_pct}
                onChange={(e) => setParams({ ...params, annual_sip_stepup_pct: Number(e.target.value) })}
              />
            </div>
          </div>

          <div className="flex items-center justify-between p-3 rounded-xl bg-slate-800/60 border border-slate-700/70">
            <div>
              <p className="text-xs font-medium text-white">Age-Based Glide Path Volatility</p>
              <p className="text-[11px] text-slate-400">Automatically lowers equity risk as age rises</p>
            </div>
            <input
              type="checkbox"
              checked={params.use_age_glide_path}
              onChange={(e) => setParams({ ...params, use_age_glide_path: e.target.checked })}
              className="w-4 h-4 accent-indigo-500"
            />
          </div>

          <div className="space-y-2.5 pt-2 border-t border-slate-800">
            <p className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
              <ShieldAlert size={14} className="text-rose-400" /> Inject Black-Swan / Life Shocks
            </p>
            <div className="flex flex-wrap gap-1.5">
              {SHOCK_PRESETS.map((p) => (
                <button
                  key={p.label}
                  onClick={() => addShock(p.shock)}
                  className="text-[11px] px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition-colors cursor-pointer"
                >
                  <Plus size={10} className="inline mr-1" />
                  {p.label}
                </button>
              ))}
            </div>

            {params.shocks.length > 0 && (
              <div className="space-y-1.5 pt-2">
                <p className="text-[11px] text-slate-400">Active Stress Shocks ({params.shocks.length}):</p>
                {params.shocks.map((s: ShockItem, idx: number) => (
                  <div key={idx} className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-rose-950/30 border border-rose-500/30 text-xs">
                    <span className="text-rose-200 truncate">{s.label || s.type} (Y{s.year_offset})</span>
                    <button onClick={() => removeShock(idx)} className="text-rose-400 hover:text-rose-300 ml-2">
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <button onClick={() => executeRun(params)} disabled={running} className="btn-primary w-full">
            <Sparkles size={14} /> {running ? 'Running Paths...' : 'Recalculate Fan Chart'}
          </button>
        </div>

        {/* Fan Chart + FIRE Milestones */}
        <div className="lg:col-span-2 space-y-6">
          <div className="card space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <h2 className="text-base font-semibold text-white">Probability Cone (Real ₹ Purchasing Power)</h2>
                <p className="text-xs text-slate-400">90th percentile Bull vs 50th Median vs 10th percentile Bear Case</p>
              </div>
              <span className="text-xs px-2.5 py-1 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                {params.num_simulations} Monte Carlo Runs
              </span>
            </div>

            <div className="h-[340px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={sim.fan_chart} margin={{ top: 10, right: 16, left: 8, bottom: 0 }}>
                  <defs>
                    <linearGradient id="bullGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="medGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366f1" stopOpacity={0.42} />
                      <stop offset="95%" stopColor="#6366f1" stopOpacity={0.05} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="age" stroke="#64748b" tick={{ fontSize: 11 }} tickFormatter={(v) => `Age ${v}`} />
                  <YAxis
                    stroke="#64748b"
                    tick={{ fontSize: 11 }}
                    tickFormatter={(v) => v >= 1e7 ? `₹${(v / 1e7).toFixed(1)}Cr` : `₹${(v / 1e5).toFixed(0)}L`}
                  />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: 12, fontSize: 12 }}
                    formatter={(val, name) => [formatINR(Number(val ?? 0)), String(name ?? '')]}
                    labelFormatter={(age) => `Age ${age}`}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <ReferenceLine
                    x={params.retirement_age}
                    stroke="#f59e0b"
                    strokeDasharray="4 4"
                    label={{ value: 'FIRE Age', fill: '#f59e0b', fontSize: 11 }}
                  />
                  <ReferenceLine
                    y={fire.regular_fire_target}
                    stroke="#22d3ee"
                    strokeDasharray="3 3"
                    label={{ value: 'Regular FIRE', fill: '#22d3ee', fontSize: 10 }}
                  />
                  <Area type="monotone" dataKey="p90" name="P90 Bull" stroke="#10b981" fill="url(#bullGrad)" strokeWidth={1.5} />
                  <Area type="monotone" dataKey="p50" name="P50 Median" stroke="#6366f1" fill="url(#medGrad)" strokeWidth={2.5} />
                  <Area type="monotone" dataKey="p10" name="P10 Bear" stroke="#f43f5e" fill="none" strokeWidth={2} strokeDasharray="4 2" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* 4 FIRE Milestones + Protection Audit */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="card space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Indian FIRE Milestones ({fire.safe_withdrawal_rate_pct}% SWR)</h3>
                <span className="text-xs text-slate-400">{fire.corpus_multiplier}x annual spend</span>
              </div>
              <div className="space-y-2.5 text-sm">
                <div className="flex justify-between items-center p-2.5 rounded-xl bg-slate-800/50">
                  <span className="text-slate-300">Lean FIRE (70% essential spend)</span>
                  <span className="font-semibold text-cyan-400" data-sensitive="true">{formatINR(fire.lean_fire_target, true)}</span>
                </div>
                <div className="flex justify-between items-center p-2.5 rounded-xl bg-slate-800/50 border border-indigo-500/30">
                  <span className="text-white font-medium">Regular FIRE (Full lifestyle)</span>
                  <span className="font-bold text-indigo-400" data-sensitive="true">{formatINR(fire.regular_fire_target, true)}</span>
                </div>
                <div className="flex justify-between items-center p-2.5 rounded-xl bg-slate-800/50">
                  <span className="text-slate-300">Fat FIRE (145% luxury cushion)</span>
                  <span className="font-semibold text-emerald-400" data-sensitive="true">{formatINR(fire.fat_fire_target, true)}</span>
                </div>
                <div className="flex justify-between items-center p-2.5 rounded-xl bg-slate-800/50">
                  <span className="text-slate-300">
                    Coast FIRE Today
                    {fire.coast_fire_achieved && (
                      <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-400">ACHIEVED</span>
                    )}
                  </span>
                  <span className="font-semibold text-amber-400" data-sensitive="true">{formatINR(fire.coast_fire_target, true)}</span>
                </div>
              </div>
            </div>

            <div className="card space-y-3">
              <h3 className="text-sm font-semibold text-white">Human Life Value &amp; Shock Buffer</h3>
              <p className="text-xs text-slate-400">
                Insurance &amp; liquidity benchmarks so emergencies don&apos;t force selling equity in a downturn
              </p>
              <div className="space-y-2.5 text-sm">
                <div className="flex justify-between items-center p-2.5 rounded-xl bg-slate-800/50">
                  <span className="text-slate-300">Recommended Term Life Cover</span>
                  <span className="font-semibold text-white" data-sensitive="true">
                    {formatINR(sim.protection_audit.recommended_term_cover, true)}
                  </span>
                </div>
                <div className="flex justify-between items-center p-2.5 rounded-xl bg-slate-800/50">
                  <span className="text-slate-300">Recommended Health Cover</span>
                  <span className="font-semibold text-white" data-sensitive="true">
                    {formatINR(sim.protection_audit.recommended_health_cover, true)}
                  </span>
                </div>
                <div className="flex justify-between items-center p-2.5 rounded-xl bg-slate-800/50">
                  <span className="text-slate-300">Total Corpus Burn Runway</span>
                  <span className="font-semibold text-emerald-400">
                    {sim.protection_audit.wealth_to_monthly_burn_months} months
                  </span>
                </div>
              </div>

              {/* Save Scenario Form */}
              <form onSubmit={handleSaveScenario} className="flex gap-2 pt-2">
                <input
                  type="text"
                  className="input text-xs flex-1"
                  placeholder="Save scenario (e.g. Crash + 10% Step-Up)"
                  value={scenarioName}
                  onChange={(e) => setScenarioName(e.target.value)}
                />
                <button type="submit" disabled={saving || !scenarioName.trim()} className="btn-primary text-xs py-2 px-3">
                  <Save size={13} /> Save
                </button>
              </form>
            </div>
          </div>
        </div>
      </div>

      {/* Saved Scenarios Comparison Table */}
      <div className="card space-y-3">
        <h2 className="text-base font-semibold text-white">Saved Stress Scenarios Comparison</h2>
        {savedScenarios.length === 0 ? (
          <p className="text-xs text-slate-400 py-4">
            Inject shocks or adjust SIP step-ups above and click <strong>Save</strong> to compare multiple futures side-by-side.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-slate-800 text-xs text-slate-400">
                  <th className="py-2 pr-4">Scenario</th>
                  <th className="py-2 pr-4">Survival %</th>
                  <th className="py-2 pr-4">Median Retire (P50)</th>
                  <th className="py-2 pr-4">Bear Floor (P10)</th>
                  <th className="py-2 pr-4">FIRE Age</th>
                  <th className="py-2 pr-4">Shocks</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {savedScenarios.map((sc) => (
                  <tr key={sc.id} className="hover:bg-slate-800/30">
                    <td className="py-2.5 pr-4 font-medium text-white">{sc.name}</td>
                    <td className="py-2.5 pr-4 font-semibold text-emerald-400">{sc.summary.success_probability_pct}%</td>
                    <td className="py-2.5 pr-4 text-slate-200">{formatINR(sc.summary.p50_retirement, true)}</td>
                    <td className="py-2.5 pr-4 text-amber-400">{formatINR(sc.summary.p10_retirement, true)}</td>
                    <td className="py-2.5 pr-4 text-indigo-300">
                      {sc.summary.projected_fire_age ? `Age ${sc.summary.projected_fire_age}` : '85+'}
                    </td>
                    <td className="py-2.5 pr-4 text-slate-400">{sc.summary.shocks_count}</td>
                    <td className="py-2.5 text-right space-x-2">
                      <button
                        onClick={() => { setParams(sc.params); executeRun(sc.params); }}
                        className="text-xs text-indigo-400 hover:text-indigo-300 cursor-pointer"
                      >
                        Load
                      </button>
                      <button
                        onClick={() => handleDeleteScenario(sc.id)}
                        className="text-xs text-rose-400 hover:text-rose-300 cursor-pointer"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
