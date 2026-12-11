'use client';

import { useCallback, useEffect, useState } from 'react';
import { indSubscriptions as api } from '@/lib/api';
import { useJarvis } from '@/contexts/JarvisContext';
import { formatINR, formatDate, CATEGORY_EMOJI } from '@/lib/utils';
import {
  Repeat, Plus, Trash2, CheckCircle, CalendarClock,
  PauseCircle, PlayCircle, X
} from 'lucide-react';

const CATEGORIES = ['BILLS', 'ENTERTAINMENT', 'SHOPPING', 'EDUCATION', 'MEDICAL', 'INVESTMENT', 'RENT', 'OTHER'];

export default function SubscriptionsPage() {
  const { registerPageAdapter } = useJarvis();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState({
    name: '',
    amount: '',
    category: 'BILLS',
    billing_cycle: 'MONTHLY',
    next_due_date: new Date().toISOString().split('T')[0],
    payment_method: 'UPI',
    auto_pay: true,
    notes: '',
  });
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res: any = await api.list();
      setData(res);
    } catch {}
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    return registerPageAdapter({
      pageKey: 'subscriptions',
      supportedActions: ['openModal', 'fillForm', 'refresh', 'getContext'],
      openModal: (modalId) => {
        if (modalId === 'add_subscription') {
          setShowModal(true);
          return true;
        }
        return false;
      },
      fillForm: (fields) => {
        setForm((p) => ({
          ...p,
          name: fields.name ? String(fields.name) : p.name,
          amount: fields.amount ? String(fields.amount) : p.amount,
        }));
        setShowModal(true);
        return true;
      },
      refresh: load,
      getContext: () => ({ page_key: 'subscriptions' }),
    });
  }, [registerPageAdapter, load]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.create({
        ...form,
        amount: parseFloat(form.amount),
        next_due_date: new Date(form.next_due_date).toISOString(),
        is_active: true,
      });
      setShowModal(false);
      setForm({
        name: '', amount: '', category: 'BILLS', billing_cycle: 'MONTHLY',
        next_due_date: new Date().toISOString().split('T')[0],
        payment_method: 'UPI', auto_pay: true, notes: '',
      });
      load();
    } finally {
      setSaving(false);
    }
  };

  const handleMarkPaid = async (id: string) => {
    await api.markPaid(id);
    load();
  };

  const handleToggleActive = async (item: any) => {
    await api.update(item._id, {
      name: item.name,
      amount: item.amount,
      category: item.category,
      billing_cycle: item.billing_cycle,
      next_due_date: item.next_due_date,
      payment_method: item.payment_method,
      auto_pay: item.auto_pay,
      is_active: !item.is_active,
      notes: item.notes,
    });
    load();
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Remove this recurring subscription?')) return;
    await api.delete(id);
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
  const items = data?.items || [];

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Repeat size={22} style={{ color: 'rgb(var(--color-primary-light))' }} />
            <h1 className="text-2xl font-bold text-white">Bills &amp; Subscriptions</h1>
          </div>
          <p className="text-slate-400 text-sm mt-1">
            Track recurring bills, OTT memberships, insurance renewals, and log payments in one click
          </p>
        </div>
        <button onClick={() => setShowModal(true)} className="btn-primary">
          <Plus size={16} /> Add Recurring Bill
        </button>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="metric-card">
          <p className="metric-label">Monthly Burn</p>
          <p className="metric-value text-white">{formatINR(summary.monthly_burn || 0)}</p>
          <p className="text-xs text-slate-400">Normalized monthly cost</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Annualized Cost</p>
          <p className="metric-value text-indigo-400">{formatINR(summary.annual_cost || 0)}</p>
          <p className="text-xs text-slate-400">Total yearly commitment</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Due in Next 7 Days</p>
          <p className="metric-value text-amber-400">{formatINR(summary.upcoming_7_days_amount || 0)}</p>
          <p className="text-xs text-slate-400">{summary.upcoming_7_days_count || 0} bills upcoming</p>
        </div>
        <div className="metric-card">
          <p className="metric-label">Active Subscriptions</p>
          <p className="metric-value text-emerald-400">{summary.active_count || 0}</p>
          <p className="text-xs text-slate-400">{summary.paused_count || 0} paused</p>
        </div>
      </div>

      {/* Upcoming Banner */}
      {data?.upcoming?.length > 0 && (
        <div className="card border-amber-500/25 bg-amber-500/5">
          <div className="flex items-center gap-2 mb-3">
            <CalendarClock size={16} className="text-amber-400" />
            <h2 className="text-sm font-semibold text-amber-300">Upcoming Due Within 7 Days</h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {data.upcoming.map((u: any) => (
              <div key={u._id} className="flex items-center justify-between p-3 rounded-xl bg-slate-900/90 border border-slate-800">
                <div>
                  <p className="text-sm font-semibold text-white">{u.name}</p>
                  <p className="text-xs text-slate-400">
                    Due {formatDate(u.next_due_date)} ({u.days_until_due < 0 ? `${Math.abs(u.days_until_due)}d overdue` : `in ${u.days_until_due}d`})
                  </p>
                </div>
                <div className="flex items-center gap-2.5">
                  <span className="text-sm font-bold text-white" data-sensitive="true">{formatINR(u.amount)}</span>
                  <button onClick={() => handleMarkPaid(u._id)} className="btn-primary py-1.5 px-3 text-xs">
                    Mark Paid
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* All Subscriptions Table */}
      <div className="card p-0 overflow-hidden">
        {items.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">🔁</div>
            <h3 className="text-white font-semibold mb-1">No recurring bills tracked yet</h3>
            <p className="text-slate-400 text-sm mb-4">Add Netflix, Wi-Fi, Gym, SIPs, or insurance to never miss a renewal.</p>
            <button onClick={() => setShowModal(true)} className="btn-primary">Add First Subscription</button>
          </div>
        ) : (
          <div className="table-container border-0">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Cycle</th>
                  <th>Next Due</th>
                  <th className="text-right">Bill Amount</th>
                  <th className="text-right">Monthly Eq.</th>
                  <th>Status</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item: any) => (
                  <tr key={item._id} className={!item.is_active ? 'opacity-50' : ''}>
                    <td>
                      <div className="flex items-center gap-2.5">
                        <span className="text-lg">{CATEGORY_EMOJI[item.category] || '🔁'}</span>
                        <div>
                          <p className="text-white font-medium text-sm">{item.name}</p>
                          <p className="text-xs text-slate-500">{item.payment_method} {item.auto_pay ? '· AutoPay' : ''}</p>
                        </div>
                      </div>
                    </td>
                    <td><span className="badge-neutral">{item.billing_cycle}</span></td>
                    <td>
                      <p className="text-xs text-slate-300">{formatDate(item.next_due_date)}</p>
                      {item.is_active && (
                        <p className={`text-[11px] ${item.is_overdue ? 'text-red-400' : item.is_due_soon ? 'text-amber-400' : 'text-slate-500'}`}>
                          {item.days_until_due < 0 ? `${Math.abs(item.days_until_due)}d overdue` : `in ${item.days_until_due}d`}
                        </p>
                      )}
                    </td>
                    <td className="text-right font-semibold text-white" data-sensitive="true">{formatINR(item.amount)}</td>
                    <td className="text-right text-slate-400 text-xs" data-sensitive="true">{formatINR(item.monthly_equivalent)}/mo</td>
                    <td>
                      {item.is_active ? <span className="badge-success">Active</span> : <span className="badge-neutral">Paused</span>}
                    </td>
                    <td>
                      <div className="flex items-center justify-end gap-1">
                        {item.is_active && (
                          <button
                            onClick={() => handleMarkPaid(item._id)}
                            title="Log payment into Expenses & advance due date"
                            className="btn-ghost p-1.5 text-emerald-400"
                          >
                            <CheckCircle size={15} />
                          </button>
                        )}
                        <button
                          onClick={() => handleToggleActive(item)}
                          title={item.is_active ? 'Pause subscription' : 'Resume subscription'}
                          className="btn-ghost p-1.5"
                        >
                          {item.is_active ? <PauseCircle size={15} /> : <PlayCircle size={15} />}
                        </button>
                        <button
                          onClick={() => handleDelete(item._id)}
                          className="btn-ghost p-1.5 text-red-400"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-md shadow-2xl animate-slide-in">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-white">Add Recurring Bill / Subscription</h2>
              <button onClick={() => setShowModal(false)} className="btn-ghost p-1"><X size={16} /></button>
            </div>
            <form onSubmit={handleAdd} className="space-y-4">
              <div>
                <label className="input-label">Name</label>
                <input type="text" className="input" placeholder="e.g. JioFiber / Netflix / Health Insurance" value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} required />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="input-label">Amount (₹)</label>
                  <input type="number" min="1" step="0.01" className="input" value={form.amount} onChange={(e) => setForm((p) => ({ ...p, amount: e.target.value }))} required />
                </div>
                <div>
                  <label className="input-label">Cycle</label>
                  <select className="select" value={form.billing_cycle} onChange={(e) => setForm((p) => ({ ...p, billing_cycle: e.target.value }))}>
                    <option value="MONTHLY">Monthly</option>
                    <option value="QUARTERLY">Quarterly</option>
                    <option value="YEARLY">Yearly</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="input-label">Category</label>
                  <select className="select" value={form.category} onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))}>
                    {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div>
                  <label className="input-label">Next Due Date</label>
                  <input type="date" className="input" value={form.next_due_date} onChange={(e) => setForm((p) => ({ ...p, next_due_date: e.target.value }))} required />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 items-center">
                <div>
                  <label className="input-label">Payment Method</label>
                  <select className="select" value={form.payment_method} onChange={(e) => setForm((p) => ({ ...p, payment_method: e.target.value }))}>
                    <option value="UPI">UPI</option>
                    <option value="CARD">Card</option>
                    <option value="NETBANKING">NetBanking</option>
                  </select>
                </div>
                <label className="flex items-center gap-2 pt-5 text-sm text-slate-300 cursor-pointer">
                  <input type="checkbox" checked={form.auto_pay} onChange={(e) => setForm((p) => ({ ...p, auto_pay: e.target.checked }))} className="w-4 h-4 accent-indigo-500" />
                  Auto-Pay Enabled
                </label>
              </div>
              <div className="flex gap-3 justify-end pt-2">
                <button type="button" onClick={() => setShowModal(false)} className="btn-secondary">Cancel</button>
                <button type="submit" disabled={saving} className="btn-primary">{saving ? 'Saving...' : 'Save Bill'}</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
