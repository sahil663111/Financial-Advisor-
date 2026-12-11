'use client';

import { useCallback, useEffect, useState } from 'react';
import { indBudgets as api } from '@/lib/api';
import { useJarvis } from '@/contexts/JarvisContext';
import { formatINR, CATEGORY_EMOJI } from '@/lib/utils';
import {
  Wallet, Plus, Trash2, ArrowUpRight, ArrowDownLeft,
  AlertTriangle, CheckCircle2, PiggyBank, X
} from 'lucide-react';

const EXPENSE_CATEGORIES = [
  'FOOD', 'TRAVEL', 'SHOPPING', 'BILLS', 'RENT', 'EMI',
  'MEDICAL', 'EDUCATION', 'ENTERTAINMENT', 'INVESTMENT', 'OTHER',
];

const POT_ICONS = ['📱', '🚗', '🎁', '✈️', '🏠', '💍', '💻', '🏥', '🪙'];
const POT_COLORS = ['#6366f1', '#10b981', '#f59e0b', '#ec4899', '#06b6d4', '#8b5cf6'];

export default function BudgetsAndPotsPage() {
  const { registerPageAdapter } = useJarvis();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<'budgets' | 'pots'>('budgets');

  // Modals
  const [showBudgetModal, setShowBudgetModal] = useState(false);
  const [budgetForm, setBudgetForm] = useState({ category: 'FOOD', monthly_limit: '', alert_threshold_pct: '80' });

  const [showPotModal, setShowPotModal] = useState(false);
  const [potForm, setPotForm] = useState({ name: '', target_amount: '', current_amount: '0', icon: '🪙', color: '#6366f1', auto_rule: '' });

  const [transferPot, setTransferPot] = useState<any>(null);
  const [transferAmt, setTransferAmt] = useState('1000');
  const [transferDir, setTransferDir] = useState<'DEPOSIT' | 'WITHDRAW'>('DEPOSIT');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res: any = await api.getAll();
      setData(res);
    } catch {}
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    return registerPageAdapter({
      pageKey: 'budgets',
      supportedActions: ['openModal', 'fillForm', 'refresh', 'getContext'],
      openModal: (modalId, prefill) => {
        if (modalId === 'add_budget') {
          if (prefill?.category || prefill?.monthly_limit) {
            setBudgetForm((p) => ({
              ...p,
              category: String(prefill.category || p.category).toUpperCase(),
              monthly_limit: String(prefill.monthly_limit || p.monthly_limit),
            }));
          }
          setShowBudgetModal(true);
          return true;
        }
        return false;
      },
      fillForm: (fields) => {
        setBudgetForm((p) => ({
          ...p,
          category: fields.category ? String(fields.category).toUpperCase() : p.category,
          monthly_limit: fields.monthly_limit ? String(fields.monthly_limit) : p.monthly_limit,
        }));
        setShowBudgetModal(true);
        return true;
      },
      refresh: load,
      getContext: () => ({ page_key: 'budgets', tab }),
    });
  }, [registerPageAdapter, load, tab]);

  const handleSaveBudget = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.upsertCategory({
      category: budgetForm.category,
      monthly_limit: parseFloat(budgetForm.monthly_limit),
      alert_threshold_pct: parseFloat(budgetForm.alert_threshold_pct) || 80,
    });
    setShowBudgetModal(false);
    setBudgetForm({ category: 'FOOD', monthly_limit: '', alert_threshold_pct: '80' });
    load();
  };

  const handleCreatePot = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createPot({
      name: potForm.name,
      target_amount: parseFloat(potForm.target_amount),
      current_amount: parseFloat(potForm.current_amount) || 0,
      icon: potForm.icon,
      color: potForm.color,
      auto_rule: potForm.auto_rule || undefined,
    });
    setShowPotModal(false);
    setPotForm({ name: '', target_amount: '', current_amount: '0', icon: '🪙', color: '#6366f1', auto_rule: '' });
    load();
  };

  const handleQuickTransfer = async (potId: string, amount: number, direction: 'DEPOSIT' | 'WITHDRAW') => {
    await api.transferPot(potId, amount, direction);
    load();
  };

  const handleCustomTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!transferPot) return;
    await api.transferPot(transferPot._id, parseFloat(transferAmt), transferDir);
    setTransferPot(null);
    load();
  };

  if (loading) {
    return (
      <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
        <div className="skeleton h-10 w-64" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {Array(4).fill(0).map((_, i) => <div key={i} className="skeleton h-28 rounded-2xl" />)}
        </div>
      </div>
    );
  }

  const summary = data?.summary || {};
  const potsSummary = data?.pots_summary || {};
  const budgets = data?.budgets || [];
  const pots = data?.pots || [];

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Wallet size={22} style={{ color: 'rgb(var(--color-primary-light))' }} />
            <h1 className="text-2xl font-bold text-white">Budgets &amp; Savings Pots</h1>
          </div>
          <p className="text-slate-400 text-sm mt-1">
            Control monthly spending limits and ring-fence money into dedicated savings pots
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button onClick={() => setShowBudgetModal(true)} className="btn-secondary">
            <Plus size={15} /> Set Category Budget
          </button>
          <button onClick={() => setShowPotModal(true)} className="btn-primary">
            <PiggyBank size={15} /> New Savings Pot
          </button>
        </div>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="metric-card">
          <p className="metric-label">Total Monthly Budget</p>
          <p className="metric-value">{formatINR(summary.total_budgeted || 0)}</p>
          <p className="text-xs text-slate-400">{summary.days_remaining || 1} days left this month</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Spent vs Limit</p>
          <p className={`metric-value ${summary.overall_utilization_pct >= 100 ? 'text-red-400' : 'text-white'}`}>
            {formatINR(summary.total_spent || 0)}
          </p>
          <p className="text-xs text-slate-400">{summary.overall_utilization_pct || 0}% utilized</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Remaining Allowance</p>
          <p className={`metric-value ${(summary.total_remaining || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
            {formatINR(summary.total_remaining || 0)}
          </p>
          <p className="text-xs text-slate-400">
            {summary.exceeded_count || 0} exceeded · {summary.warning_count || 0} near limit
          </p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Saved in Pots</p>
          <p className="metric-value text-indigo-400">{formatINR(potsSummary.total_saved || 0)}</p>
          <p className="text-xs text-slate-400">
            Across {potsSummary.count || 0} pots (Target {formatINR(potsSummary.total_target || 0, true)})
          </p>
        </div>
      </div>

      {/* View Tabs */}
      <div className="flex gap-2">
        <button
          onClick={() => setTab('budgets')}
          className={tab === 'budgets' ? 'btn-primary py-2 px-4' : 'btn-secondary py-2 px-4'}
        >
          📊 Category Budgets ({budgets.length})
        </button>
        <button
          onClick={() => setTab('pots')}
          className={tab === 'pots' ? 'btn-primary py-2 px-4' : 'btn-secondary py-2 px-4'}
        >
          🪙 Savings Pots ({pots.length})
        </button>
      </div>

      {/* Category Budgets Grid */}
      {tab === 'budgets' && (
        budgets.length === 0 ? (
          <div className="card empty-state">
            <div className="empty-icon">📊</div>
            <h3 className="text-white font-semibold mb-1">No category budgets set</h3>
            <p className="text-slate-400 text-sm mb-4">Set monthly limits for Food, Shopping, Travel, and more.</p>
            <button onClick={() => setShowBudgetModal(true)} className="btn-primary">Create Budget</button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {budgets.map((b: any) => {
              const barColor =
                b.status === 'EXCEEDED' ? '#ef4444' :
                b.status === 'WARNING' ? '#f59e0b' : '#10b981';

              return (
                <div key={b._id} className="card space-y-3">
                  <div className="flex items-start justify-between">
                    <div className="flex items-center gap-2.5">
                      <span className="text-2xl">{CATEGORY_EMOJI[b.category] || '📦'}</span>
                      <div>
                        <h3 className="text-white font-semibold text-sm">{b.category.replace(/_/g, ' ')}</h3>
                        <p className="text-xs text-slate-500">{b.tx_count} transactions this month</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      {b.status === 'EXCEEDED' ? (
                        <span className="badge-danger"><AlertTriangle size={11} className="mr-1" /> Exceeded</span>
                      ) : b.status === 'WARNING' ? (
                        <span className="badge-warning">Near Limit</span>
                      ) : (
                        <span className="badge-success"><CheckCircle2 size={11} className="mr-1" /> On Track</span>
                      )}
                      <button
                        onClick={async () => { await api.deleteCategory(b._id); load(); }}
                        className="btn-ghost p-1 text-red-400"
                        title="Delete budget"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>

                  <div className="flex justify-between text-xs">
                    <span className="text-slate-300 font-medium" data-sensitive="true">
                      {formatINR(b.spent)} spent
                    </span>
                    <span className="text-slate-400" data-sensitive="true">
                      of {formatINR(b.monthly_limit)} ({b.utilization_pct}%)
                    </span>
                  </div>

                  <div className="progress-bar h-2.5">
                    <div
                      className="progress-fill"
                      style={{ width: `${Math.min(100, b.utilization_pct)}%`, backgroundColor: barColor }}
                    />
                  </div>

                  <div className="flex justify-between items-center text-xs pt-1 border-t border-slate-800/80">
                    <span className={b.remaining >= 0 ? 'text-emerald-400' : 'text-red-400'} data-sensitive="true">
                      {b.remaining >= 0 ? `${formatINR(b.remaining)} left` : `${formatINR(Math.abs(b.remaining))} over`}
                    </span>
                    <span className="text-slate-500" data-sensitive="true">
                      Safe daily spend: <strong className="text-slate-300">{formatINR(b.daily_safe_spend)}/day</strong>
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )
      )}

      {/* Savings Pots Grid */}
      {tab === 'pots' && (
        pots.length === 0 ? (
          <div className="card empty-state">
            <div className="empty-icon">🪙</div>
            <h3 className="text-white font-semibold mb-1">No savings pots yet</h3>
            <p className="text-slate-400 text-sm mb-4">Create Jupiter-style pots to separate cash for gadgets, travel, or emergencies.</p>
            <button onClick={() => setShowPotModal(true)} className="btn-primary">Create Savings Pot</button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {pots.map((pot: any) => (
              <div key={pot._id} className="card space-y-4">
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div
                      className="w-11 h-11 rounded-xl flex items-center justify-center text-2xl"
                      style={{ backgroundColor: `${pot.color}22`, border: `1px solid ${pot.color}44` }}
                    >
                      {pot.icon}
                    </div>
                    <div>
                      <h3 className="text-white font-semibold text-sm">{pot.name}</h3>
                      {pot.auto_rule && <p className="text-[11px] text-slate-400 mt-0.5">{pot.auto_rule}</p>}
                    </div>
                  </div>
                  <button
                    onClick={async () => { await api.deletePot(pot._id); load(); }}
                    className="btn-ghost p-1 text-red-400"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>

                <div>
                  <div className="flex justify-between items-baseline mb-1.5">
                    <span className="text-xl font-bold text-white tabular-nums" data-sensitive="true">
                      {formatINR(pot.current_amount)}
                    </span>
                    <span className="text-xs text-slate-400" data-sensitive="true">
                      of {formatINR(pot.target_amount)} ({pot.progress_pct}%)
                    </span>
                  </div>
                  <div className="progress-bar h-2">
                    <div
                      className="progress-fill"
                      style={{ width: `${pot.progress_pct}%`, backgroundColor: pot.color }}
                    />
                  </div>
                </div>

                <div className="flex items-center gap-2 pt-1">
                  <button
                    onClick={() => handleQuickTransfer(pot._id, 1000, 'DEPOSIT')}
                    className="btn-secondary flex-1 justify-center py-1.5 text-xs"
                  >
                    +₹1k
                  </button>
                  <button
                    onClick={() => handleQuickTransfer(pot._id, 5000, 'DEPOSIT')}
                    className="btn-secondary flex-1 justify-center py-1.5 text-xs"
                  >
                    +₹5k
                  </button>
                  <button
                    onClick={() => { setTransferPot(pot); setTransferDir('DEPOSIT'); setTransferAmt('2000'); }}
                    className="btn-primary py-1.5 px-3 text-xs"
                  >
                    Transfer
                  </button>
                </div>
              </div>
            ))}
          </div>
        )
      )}

      {/* Set Category Budget Modal */}
      {showBudgetModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-md shadow-2xl animate-slide-in">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-white">Set Monthly Category Budget</h2>
              <button onClick={() => setShowBudgetModal(false)} className="btn-ghost p-1"><X size={16} /></button>
            </div>
            <form onSubmit={handleSaveBudget} className="space-y-4">
              <div>
                <label className="input-label">Expense Category</label>
                <select className="select" value={budgetForm.category} onChange={(e) => setBudgetForm((p) => ({ ...p, category: e.target.value }))}>
                  {EXPENSE_CATEGORIES.map((c) => <option key={c} value={c}>{CATEGORY_EMOJI[c]} {c}</option>)}
                </select>
              </div>
              <div>
                <label className="input-label">Monthly Limit (₹)</label>
                <input type="number" min="100" step="100" className="input" placeholder="10000" value={budgetForm.monthly_limit} onChange={(e) => setBudgetForm((p) => ({ ...p, monthly_limit: e.target.value }))} required />
              </div>
              <div>
                <label className="input-label">Warning Alert Threshold (%)</label>
                <input type="number" min="10" max="100" className="input" value={budgetForm.alert_threshold_pct} onChange={(e) => setBudgetForm((p) => ({ ...p, alert_threshold_pct: e.target.value }))} required />
              </div>
              <div className="flex gap-3 justify-end pt-2">
                <button type="button" onClick={() => setShowBudgetModal(false)} className="btn-secondary">Cancel</button>
                <button type="submit" className="btn-primary">Save Budget</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Create Savings Pot Modal */}
      {showPotModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-md shadow-2xl animate-slide-in">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-white">Create Savings Pot</h2>
              <button onClick={() => setShowPotModal(false)} className="btn-ghost p-1"><X size={16} /></button>
            </div>
            <form onSubmit={handleCreatePot} className="space-y-4">
              <div>
                <label className="input-label">Pot Name</label>
                <input type="text" className="input" placeholder="e.g. Goa Trip / Laptop Fund" value={potForm.name} onChange={(e) => setPotForm((p) => ({ ...p, name: e.target.value }))} required />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="input-label">Target Amount (₹)</label>
                  <input type="number" min="100" className="input" placeholder="50000" value={potForm.target_amount} onChange={(e) => setPotForm((p) => ({ ...p, target_amount: e.target.value }))} required />
                </div>
                <div>
                  <label className="input-label">Initial Deposit (₹)</label>
                  <input type="number" min="0" className="input" value={potForm.current_amount} onChange={(e) => setPotForm((p) => ({ ...p, current_amount: e.target.value }))} />
                </div>
              </div>
              <div>
                <label className="input-label">Icon &amp; Color</label>
                <div className="flex flex-wrap gap-2 mb-2">
                  {POT_ICONS.map((ic) => (
                    <button key={ic} type="button" onClick={() => setPotForm((p) => ({ ...p, icon: ic }))}
                      className={`w-9 h-9 rounded-lg border text-lg flex items-center justify-center cursor-pointer ${potForm.icon === ic ? 'border-white bg-slate-800' : 'border-slate-800 bg-slate-950'}`}>
                      {ic}
                    </button>
                  ))}
                </div>
                <div className="flex gap-2">
                  {POT_COLORS.map((col) => (
                    <button key={col} type="button" onClick={() => setPotForm((p) => ({ ...p, color: col }))}
                      className={`w-7 h-7 rounded-full border-2 cursor-pointer ${potForm.color === col ? 'border-white scale-110' : 'border-transparent'}`}
                      style={{ backgroundColor: col }} />
                  ))}
                </div>
              </div>
              <div>
                <label className="input-label">Auto-Save Rule Label (optional)</label>
                <input type="text" className="input" placeholder="₹5,000 on salary day" value={potForm.auto_rule} onChange={(e) => setPotForm((p) => ({ ...p, auto_rule: e.target.value }))} />
              </div>
              <div className="flex gap-3 justify-end pt-2">
                <button type="button" onClick={() => setShowPotModal(false)} className="btn-secondary">Cancel</button>
                <button type="submit" className="btn-primary">Create Pot</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Custom Pot Transfer Modal */}
      {transferPot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-sm shadow-2xl animate-slide-in">
            <h2 className="text-lg font-semibold text-white mb-1">{transferPot.icon} {transferPot.name}</h2>
            <p className="text-xs text-slate-400 mb-4">Current balance: {formatINR(transferPot.current_amount)}</p>
            <form onSubmit={handleCustomTransfer} className="space-y-4">
              <div className="grid grid-cols-2 gap-2">
                <button type="button" onClick={() => setTransferDir('DEPOSIT')} className={`py-2 rounded-xl text-xs font-medium flex items-center justify-center gap-1 border cursor-pointer ${transferDir === 'DEPOSIT' ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300' : 'bg-slate-800 border-slate-700 text-slate-400'}`}>
                  <ArrowDownLeft size={14} /> Deposit
                </button>
                <button type="button" onClick={() => setTransferDir('WITHDRAW')} className={`py-2 rounded-xl text-xs font-medium flex items-center justify-center gap-1 border cursor-pointer ${transferDir === 'WITHDRAW' ? 'bg-amber-500/20 border-amber-500 text-amber-300' : 'bg-slate-800 border-slate-700 text-slate-400'}`}>
                  <ArrowUpRight size={14} /> Withdraw
                </button>
              </div>
              <div>
                <label className="input-label">Amount (₹)</label>
                <input type="number" min="1" className="input" value={transferAmt} onChange={(e) => setTransferAmt(e.target.value)} required />
              </div>
              <div className="flex gap-3 justify-end">
                <button type="button" onClick={() => setTransferPot(null)} className="btn-secondary">Cancel</button>
                <button type="submit" className="btn-primary">Confirm</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
