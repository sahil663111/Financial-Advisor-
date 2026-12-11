'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  dashboard as dashboardApi,
  personalizedPlan as planApi,
  indBudgets as budgetsApi,
  indSubscriptions as subsApi,
  expenses as expensesApi,
} from '@/lib/api';
import { useTheme } from '@/contexts/ThemeContext';
import { useJarvis } from '@/contexts/JarvisContext';
import { formatINR, formatMonth, formatDate, getHealthColor, GOAL_ICONS, CATEGORY_EMOJI } from '@/lib/utils';
import type { DashboardData } from '@/types';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer
} from 'recharts';
import {
  TrendingUp, TrendingDown, ArrowRight, AlertCircle, Shield,
  SlidersHorizontal, ArrowUp, ArrowDown, RotateCcw, Eye, EyeOff,
  Wallet, Repeat, Sparkles, Plus, X, Search, ArrowUpRight,
  CreditCard, Compass, Activity, Database
} from 'lucide-react';

function HealthScoreRing({ score }: { score: number }) {
  const color = getHealthColor(score);
  const circumference = 2 * Math.PI * 38;
  const offset = circumference - (score / 100) * circumference;

  return (
    <div className="relative w-24 h-24 shrink-0">
      <svg className="transform -rotate-90 w-24 h-24">
        <circle cx="48" cy="48" r="38" stroke="rgba(148,163,184,0.22)" strokeWidth="8" fill="none" />
        <circle
          cx="48" cy="48" r="38"
          stroke={color}
          strokeWidth="8"
          fill="none"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          className="transition-all duration-1000"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-xl font-bold">{score}</span>
        <span className="text-[10px] text-slate-400">/100</span>
      </div>
    </div>
  );
}

