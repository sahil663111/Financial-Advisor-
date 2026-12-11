'use client';

import { useCallback, useEffect, useState } from 'react';
import { indNetWorth as api } from '@/lib/api';
import { formatINR } from '@/lib/utils';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell
} from 'recharts';
import {
  Landmark, Plus, Trash2, TrendingUp, TrendingDown, Flame, Snowflake, X
} from 'lucide-react';

const ASSET_CATEGORIES = [
  { value: 'BANK_CASH', label: 'Bank / Savings / Sweep FD' },
  { value: 'EPF_PPF', label: 'EPF / PPF / NPS' },
  { value: 'REAL_ESTATE', label: 'Real Estate / Property' },
  { value: 'VEHICLE', label: 'Vehicle' },
  { value: 'OTHER', label: 'Other Asset' },
];

const LIABILITY_CATEGORIES = [
  { value: 'HOME_LOAN', label: 'Home Loan' },
  { value: 'CAR_LOAN', label: 'Car Loan' },
  { value: 'PERSONAL_LOAN', label: 'Personal Loan' },
  { value: 'EDUCATION_LOAN', label: 'Education Loan' },
  { value: 'CREDIT_CARD', label: 'Credit Card Balance' },
  { value: 'OTHER', label: 'Other Liability' },
];

