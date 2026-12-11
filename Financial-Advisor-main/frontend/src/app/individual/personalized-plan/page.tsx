'use client';

import { useCallback, useEffect, useState } from 'react';
import { personalizedPlan as planApi } from '@/lib/api';
import { formatINR } from '@/lib/utils';
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, ReferenceLine, Legend
} from 'recharts';
import {
  Compass, ShieldCheck, TrendingUp, Sliders, Save, CheckCircle2,
  AlertTriangle, Lightbulb, ArrowRight, Sparkles
} from 'lucide-react';

const RISK_PREFS = [
  { key: 'CONSERVATIVE', label: 'Conservative', desc: '-10% equity tilt' },
  { key: 'MODERATE',     label: 'Moderate',     desc: 'Standard glide path' },
  { key: 'AGGRESSIVE',   label: 'Aggressive',   desc: '+10% equity tilt' },
];

const PRIORITY_STYLE: Record<string, string> = {
  HIGH:   'bg-red-500/15 text-red-400 border-red-500/30',
  MEDIUM: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  LOW:    'bg-blue-500/15 text-blue-400 border-blue-500/30',
};

export default function PersonalizedPlanPage() {
  const [plan, setPlan] = useState<any>(null);
  const [age, setAge] = useState<number>(32);
  const [retirementAge, setRetirementAge] = useState<number>(60);
  const [riskPref, setRiskPref] = useState<string>('MODERATE');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  const fetchPlan = useCallback(async (params?: { age?: number; retirement_age?: number; risk_preference?: string }) => {
    try {
      const res: any = await planApi.get(params);
      setPlan(res);
      if (!params) {
        setAge(res.age);
        setRetirementAge(res.retirement_age);
        setRiskPref(res.risk_preference);
      }
    } catch {}
    setLoading(false);
  }, []);

  useEffect(() => {
    fetchPlan();
  }, [fetchPlan]);

  // Debounced live simulation when slider/inputs move
  useEffect(() => {
    if (loading) return;
    const timer = setTimeout(() => {
      fetchPlan({ age, retirement_age: retirementAge, risk_preference: riskPref });
    }, 150);
    return () => clearTimeout(timer);
  }, [age, retirementAge, riskPref, loading, fetchPlan]);

  const handleSave = async () => {
    setSaving(true);
    setSavedNotice(false);
    try {
      const updated: any = await planApi.savePreferences({
        age,
        retirement_age: retirementAge,
        risk_preference: riskPref,
      });
      setPlan(updated);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 3000);
    } finally {
      setSaving(false);
    }
  };

  if (loading || !plan) {
    return (
      <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
        <div className="skeleton h-10 w-64" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {Array(4).fill(0).map((_, i) => <div key={i} className="skeleton h-28 rounded-2xl" />)}
        </div>
        <div className="skeleton h-72 rounded-2xl" />
      </div>
    );
  }

  const target = plan.target_allocation;
  const snap = plan.financial_snapshot;
  const monthly = plan.monthly_surplus_plan;
  const isSimulated = age !== plan.saved_age || riskPref !== plan.saved_risk_preference;

  const nearestChartAge = Math.min(80, Math.max(20, Math.round(age / 5) * 5));

  const comparisonData = (plan.rebalancing || []).map((r: any) => ({
    name: r.key === 'equity' ? 'Equity' : r.key === 'debt' ? 'Debt / FD' : 'Gold',
    Actual: r.actual_pct,
    Target: r.target_pct,
  }));

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Compass className="text-indigo-400" size={24} />
            <h1 className="text-2xl font-bold text-white">Age-Based Personalized Plan</h1>
          </div>
          <p className="text-slate-400 text-sm mt-1">
            Dynamic asset allocation &amp; suggestions as your risk appetite naturally decreases over time
          </p>
        </div>

        <div className="flex items-center gap-3">
          {savedNotice && (
            <span className="flex items-center gap-1.5 text-emerald-400 text-xs font-medium">
              <CheckCircle2 size={14} /> Saved to profile
            </span>
          )}
          <button
            onClick={handleSave}
            disabled={saving}
            className="btn-primary flex items-center gap-2"
          >
            <Save size={15} />
            {saving ? 'Saving...' : isSimulated ? 'Save Age & Risk Profile' : 'Save Preferences'}
          </button>
        </div>
      </div>

      {/* Interactive Age & Risk Simulator Controls */}
      <div className="card border-indigo-500/20 bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-950/30">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-4">
          <div className="flex items-center gap-2">
            <Sliders size={16} className="text-indigo-400" />
            <h2 className="text-sm font-semibold text-white">Age &amp; Time-Horizon Simulator</h2>
          </div>
          {isSimulated && (
            <span className="badge-info text-xs">
              Previewing Age {age} (Saved: {plan.saved_age})
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
          {/* Age Slider */}
          <div>
            <div className="flex justify-between text-xs mb-2">
              <span className="text-slate-400">Your Age</span>
              <span className="text-white font-bold text-sm">{age} years</span>
            </div>
            <input
              type="range"
              min={18}
              max={80}
              value={age}
              onChange={(e) => setAge(Number(e.target.value))}
              className="w-full accent-indigo-500 cursor-pointer"
            />
            <div className="flex justify-between text-[11px] text-slate-500 mt-1">
              <span>18 (Early Career)</span>
              <span>45 (Peak)</span>
              <span>80 (Retired)</span>
            </div>
          </div>

          {/* Target Retirement Age */}
          <div>
            <label className="input-label">Target Retirement Age</label>
            <div className="flex items-center gap-3">
              <input
                type="number"
                min={40}
                max={80}
                value={retirementAge}
                onChange={(e) => setRetirementAge(Math.max(40, Math.min(80, Number(e.target.value) || 60)))}
                className="input w-28"
              />
              <span className="text-xs text-slate-400">
                {plan.years_to_retire > 0
                  ? `${plan.years_to_retire} yrs horizon remaining`
                  : 'In retirement phase'}
              </span>
            </div>
          </div>

          {/* Risk Preference Tilt */}
          <div>
            <label className="input-label">Risk Appetite Tilt</label>
            <div className="grid grid-cols-3 gap-2">
              {RISK_PREFS.map((p) => (
                <button
                  key={p.key}
                  type="button"
                  onClick={() => setRiskPref(p.key)}
                  className={`px-2.5 py-2 rounded-xl border text-left transition-all ${
                    riskPref === p.key
                      ? 'bg-indigo-600/20 border-indigo-500 text-white'
                      : 'bg-slate-800/60 border-slate-700 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <p className="text-xs font-semibold">{p.label}</p>
                  <p className="text-[10px] text-slate-400 mt-0.5">{p.desc}</p>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* 4 KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="metric-card">
          <p className="metric-label">Risk Appetite Score</p>
          <p className="metric-value text-indigo-400">{plan.risk_appetite_score}<span className="text-sm text-slate-500">/100</span></p>
          <p className="text-xs text-slate-400 mt-1">{plan.risk_label}</p>
        </div>

        <div className="metric-card">
          <p className="metric-label">Target Equity / Debt / Gold</p>
          <p className="metric-value text-white text-xl">
            {target.equity_pct}% <span className="text-slate-500 text-sm">/</span> {target.debt_pct}% <span className="text-slate-500 text-sm">/</span> {target.gold_pct}%
          </p>
          <p className="text-xs text-slate-400 mt-1">
            Core {target.core_equity_pct}% + Growth {target.growth_equity_pct}%
          </p>
        </div>

        <div className="metric-card">
          <p className="metric-label">Age-Adjusted Return</p>
          <p className="metric-value text-emerald-400">{plan.expected_return_pct}% <span className="text-xs text-slate-400">p.a.</span></p>
          <p className="text-xs text-slate-400 mt-1">Blended glide-path estimate</p>
        </div>

        <div className="metric-card">
          <p className="metric-label">Life Stage</p>
          <p className="text-base font-bold text-white mt-1 leading-snug">{plan.life_stage.label}</p>
          <p className="text-xs text-slate-400 mt-1 line-clamp-2">{plan.life_stage.focus}</p>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Glide-Path Curve */}
        <div className="card">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-base font-semibold text-white">Risk &amp; Allocation Glide Path (Age 20 → 80)</h2>
              <p className="text-xs text-slate-400 mt-0.5">Equity &amp; risk appetite decrease smoothly as fixed income rises</p>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={260}>
            <AreaChart data={plan.glide_path_curve} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgb(51,65,85)" />
              <XAxis dataKey="age" tick={{ fontSize: 11, fill: 'rgb(148,163,184)' }} tickFormatter={(v) => `${v}y`} />
              <YAxis tick={{ fontSize: 11, fill: 'rgb(148,163,184)' }} domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
              <Tooltip
                contentStyle={{ background: 'rgb(15,23,42)', border: '1px solid rgb(51,65,85)', borderRadius: 12 }}
                labelFormatter={(l) => `Age ${l}`}
                formatter={(v: any, name: any) => [`${v}%`, name]}
              />
              <Legend />
              <ReferenceLine x={nearestChartAge} stroke="#f59e0b" strokeDasharray="4 4" label={{ value: `Age ${age}`, fill: '#f59e0b', fontSize: 11 }} />
              <Area type="monotone" dataKey="equity_pct" name="Equity %" stroke="#6366f1" fill="#6366f1" fillOpacity={0.25} strokeWidth={2} />
              <Area type="monotone" dataKey="debt_pct" name="Fixed Income / Debt %" stroke="#10b981" fill="#10b981" fillOpacity={0.2} strokeWidth={2} />
              <Area type="monotone" dataKey="gold_pct" name="Gold %" stroke="#f59e0b" fill="#f59e0b" fillOpacity={0.15} strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        {/* Actual vs Target Allocation */}
        <div className="card">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-base font-semibold text-white">Your Portfolio vs Age Target</h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Current Portfolio Value: {formatINR(snap.total_portfolio_value, true)}
              </p>
            </div>
            <a href="/individual/investments/portfolio" className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1">
              Portfolio <ArrowRight size={12} />
            </a>
          </div>

          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={comparisonData} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgb(51,65,85)" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'rgb(148,163,184)' }} />
              <YAxis tick={{ fontSize: 11, fill: 'rgb(148,163,184)' }} domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
              <Tooltip
                contentStyle={{ background: 'rgb(15,23,42)', border: '1px solid rgb(51,65,85)', borderRadius: 12 }}
                formatter={(v: any, name: any) => [`${v}%`, name]}
              />
              <Legend />
              <Bar dataKey="Actual" fill="#94a3b8" radius={[4, 4, 0, 0]} />
              <Bar dataKey="Target" fill="#6366f1" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>

          <div className="mt-3 space-y-1.5 text-xs">
            {(plan.rebalancing || []).map((r: any) => (
              <div key={r.key} className="flex items-center justify-between text-slate-300">
                <span>{r.bucket}</span>
                <span className={Math.abs(r.diff_pct) > 10 ? 'text-amber-400 font-medium' : 'text-emerald-400'}>
                  {r.actual_pct}% actual vs {r.target_pct}% target ({r.diff_pct >= 0 ? '+' : ''}{r.diff_pct}%)
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Monthly Surplus Deployment Plan */}
      <div className="card">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-4">
          <div className="flex items-center gap-2">
            <TrendingUp size={18} className="text-emerald-400" />
            <div>
              <h2 className="text-base font-semibold text-white">Recommended Monthly Surplus Deployment</h2>
              <p className="text-xs text-slate-400">
                Based on your monthly surplus of {formatINR(snap.monthly_surplus)} (Income {formatINR(snap.monthly_income)} − Expenses {formatINR(snap.monthly_expenses)})
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {[
            { label: 'Emergency Buffer', value: monthly.emergency_fund_monthly, sub: snap.emergency_fund_pct < 75 ? 'Priority top-up' : 'Funded', color: 'text-amber-400' },
            { label: 'Core Equity SIP',  value: monthly.core_equity_sip,        sub: 'Nifty 50 / Large-Cap', color: 'text-indigo-400' },
            { label: 'Growth Equity SIP',value: monthly.growth_equity_sip,      sub: 'Flexi / Mid-Cap', color: 'text-violet-400' },
            { label: 'Fixed Income',     value: monthly.debt_fixed_monthly,     sub: 'PPF / Debt / FD', color: 'text-emerald-400' },
            { label: 'Gold Hedge',       value: monthly.gold_monthly,           sub: 'SGB / Gold ETF', color: 'text-yellow-400' },
          ].map((item) => (
            <div key={item.label} className="rounded-xl bg-slate-800/60 border border-slate-700/70 p-3.5">
              <p className="text-xs text-slate-400">{item.label}</p>
              <p className={`text-lg font-bold mt-1 ${item.color}`}>{formatINR(item.value)}</p>
              <p className="text-[11px] text-slate-500 mt-0.5">{item.sub}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Personalized Suggestions */}
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Sparkles size={18} className="text-indigo-400" />
            <h2 className="text-base font-semibold text-white">Personalized Recommendations for Age {age}</h2>
          </div>
          <span className="text-xs text-slate-500">{plan.suggestions?.length || 0} insights</span>
        </div>

        <div className="space-y-3">
          {(plan.suggestions || []).map((s: any, idx: number) => (
            <div key={idx} className="rounded-xl bg-slate-800/50 border border-slate-700/70 p-4 flex items-start gap-3">
              <div className="mt-0.5 shrink-0">
                {s.priority === 'HIGH' ? (
                  <AlertTriangle size={18} className="text-amber-400" />
                ) : (
                  <Lightbulb size={18} className="text-indigo-400" />
                )}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="text-sm font-semibold text-white">{s.title}</h3>
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${PRIORITY_STYLE[s.priority] || PRIORITY_STYLE.LOW}`}>
                    {s.priority}
                  </span>
                  <span className="text-[10px] text-slate-500 uppercase tracking-wider">{s.category.replace(/_/g, ' ')}</span>
                </div>
                <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">{s.description}</p>
                <p className="text-[11px] text-indigo-400 font-medium mt-2 flex items-center gap-1">
                  <ShieldCheck size={12} /> Suggested Action: {s.action_text}
                </p>
              </div>
            </div>
          ))}
        </div>

        <p className="text-[11px] text-slate-500 italic mt-4">{plan.disclaimer}</p>
      </div>
    </div>
  );
}