export default function DashboardPage() {
  const { registerPageAdapter } = useJarvis();
  const { colorMode, widgets, toggleWidget, moveWidget, resetDashboardWidgets, privacyMode } = useTheme();
  const [data, setData] = useState<DashboardData | null>(null);
  const [agePlan, setAgePlan] = useState<any>(null);
  const [budgetsData, setBudgetsData] = useState<any>(null);
  const [subsData, setSubsData] = useState<any>(null);
  const [recentExpenses, setRecentExpenses] = useState<any[]>([]);
  const [decisionIntel, setDecisionIntel] = useState<any>(null);
  const [showEvidence, setShowEvidence] = useState(false);
  const [activitySearch, setActivitySearch] = useState('');
  const [activityCategory, setActivityCategory] = useState('ALL');
  const [customizing, setCustomizing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const isLight = colorMode === 'light';

  const loadAll = async () => {
    setLoading(true);
    try {
      const [d, p, b, s, ex, di]: any[] = await Promise.all([
        dashboardApi.get(),
        planApi.get().catch(() => null),
        budgetsApi.getAll().catch(() => null),
        subsApi.list().catch(() => null),
        expensesApi.list({ limit: 6 }).catch(() => ({ data: [] })),
        dashboardApi.decisionIntelligence().catch(() => null),
      ]);
      setData(d);
      setAgePlan(p);
      setBudgetsData(b);
      setSubsData(s);
      setRecentExpenses(ex?.data || []);
      setDecisionIntel(di);
    } catch (e: any) {
      setError(e.message || 'Failed to load dashboard');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  useEffect(() => {
    return registerPageAdapter({
      pageKey: 'individual_dashboard',
      supportedActions: ['applyFilter', 'refresh', 'getContext'],
      applyFilter: (f) => {
        if (typeof f.category === 'string') setActivityCategory(f.category.toUpperCase());
        if (typeof f.search === 'string') setActivitySearch(f.search);
        return true;
      },
      refresh: loadAll,
      getContext: () => ({ page_key: 'individual_dashboard', activityCategory, has_data: Boolean(data) }),
    });
  }, [registerPageAdapter, activityCategory, data]);

  const filteredActivities = useMemo(() => {
    const q = activitySearch.trim().toLowerCase();
    return recentExpenses.filter((item) => {
      const catOk = activityCategory === 'ALL' || item.category === activityCategory;
      const textOk =
        !q ||
        (item.description || '').toLowerCase().includes(q) ||
        (item.merchant || '').toLowerCase().includes(q) ||
        (item.category || '').toLowerCase().includes(q);
      return catOk && textOk;
    });
  }, [recentExpenses, activitySearch, activityCategory]);

  if (loading) return (
    <div className="space-y-6 pb-8">
      <div className="skeleton h-10 w-64 rounded-2xl" />
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-4 skeleton h-72 rounded-3xl" />
        <div className="lg:col-span-4 skeleton h-72 rounded-3xl" />
        <div className="lg:col-span-4 skeleton h-72 rounded-3xl" />
      </div>
    </div>
  );

  if (error) return (
    <div className="p-8 flex items-center justify-center">
      <div className="card max-w-md text-center">
        <AlertCircle className="w-12 h-12 text-rose-500 mx-auto mb-3" />
        <p className="font-medium mb-1">Unable to load dashboard</p>
        <p className="text-slate-400 text-sm">{error}</p>
      </div>
    </div>
  );

  if (!data) return null;

  const savingsAmount = data.monthly_income - data.monthly_expenses;
  const chartData = (data.cashflow_chart || []).map((c) => ({
    ...c,
    label: formatMonth(c.month),
  }));

  const pots = budgetsData?.pots || [];
  const totalBudgetLimit = (budgetsData?.budgets || []).reduce((acc: number, b: any) => acc + (b.monthly_limit || 0), 0) || Math.max(data.monthly_expenses * 1.25, 60000);
  const limitPct = Math.min(100, Math.round((data.monthly_expenses / Math.max(totalBudgetLimit, 1)) * 100));

  const renderWidget = (widgetId: string) => {
    switch (widgetId) {
      /* ══ ROW 1: FINEXY 3-COLUMN BENTO ══════════════════════════════════════ */
      case 'hero_bento':
        return (
          <div key="hero_bento" className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* LEFT: Total Net Worth / Balance + Action Pills + Savings Pots */}
            <div className="lg:col-span-4 card flex flex-col justify-between gap-5">
              <div>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-400">Net Worth Balance</span>
                  <span className="badge-neutral text-[11px]">🇮🇳 INR</span>
                </div>
                <div className="mt-2 flex items-baseline gap-3">
                  <p className="text-3xl font-bold tracking-tight tabular-nums" data-sensitive="true">
                    {formatINR(data.net_worth, true)}
                  </p>
                </div>
                <p className="text-xs mt-1.5 flex items-center gap-1.5">
                  <span className="inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/15 text-emerald-500">
                    ↑ {data.savings_rate_pct.toFixed(1)}%
                  </span>
                  <span className="text-slate-400">savings rate this month</span>
                </p>

                {/* Finexy Dual Pill CTAs */}
                <div className="grid grid-cols-2 gap-2.5 mt-4">
                  <Link href="/individual/expenses" className="btn-dark-pill py-2.5 text-xs">
                    <Plus size={14} /> Log Expense
                  </Link>
                  <Link href="/individual/ai-advisor" className="btn-secondary py-2.5 text-xs">
                    <Sparkles size={14} style={{ color: 'rgb(var(--color-primary))' }} /> Ask AI
                  </Link>
                </div>
              </div>

              {/* Wallets / Savings Pots Strip */}
              <div className="pt-3 border-t border-slate-800/15">
                <div className="flex items-center justify-between mb-2.5">
                  <p className="text-xs font-semibold">
                    Savings Pots <span className="text-slate-400 font-normal">| {pots.length} active</span>
                  </p>
                  <Link href="/individual/budgets" className="text-[11px] font-medium hover:underline" style={{ color: 'rgb(var(--color-primary))' }}>
                    Manage
                  </Link>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {(pots.length > 0 ? pots.slice(0, 3) : [
                    { id: '1', name: 'Emergency', icon: '🛡️', current_amount: Math.max(savingsAmount * 3, 50000) },
                    { id: '2', name: 'Travel',    icon: '✈️', current_amount: 35000 },
                    { id: '3', name: 'Wealth',    icon: '🪙', current_amount: data.portfolio_value },
                  ]).map((pot: { _id?: string; id?: string; name: string; icon?: string; current_amount: number }, idx: number) => (
                    <div
                      key={pot._id || pot.id || `${pot.name}-${idx}`}
                      className={`p-2.5 rounded-2xl border ${
                        isLight ? 'bg-[#F8F9FB] border-gray-200/80' : 'bg-slate-800/50 border-slate-700/60'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-sm">{pot.icon || '🪙'}</span>
                        <span className="text-[10px] font-medium text-emerald-500">Active</span>
                      </div>
                      <p className="text-xs font-bold tabular-nums truncate" data-sensitive="true">
                        {formatINR(pot.current_amount, true)}
                      </p>
                      <p className="text-[10px] text-slate-400 truncate mt-0.5">{pot.name}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* MIDDLE: 2x2 Metric Bento (1 Vibrant Coral/Accent Hero + 3 Crisp Cards) */}
            <div className="lg:col-span-4 grid grid-cols-2 gap-4">
              {/* Hero Accent Card */}
              <div className="bento-hero-accent p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium opacity-90">Monthly Income</span>
                  <span className="w-7 h-7 rounded-full bg-white/20 flex items-center justify-center text-xs">💰</span>
                </div>
                <div>
                  <p className="text-2xl font-bold tabular-nums mt-3" data-sensitive="true">
                    {formatINR(data.monthly_income, true)}
                  </p>
                  <p className="text-[11px] opacity-90 mt-1.5 flex items-center gap-1">
                    {data.mom_income_change_pct != null ? (
                      <>
                        {data.mom_income_change_pct >= 0 ? '↑' : '↓'} {Math.abs(data.mom_income_change_pct).toFixed(1)}% vs last mo
                      </>
                    ) : (
                      '↑ Active inflow'
                    )}
                  </p>
                </div>
              </div>

              {/* Spending Card */}
              <div className="card p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-400">Total Spending</span>
                  <span className="w-7 h-7 rounded-full bg-slate-800/10 flex items-center justify-center text-xs">💸</span>
                </div>
                <div>
                  <p className="text-2xl font-bold tabular-nums mt-3" data-sensitive="true">
                    {formatINR(data.monthly_expenses, true)}
                  </p>
                  <p className="text-[11px] text-rose-500 mt-1.5">
                    {data.mom_expense_change_pct != null
                      ? `${data.mom_expense_change_pct >= 0 ? '↑' : '↓'} ${Math.abs(data.mom_expense_change_pct).toFixed(1)}% this month`
                      : 'This month'}
                  </p>
                </div>
              </div>

              {/* Savings Card */}
              <div className="card p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-400">Net Savings</span>
                  <span className="w-7 h-7 rounded-full bg-slate-800/10 flex items-center justify-center text-xs">🏦</span>
                </div>
                <div>
                  <p
                    className={`text-2xl font-bold tabular-nums mt-3 ${
                      savingsAmount >= 0 ? 'text-emerald-500' : 'text-rose-500'
                    }`}
                    data-sensitive="true"
                  >
                    {formatINR(Math.abs(savingsAmount), true)}
                  </p>
                  <p className="text-[11px] text-emerald-500 mt-1.5">
                    ↑ {data.savings_rate_pct.toFixed(1)}% saved
                  </p>
                </div>
              </div>

              {/* Portfolio Card */}
              <div className="card p-5 flex flex-col justify-between">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-400">Portfolio Value</span>
                  <span className="w-7 h-7 rounded-full bg-slate-800/10 flex items-center justify-center text-xs">📈</span>
                </div>
                <div>
                  <p className="text-2xl font-bold tabular-nums mt-3" data-sensitive="true">
                    {formatINR(data.portfolio_value, true)}
                  </p>
                  <Link href="/individual/investments/portfolio" className="text-[11px] text-slate-400 hover:underline mt-1.5 inline-flex items-center gap-0.5">
                    View holdings <ArrowUpRight size={11} />
                  </Link>
                </div>
              </div>
            </div>

            {/* RIGHT: Finexy Stacked/Grouped Cashflow Bar Chart */}
            <div className="lg:col-span-4 card flex flex-col justify-between">
              <div className="flex items-start justify-between mb-3">
                <div>
                  <h2 className="text-base font-semibold">Cashflow Overview</h2>
                  <p className="text-xs text-slate-400">Income vs Expenses across recent months</p>
                </div>
                <div className="flex items-center gap-3 text-[11px]">
                  <span className="flex items-center gap-1">
                    <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: 'rgb(var(--color-primary))' }} />
                    Income
                  </span>
                  <span className="flex items-center gap-1">
                    <span className={`w-2.5 h-2.5 rounded-full ${isLight ? 'bg-zinc-900' : 'bg-slate-400'}`} />
                    Expenses
                  </span>
                </div>
              </div>

              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} barGap={4}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="label" tickLine={false} axisLine={false} />
                    <YAxis
                      tickLine={false}
                      axisLine={false}
                      width={42}
                      tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`}
                    />
                    <Tooltip formatter={(val: any, name: any) => [formatINR(Number(val)), name]} />
                    <Bar
                      dataKey="expenses"
                      name="Expenses"
                      stackId="a"
                      fill={isLight ? '#18181B' : '#475569'}
                      radius={[0, 0, 6, 6]}
                    />
                    <Bar
                      dataKey="income"
                      name="Income"
                      stackId="a"
                      fill="var(--accent-hex)"
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        );

      /* ══ ROW 2: SPENDING LIMIT + DUAL CARDS + RECENT ACTIVITIES TABLE ══════ */
      case 'lower_bento':
        return (
          <div key="lower_bento" className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* LEFT STACK: Spending Limit + Dual Finexy Cards (Age Plan + Credit) */}
            <div className="lg:col-span-5 space-y-5">
              {/* Monthly Spending Limit with Hatched Track */}
              <div className="card space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold">Monthly Spending Limit</h2>
                  <span className="text-xs font-semibold" style={{ color: 'rgb(var(--color-primary))' }}>
                    {limitPct}% used
                  </span>
                </div>
                <div className="h-3.5 rounded-full spending-track-hatched overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-700"
                    style={{ width: `${limitPct}%`, backgroundColor: 'rgb(var(--color-primary))' }}
                  />
                </div>
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold tabular-nums" data-sensitive="true">
                    {formatINR(data.monthly_expenses, true)}{' '}
                    <span className="text-slate-400 font-normal">spent out of</span>
                  </span>
                  <span className="font-semibold tabular-nums" data-sensitive="true">
                    {formatINR(totalBudgetLimit, true)}
                  </span>
                </div>
              </div>

              {/* Dual Cards (Finexy "My Cards" Style: Age Glide Path + Credit Health) */}
              <div className="card space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <CreditCard size={16} className="text-slate-400" />
                    <h2 className="text-sm font-semibold">Strategy &amp; Credit Cards</h2>
                  </div>
                  <Link href="/individual/simulations" className="btn-secondary py-1 px-3 text-xs">
                    <Activity size={12} /> FIRE Lab
                  </Link>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {/* Dark Charcoal Card: Age-Risk Glide Path */}
                  <Link
                    href="/individual/personalized-plan"
                    className="bento-dark-card p-4 flex flex-col justify-between min-h-[140px] hover:scale-[1.01] transition-transform"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-white/15 font-medium">
                        {agePlan ? `Age ${agePlan.age} Active` : 'Glide Path'}
                      </span>
                      <Compass size={16} className="opacity-80" />
                    </div>
                    <div>
                      <p className="text-[11px] opacity-70">Risk Appetite Mix</p>
                      <p className="text-lg font-bold mt-0.5">
                        {agePlan
                          ? `${agePlan.target_allocation.equity_pct}% Eq / ${agePlan.target_allocation.debt_pct}% Debt`
                          : 'Age-Adjusted'}
                      </p>
                      <p className="text-[10px] opacity-60 mt-1">
                        Score {agePlan?.risk_appetite_score ?? 75}/100 · {agePlan?.lifecycle_stage || 'Growth'}
                      </p>
                    </div>
                  </Link>

                  {/* Vibrant Accent Card: Credit Health */}
                  <Link
                    href="/individual/credit"
                    className="bento-hero-accent p-4 flex flex-col justify-between min-h-[140px] hover:scale-[1.01] transition-transform"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-white/20 font-medium">
                        {data.credit_risk ? `${data.credit_risk} RISK` : 'CREDIT'}
                      </span>
                      <Shield size={16} className="opacity-90" />
                    </div>
                    <div>
                      <p className="text-[11px] opacity-85">Estimated Credit Score</p>
                      <p className="text-2xl font-bold mt-0.5 tabular-nums">
                        {data.credit_score || '—'}
                      </p>
                      <p className="text-[10px] opacity-80 mt-1">Tap to audit debt &amp; utilization</p>
                    </div>
                  </Link>
                </div>
              </div>
            </div>

            {/* RIGHT: Recent Activities Table with Search & Filter */}
            <div className="lg:col-span-7 card flex flex-col justify-between gap-4">
              <div className="flex items-center justify-between flex-wrap gap-3">
                <h2 className="text-base font-semibold">Recent Activities</h2>
                <div className="flex items-center gap-2">
                  <div className="relative">
                    <Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                    <input
                      type="text"
                      value={activitySearch}
                      onChange={(e) => setActivitySearch(e.target.value)}
                      placeholder="Search..."
                      className="input py-1.5 pl-8 pr-3 text-xs w-40 sm:w-48 rounded-full"
                    />
                  </div>
                  <select
                    value={activityCategory}
                    onChange={(e) => setActivityCategory(e.target.value)}
                    className="select py-1.5 px-3 text-xs w-28 rounded-full"
                  >
                    <option value="ALL">All</option>
                    <option value="FOOD">Food</option>
                    <option value="TRAVEL">Travel</option>
                    <option value="BILLS">Bills</option>
                    <option value="SHOPPING">Shopping</option>
                    <option value="INVESTMENT">Invest</option>
                  </select>
                </div>
              </div>

              <div className="table-container">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Activity</th>
                      <th>Category</th>
                      <th>Amount</th>
                      <th>Status</th>
                      <th>Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredActivities.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="text-center py-8 text-slate-400 text-xs">
                          No matching transactions yet. Use Smart NLP Log on Expenses!
                        </td>
                      </tr>
                    ) : (
                      filteredActivities.map((tx) => (
                        <tr key={tx._id}>
                          <td className="font-medium max-w-[190px] truncate">
                            <span className="mr-2">{CATEGORY_EMOJI[tx.category] || '🧾'}</span>
                            {tx.merchant || tx.description}
                          </td>
                          <td>
                            <span className="badge-neutral text-[11px]">{tx.category}</span>
                          </td>
                          <td className="font-semibold tabular-nums" data-sensitive="true">
                            {formatINR(tx.amount, true)}
                          </td>
                          <td>
                            {tx.is_anomaly ? (
                              <span className="inline-flex items-center gap-1.5 text-xs text-amber-500 font-medium">
                                <span className="w-1.5 h-1.5 rounded-full bg-amber-500" /> Flagged
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1.5 text-xs text-emerald-500 font-medium">
                                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> Completed
                              </span>
                            )}
                          </td>
                          <td className="text-xs text-slate-400 whitespace-nowrap">
                            {formatDate(tx.date)}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between text-xs text-slate-400 pt-1">
                <span>Showing latest {filteredActivities.length} entries</span>
                <Link href="/individual/expenses" className="font-medium flex items-center gap-1 hover:underline" style={{ color: 'rgb(var(--color-primary))' }}>
                  Open full expense ledger &amp; Smart NLP Log <ArrowRight size={12} />
                </Link>
              </div>
            </div>
          </div>
        );

      /* ══ AGE-BASED PLAN BANNER ═════════════════════════════════════════════ */
      case 'age_plan':
        if (!agePlan) return null;
        return (
          <div key="age_plan" className="card flex items-center justify-between flex-wrap gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="badge-info">Age {agePlan.age} · {agePlan.lifecycle_stage}</span>
                <span className="text-xs text-slate-400">{agePlan.years_to_retirement} yrs to retirement</span>
              </div>
              <p className="text-sm font-semibold">
                Target Allocation: {agePlan.target_allocation.equity_pct}% Equity · {agePlan.target_allocation.debt_pct}% Debt · {agePlan.target_allocation.gold_pct}% Gold
              </p>
              <p className="text-xs text-slate-400">
                Top Action: {agePlan.suggestions?.[0]?.title || 'Review your personalized glide-path allocation'}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Link href="/individual/ai-lab" className="btn-secondary text-xs py-2 px-3.5">
                3D Wealth Universe
              </Link>
              <Link href="/individual/personalized-plan" className="btn-primary text-xs py-2 px-4">
                Simulate Age Plan <ArrowRight size={13} />
              </Link>
            </div>
          </div>
        );

      /* ══ BUDGETS & UPCOMING BILLS ══════════════════════════════════════════ */
      case 'budgets':
        if (!budgetsData && !subsData) return null;
        return (
          <div key="budgets" className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {budgetsData && (
              <div className="card space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Wallet size={16} style={{ color: 'rgb(var(--color-primary))' }} />
                    <h2 className="text-sm font-semibold">Category Budgets</h2>
                  </div>
                  <Link href="/individual/budgets" className="text-xs font-medium hover:underline" style={{ color: 'rgb(var(--color-primary))' }}>
                    Manage →
                  </Link>
                </div>
                <div className="space-y-2.5">
                  {(budgetsData.budgets || []).slice(0, 4).map((b: { _id?: string; id?: string; category: string; spent: number; monthly_limit: number; status?: string; utilization_pct: number }) => (
                    <div key={b._id || b.id || b.category}>
                      <div className="flex justify-between text-xs mb-1">
                        <span>{CATEGORY_EMOJI[b.category] || '🧾'} {b.category}</span>
                        <span className="text-slate-400 tabular-nums" data-sensitive="true">
                          {formatINR(b.spent, true)} / {formatINR(b.monthly_limit, true)}
                        </span>
                      </div>
                      <div className="progress-bar h-2">
                        <div
                          className={`progress-fill ${b.status === 'EXCEEDED' ? 'bg-rose-500' : b.status === 'NEAR_LIMIT' ? 'bg-amber-500' : 'bg-emerald-500'}`}
                          style={{ width: `${Math.min(b.utilization_pct, 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {subsData && (
              <div className="card space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Repeat size={16} className="text-emerald-500" />
                    <h2 className="text-sm font-semibold">Upcoming Bills &amp; Subscriptions</h2>
                  </div>
                  <Link href="/individual/subscriptions" className="text-xs font-medium hover:underline" style={{ color: 'rgb(var(--color-primary))' }}>
                    View all →
                  </Link>
                </div>
                <div className="space-y-2">
                  {(subsData.subscriptions || []).filter((s: { status?: string }) => s.status === 'ACTIVE').slice(0, 4).map((s: { _id?: string; id?: string; name: string; days_until_due?: number; billing_cycle?: string; amount: number }, idx: number) => (
                    <div key={s._id || s.id || `${s.name}-${idx}`} className={`flex items-center justify-between px-3 py-2 rounded-xl border text-xs ${isLight ? 'bg-[#F8F9FB] border-gray-200/70' : 'bg-slate-800/40 border-slate-800'}`}>
                      <div>
                        <p className="font-medium">{s.name}</p>
                        <p className="text-[11px] text-slate-400">Due in {s.days_until_due}d · {s.billing_cycle}</p>
                      </div>
                      <span className="font-semibold tabular-nums" data-sensitive="true">{formatINR(s.amount, true)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        );

      /* ══ HEALTH SCORE & GOALS ══════════════════════════════════════════════ */
      case 'health_goals':
        return (
          <div key="health_goals" className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="card flex items-center gap-6">
              <HealthScoreRing score={data.financial_health_score} />
              <div className="space-y-1 flex-1">
                <h2 className="text-base font-semibold">Financial Health Score</h2>
                <p className="text-xs text-slate-400">
                  Composite score across savings rate, debt load, emergency runway, and portfolio growth.
                </p>
                <Link href="/individual/financial-health" className="inline-flex items-center gap-1 text-xs font-medium mt-2" style={{ color: 'rgb(var(--color-primary))' }}>
                  Full wellness breakdown <ArrowRight size={12} />
                </Link>
              </div>
            </div>

            <div className="card space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold">Financial Goals</h2>
                <Link href="/individual/goals" className="text-xs font-medium" style={{ color: 'rgb(var(--color-primary))' }}>
                  All goals →
                </Link>
              </div>
              {data.goals_summary.length === 0 ? (
                <p className="text-xs text-slate-400 py-4">No active goals yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {data.goals_summary.slice(0, 3).map((goal) => (
                    <div key={goal.name} className="flex items-center gap-3">
                      <span className="text-lg">{GOAL_ICONS[goal.goal_type] || '🎯'}</span>
                      <div className="flex-1 min-w-0">
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium truncate">{goal.name}</span>
                          <span className="text-slate-400">{goal.progress_pct}%</span>
                        </div>
                        <div className="progress-bar">
                          <div className="progress-fill" style={{ width: `${goal.progress_pct}%`, backgroundColor: 'rgb(var(--color-primary))' }} />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        );

      default:
        return null;
    }
  };

  return (
    <div className="space-y-6 pb-8">
      {/* Finexy Greeting Header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">
            Good {new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 17 ? 'afternoon' : 'evening'},{' '}
            {data.user.name.split(' ')[0]}
          </h1>
          <p className="text-slate-400 text-sm mt-1">
            Stay on top of your wealth, monitor cashflow progress, and track goals.
            {privacyMode && <span className="ml-2 text-amber-500 font-medium">· Privacy Blur Active</span>}
          </p>
        </div>

        <button
          onClick={() => setCustomizing((c) => !c)}
          className={customizing ? 'btn-primary py-2 px-4 text-xs' : 'btn-secondary py-2 px-4 text-xs'}
        >
          <SlidersHorizontal size={13} /> Customize Widgets
        </button>
      </div>

      {/* Inline Widget Customizer */}
      {customizing && (
        <div className="card space-y-4 animate-slide-in">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold">Customize Bento Sections</h2>
              <p className="text-xs text-slate-400">Show, hide, or reorder dashboard rows</p>
            </div>
            <div className="flex items-center gap-2">
              <button onClick={resetDashboardWidgets} className="btn-ghost text-xs py-1 px-2.5">
                <RotateCcw size={12} /> Reset
              </button>
              <button onClick={() => setCustomizing(false)} className="btn-ghost p-1">
                <X size={15} />
              </button>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {widgets.map((w, idx) => (
              <div key={w.id} className="flex items-center justify-between px-3 py-2 rounded-xl bg-slate-800/40 border border-slate-800">
                <button onClick={() => toggleWidget(w.id)} className="flex items-center gap-2.5 text-left flex-1 cursor-pointer">
                  {w.enabled ? <Eye size={14} className="text-emerald-500" /> : <EyeOff size={14} className="text-slate-400" />}
                  <span className={`text-xs font-medium ${w.enabled ? '' : 'text-slate-400 line-through'}`}>{w.label}</span>
                </button>
                <div className="flex items-center gap-1">
                  <button onClick={() => moveWidget(w.id, 'up')} disabled={idx === 0} className="btn-ghost p-1 disabled:opacity-30">
                    <ArrowUp size={12} />
                  </button>
                  <button onClick={() => moveWidget(w.id, 'down')} disabled={idx === widgets.length - 1} className="btn-ghost p-1 disabled:opacity-30">
                    <ArrowDown size={12} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {widgets.filter((w) => w.enabled).map((w) => renderWidget(w.id))}

      {/* Decision Intelligence: Reverse Goal Planner & Evidence */}
      {decisionIntel && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="card lg:col-span-2 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h2 className="text-base font-semibold flex items-center gap-2">
                <Sparkles size={16} className="text-indigo-400" />
                Reverse Goal Planner (Bootstrap 2,000 Paths)
              </h2>
              <button
                onClick={() => setShowEvidence((v) => !v)}
                className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1"
              >
                <Database size={12} /> {showEvidence ? 'Hide Evidence' : 'Show Evidence'}
              </button>
            </div>

            {decisionIntel.reverse_plans?.length > 0 ? (
              <div className="space-y-4">
                {decisionIntel.reverse_plans.slice(0, 2).map((plan: any) => (
                  <div key={plan.goal_id} className="rounded-xl border border-slate-800/40 bg-slate-900/30 p-4 space-y-3">
                    <div className="flex items-center justify-between flex-wrap gap-2">
                      <div>
                        <p className="text-sm font-semibold">{plan.goal_name}</p>
                        <p className="text-xs text-slate-400">
                          Baseline success: <span className="font-semibold">{plan.baseline_scenario?.success_probability}%</span>
                          {' → '}Adjusted: <span className="text-emerald-500 font-semibold">{plan.adjusted_scenario?.success_probability}%</span>
                        </p>
                      </div>
                      <span className={`badge text-xs border ${
                        plan.feasible_within_budget
                          ? 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30'
                          : 'text-amber-400 bg-amber-500/10 border-amber-500/30'
                      }`}>
                        {plan.feasible_within_budget ? 'Feasible in Budget' : 'Needs Timeline / Income Shift'}
                      </span>
                    </div>

                    {plan.required_extra_monthly_saving > 0 && (
                      <p className="text-xs text-slate-400">
                        Minimum extra saving needed: <span className="font-mono font-semibold text-indigo-400">{formatINR(plan.required_extra_monthly_saving)}/mo</span>
                      </p>
                    )}

                    {plan.infeasibility_reason && (
                      <p className="text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-lg p-2.5">
                        {plan.infeasibility_reason}
                      </p>
                    )}

                    {plan.category_adjustments?.length > 0 && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {plan.category_adjustments.slice(0, 4).map((adj: any) => (
                          <div key={adj.category} className="rounded-lg bg-slate-800/40 px-3 py-2 flex justify-between text-xs">
                            <span className="text-slate-400">{adj.category}</span>
                            <span className="text-emerald-400 font-mono">−{formatINR(adj.recommended_monthly_cut)}/mo ({adj.cut_pct}%)</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {showEvidence && plan.evidence && (
                      <div className="rounded-lg bg-slate-950/50 border border-slate-800 p-3 text-xs text-slate-400 space-y-1">
                        <p className="font-medium text-slate-300">Evidence &amp; Assumptions</p>
                        <p>
                          Sources: {plan.evidence.income_record_count} income records, {plan.evidence.expense_record_count} expense records ({plan.evidence.history_months} months) · Method: {plan.evidence.simulation_method}
                        </p>
                        <p>
                          Locked essential categories: {plan.evidence.locked_categories?.join(', ') || 'None'} · Unallocated surplus: {formatINR(plan.evidence.unallocated_monthly_surplus)}/mo
                        </p>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-sm text-slate-400 py-4">
                Add a goal on the <Link href="/individual/goals" className="text-indigo-400 underline">Goals page</Link> to run reverse budget planning.
              </div>
            )}
          </div>

          <div className="card space-y-4">
            <h2 className="text-base font-semibold flex items-center gap-2">
              <Repeat size={16} className="text-amber-400" />
              Detected Recurring Outflows
            </h2>
            {decisionIntel.recurring_obligations?.recurring_items?.length > 0 ? (
              <div className="space-y-3">
                <div className="rounded-xl bg-slate-800/40 p-3 flex justify-between text-xs">
                  <span className="text-slate-400">Monthly Commitment</span>
                  <span className="font-mono font-semibold">
                    {formatINR(decisionIntel.recurring_obligations.monthly_recurring_commitment)}
                  </span>
                </div>
                {decisionIntel.recurring_obligations.recurring_items.slice(0, 4).map((item: any) => (
                  <div key={item.merchant_key} className="rounded-xl border border-slate-800/40 p-3 text-xs space-y-1">
                    <div className="flex justify-between">
                      <span className="font-medium truncate">{item.name}</span>
                      <span className="font-mono">{formatINR(item.latest_amount)}</span>
                    </div>
                    <div className="flex justify-between text-slate-400">
                      <span>{item.cadence} · {item.occurrences}x</span>
                      {item.price_hike_detected && (
                        <span className="text-amber-400">+{item.price_change_pct}% hike</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-400 py-4">
                No recurring bills detected yet (requires 2+ periodic charges).
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