export default function NetWorthPage() {
  const [data, setData] = useState<any>(null);
  const [extraMonthly, setExtraMonthly] = useState<number>(5000);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState({
    item_type: 'ASSET',
    category: 'BANK_CASH',
    name: '',
    amount: '',
    interest_rate: '0',
    monthly_emi: '0',
    is_liquid: true,
    notes: '',
  });

  const load = useCallback(async (extra = extraMonthly) => {
    try {
      const res: any = await api.get(extra);
      setData(res);
    } catch {}
    setLoading(false);
  }, [extraMonthly]);

  useEffect(() => {
    const t = setTimeout(() => load(extraMonthly), 120);
    return () => clearTimeout(t);
  }, [extraMonthly, load]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.addItem({
      ...form,
      amount: parseFloat(form.amount),
      interest_rate: parseFloat(form.interest_rate) || 0,
      monthly_emi: parseFloat(form.monthly_emi) || 0,
    });
    setShowModal(false);
    setForm({
      item_type: 'ASSET', category: 'BANK_CASH', name: '', amount: '',
      interest_rate: '0', monthly_emi: '0', is_liquid: true, notes: '',
    });
    load(extraMonthly);
  };

  const handleDelete = async (id: string) => {
    await api.deleteItem(id);
    load(extraMonthly);
  };

  if (loading || !data) {
    return (
      <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
        <div className="skeleton h-10 w-64" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {Array(4).fill(0).map((_, i) => <div key={i} className="skeleton h-28 rounded-2xl" />)}
        </div>
      </div>
    );
  }

  const s = data.summary;
  const payoff = data.debt_payoff;
  const chartData = [
    { name: 'Investments', value: s.portfolio_assets, color: '#6366f1' },
    { name: 'Other Assets', value: s.custom_assets, color: '#10b981' },
    { name: 'Liabilities', value: s.total_liabilities, color: '#ef4444' },
  ];

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Landmark size={22} style={{ color: 'rgb(var(--color-primary-light))' }} />
            <h1 className="text-2xl font-bold text-white">Net Worth &amp; Debt Payoff</h1>
          </div>
          <p className="text-slate-400 text-sm mt-1">
            Unified view of all assets, liabilities, liquidity, and Avalanche vs Snowball debt payoff simulator
          </p>
        </div>

        <div className="flex gap-2">
          <button
            onClick={() => { setForm((p) => ({ ...p, item_type: 'ASSET', category: 'BANK_CASH', is_liquid: true })); setShowModal(true); }}
            className="btn-secondary"
          >
            <Plus size={15} /> Add Asset
          </button>
          <button
            onClick={() => { setForm((p) => ({ ...p, item_type: 'LIABILITY', category: 'PERSONAL_LOAN', is_liquid: false })); setShowModal(true); }}
            className="btn-primary"
          >
            <Plus size={15} /> Add Liability
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="metric-card">
          <p className="metric-label">Total Net Worth</p>
          <p className={`metric-value ${s.net_worth >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
            {formatINR(s.net_worth, true)}
          </p>
          <p className="text-xs text-slate-400">Assets − Liabilities</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Total Assets</p>
          <p className="metric-value text-white">{formatINR(s.total_assets, true)}</p>
          <p className="text-xs text-slate-400" data-sensitive="true">Liquid: {formatINR(s.liquid_assets, true)}</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Total Liabilities</p>
          <p className="metric-value text-red-400">{formatINR(s.total_liabilities, true)}</p>
          <p className="text-xs text-slate-400" data-sensitive="true">EMI: {formatINR(s.total_monthly_emi)}/mo</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Debt-to-Asset Ratio</p>
          <p className={`metric-value ${s.debt_to_asset_pct <= 35 ? 'text-emerald-400' : 'text-amber-400'}`}>
            {s.debt_to_asset_pct}%
          </p>
          <p className="text-xs text-slate-400">Target &lt; 35% for strong resilience</p>
        </div>
      </div>

      {/* Asset vs Liability Breakdown + Debt Payoff Simulator */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-base font-semibold text-white mb-4">Balance Sheet Composition</h2>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgb(51,65,85)" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: 'rgb(148,163,184)' }} />
              <YAxis tickFormatter={(v) => formatINR(v, true)} tick={{ fontSize: 11, fill: 'rgb(148,163,184)' }} width={76} />
              <Tooltip formatter={(v: any) => formatINR(Number(v) || 0)} />
              <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                {chartData.map((entry) => <Cell key={entry.name} fill={entry.color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Debt Payoff Simulator */}
        <div className="card space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">Debt Payoff Simulator</h2>
              <p className="text-xs text-slate-400">Compare Avalanche (highest interest) vs Snowball (smallest balance)</p>
            </div>
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-slate-400">Extra Monthly Repayment Capacity</span>
              <span className="text-white font-bold">{formatINR(extraMonthly)}/mo</span>
            </div>
            <input
              type="range"
              min={0}
              max={50000}
              step={1000}
              value={extraMonthly}
              onChange={(e) => setExtraMonthly(Number(e.target.value))}
              className="w-full accent-indigo-500 cursor-pointer"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-slate-800/70 border border-indigo-500/30 p-3.5 space-y-1">
              <div className="flex items-center gap-1.5 text-indigo-400 text-xs font-semibold">
                <Flame size={14} /> Avalanche
              </div>
              <p className="text-lg font-bold text-white">{payoff.avalanche.months} mo <span className="text-xs text-slate-400">({payoff.avalanche.years}y)</span></p>
              <p className="text-xs text-emerald-400" data-sensitive="true">
                Saves {formatINR(payoff.avalanche.interest_saved, true)} interest
              </p>
              <p className="text-[11px] text-slate-500">{payoff.avalanche.months_saved} months faster</p>
            </div>

            <div className="rounded-xl bg-slate-800/70 border border-cyan-500/30 p-3.5 space-y-1">
              <div className="flex items-center gap-1.5 text-cyan-400 text-xs font-semibold">
                <Snowflake size={14} /> Snowball
              </div>
              <p className="text-lg font-bold text-white">{payoff.snowball.months} mo <span className="text-xs text-slate-400">({payoff.snowball.years}y)</span></p>
              <p className="text-xs text-emerald-400" data-sensitive="true">
                Saves {formatINR(payoff.snowball.interest_saved, true)} interest
              </p>
              <p className="text-[11px] text-slate-500">{payoff.snowball.months_saved} months faster</p>
            </div>
          </div>

          {payoff.avalanche.order?.length > 0 && (
            <p className="text-xs text-slate-400">
              <strong className="text-slate-200">Recommended Avalanche order:</strong> {payoff.avalanche.order.join(' → ')}
            </p>
          )}
        </div>
      </div>

      {/* Assets & Liabilities Lists */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Assets */}
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <TrendingUp size={16} className="text-emerald-400" />
              <h2 className="text-base font-semibold text-white">Assets</h2>
            </div>
            <span className="text-xs text-emerald-400 font-semibold" data-sensitive="true">{formatINR(s.total_assets, true)}</span>
          </div>

          <div className="space-y-2">
            {/* Auto-synced portfolio row */}
            <div className="flex items-center justify-between p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/20">
              <div>
                <p className="text-sm font-medium text-white">Investment Portfolio (Auto-Synced)</p>
                <p className="text-xs text-slate-400">Stocks, Mutual Funds, FDs, Gold</p>
              </div>
              <span className="font-semibold text-indigo-300 text-sm" data-sensitive="true">{formatINR(s.portfolio_assets, true)}</span>
            </div>

            {data.assets.map((a: any) => (
              <div key={a._id} className="flex items-center justify-between p-3 rounded-xl bg-slate-800/50 border border-slate-800">
                <div>
                  <p className="text-sm font-medium text-white">{a.name}</p>
                  <p className="text-xs text-slate-500">
                    {a.category.replace(/_/g, ' ')} · {a.is_liquid ? 'Liquid' : 'Illiquid'}
                    {a.interest_rate > 0 ? ` · ${a.interest_rate}% yield` : ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-emerald-400 text-sm" data-sensitive="true">{formatINR(a.amount, true)}</span>
                  <button onClick={() => handleDelete(a._id)} className="btn-ghost p-1 text-red-400"><Trash2 size={13} /></button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Liabilities */}
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <TrendingDown size={16} className="text-red-400" />
              <h2 className="text-base font-semibold text-white">Liabilities &amp; Loans</h2>
            </div>
            <span className="text-xs text-red-400 font-semibold" data-sensitive="true">{formatINR(s.total_liabilities, true)}</span>
          </div>

          {data.liabilities.length === 0 ? (
            <div className="empty-state py-8">
              <p className="text-slate-400 text-sm">No custom liabilities tracked</p>
            </div>
          ) : (
            <div className="space-y-2">
              {data.liabilities.map((l: any) => (
                <div key={l._id} className="flex items-center justify-between p-3 rounded-xl bg-slate-800/50 border border-slate-800">
                  <div>
                    <p className="text-sm font-medium text-white">{l.name}</p>
                    <p className="text-xs text-slate-500">
                      {l.category.replace(/_/g, ' ')} · {l.interest_rate}% p.a. · EMI {formatINR(l.monthly_emi)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-red-400 text-sm" data-sensitive="true">{formatINR(l.amount, true)}</span>
                    <button onClick={() => handleDelete(l._id)} className="btn-ghost p-1 text-red-400"><Trash2 size={13} /></button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Add Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-md shadow-2xl animate-slide-in">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-white">
                Add {form.item_type === 'ASSET' ? 'Asset' : 'Liability'}
              </h2>
              <button onClick={() => setShowModal(false)} className="btn-ghost p-1"><X size={16} /></button>
            </div>
            <form onSubmit={handleAdd} className="space-y-4">
              <div className="grid grid-cols-2 gap-2">
                <button type="button" onClick={() => setForm((p) => ({ ...p, item_type: 'ASSET', category: 'BANK_CASH', is_liquid: true }))}
                  className={`py-2 rounded-xl text-xs font-medium border cursor-pointer ${form.item_type === 'ASSET' ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300' : 'bg-slate-800 border-slate-700 text-slate-400'}`}>
                  Asset
                </button>
                <button type="button" onClick={() => setForm((p) => ({ ...p, item_type: 'LIABILITY', category: 'PERSONAL_LOAN', is_liquid: false }))}
                  className={`py-2 rounded-xl text-xs font-medium border cursor-pointer ${form.item_type === 'LIABILITY' ? 'bg-red-500/20 border-red-500 text-red-300' : 'bg-slate-800 border-slate-700 text-slate-400'}`}>
                  Liability / Loan
                </button>
              </div>
              <div>
                <label className="input-label">Category</label>
                <select className="select" value={form.category} onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))}>
                  {(form.item_type === 'ASSET' ? ASSET_CATEGORIES : LIABILITY_CATEGORIES).map((c) => (
                    <option key={c.value} value={c.value}>{c.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="input-label">Name</label>
                <input type="text" className="input" placeholder="e.g. EPF Corpus or SBI Home Loan" value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} required />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="input-label">Current Value / Balance (₹)</label>
                  <input type="number" min="0" className="input" value={form.amount} onChange={(e) => setForm((p) => ({ ...p, amount: e.target.value }))} required />
                </div>
                <div>
                  <label className="input-label">Interest / Yield (% p.a.)</label>
                  <input type="number" min="0" max="60" step="0.05" className="input" value={form.interest_rate} onChange={(e) => setForm((p) => ({ ...p, interest_rate: e.target.value }))} />
                </div>
              </div>
              {form.item_type === 'LIABILITY' ? (
                <div>
                  <label className="input-label">Monthly EMI (₹)</label>
                  <input type="number" min="0" className="input" value={form.monthly_emi} onChange={(e) => setForm((p) => ({ ...p, monthly_emi: e.target.value }))} />
                </div>
              ) : (
                <label className="flex items-center gap-2 text-sm text-slate-300 cursor-pointer">
                  <input type="checkbox" checked={form.is_liquid} onChange={(e) => setForm((p) => ({ ...p, is_liquid: e.target.checked }))} className="w-4 h-4 accent-indigo-500" />
                  Liquid Asset (accessible within days)
                </label>
              )}
              <div className="flex gap-3 justify-end pt-2">
                <button type="button" onClick={() => setShowModal(false)} className="btn-secondary">Cancel</button>
                <button type="submit" className="btn-primary">Save</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
