'use client';

import { useEffect, useMemo, useState } from 'react';
import { investments as investmentsApi } from '@/lib/api';
import { formatINR } from '@/lib/utils';
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer
} from 'recharts';
import { Calculator, TrendingUp, Home, Percent, Leaf } from 'lucide-react';

export default function WealthCalculatorsPage() {
  const [tab, setTab] = useState<'sip' | 'emi' | 'inflation' | 'harvest'>('sip');

  // Step-Up SIP state
  const [sipMonthly, setSipMonthly] = useState(15000);
  const [sipStepUp, setSipStepUp] = useState(10);
  const [sipReturn, setSipReturn] = useState(12);
  const [sipYears, setSipYears] = useState(15);

  // Loan EMI + Prepayment state
  const [loanAmt, setLoanAmt] = useState(4000000);
  const [loanRate, setLoanRate] = useState(8.65);
  const [loanYears, setLoanYears] = useState(20);
  const [extraPrepay, setExtraPrepay] = useState(5000);

  // Inflation state
  const [infCurrent, setInfCurrent] = useState(1000000);
  const [infRate, setInfRate] = useState(6.0);
  const [infYears, setInfYears] = useState(15);

  // Tax Harvesting (real portfolio holdings)
  const [portfolio, setPortfolio] = useState<any>(null);
  useEffect(() => {
    investmentsApi.portfolio().then(setPortfolio).catch(() => {});
  }, []);

  // ── 1. Step-Up SIP Calculation ─────────────────────────────────────────────
  const sipCalc = useMemo(() => {
    const rMonthly = sipReturn / 100 / 12;
    let totalInvested = 0;
    let corpus = 0;
    let currentSip = sipMonthly;
    const chart: any[] = [];

    for (let yr = 1; yr <= sipYears; yr++) {
      for (let m = 1; m <= 12; m++) {
        corpus = (corpus + currentSip) * (1 + rMonthly);
        totalInvested += currentSip;
      }
      chart.push({
        year: `Y${yr}`,
        invested: Math.round(totalInvested),
        corpus: Math.round(corpus),
      });
      currentSip = currentSip * (1 + sipStepUp / 100);
    }
    return {
      totalInvested: Math.round(totalInvested),
      finalCorpus: Math.round(corpus),
      wealthGain: Math.round(corpus - totalInvested),
      chart,
    };
  }, [sipMonthly, sipStepUp, sipReturn, sipYears]);

  // ── 2. EMI + Prepayment Calculation ────────────────────────────────────────
  const emiCalc = useMemo(() => {
    const r = loanRate / 100 / 12;
    const n = loanYears * 12;
    const emi = r > 0 ? (loanAmt * r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1) : loanAmt / n;

    // Baseline interest
    const baseTotalInterest = emi * n - loanAmt;

    // With extra monthly prepayment
    let bal = loanAmt;
    let monthsWithPrepay = 0;
    let interestWithPrepay = 0;
    while (bal > 1 && monthsWithPrepay < n * 2) {
      monthsWithPrepay++;
      const intM = bal * r;
      interestWithPrepay += intM;
      const pay = Math.min(bal + intM, emi + extraPrepay);
      bal = bal + intM - pay;
    }

    return {
      emi: Math.round(emi),
      baseTotalInterest: Math.round(baseTotalInterest),
      interestWithPrepay: Math.round(interestWithPrepay),
      interestSaved: Math.round(Math.max(0, baseTotalInterest - interestWithPrepay)),
      monthsSaved: Math.max(0, n - monthsWithPrepay),
      newTenureYears: (monthsWithPrepay / 12).toFixed(1),
    };
  }, [loanAmt, loanRate, loanYears, extraPrepay]);

  // ── 3. Inflation Eroder ────────────────────────────────────────────────────
  const infCalc = useMemo(() => {
    const purchasingPower = infCurrent / Math.pow(1 + infRate / 100, infYears);
    const futureEquivalent = infCurrent * Math.pow(1 + infRate / 100, infYears);
    const rule72Years = infRate > 0 ? (72 / infRate).toFixed(1) : '∞';
    return {
      purchasingPower: Math.round(purchasingPower),
      futureEquivalent: Math.round(futureEquivalent),
      rule72Years,
    };
  }, [infCurrent, infRate, infYears]);

  // ── 4. Kuvera-style LTCG ₹1.25L Tax Harvesting ─────────────────────────────
  const harvestCalc = useMemo(() => {
    const holdings = portfolio?.holdings || [];
    const equityHoldings = holdings.filter((h: any) => ['STOCKS', 'MUTUAL_FUNDS', 'ETF'].includes(h.asset_type) && h.profit_loss > 0);
    const totalUnrealizedGain = equityHoldings.reduce((s: number, h: any) => s + h.profit_loss, 0);
    const exemptionLimit = 125000;
    const harvestable = Math.min(exemptionLimit, totalUnrealizedGain);
    const estimatedTaxSaved = harvestable * 0.125; // 12.5% LTCG tax saved
    return { equityHoldings, totalUnrealizedGain, exemptionLimit, harvestable, estimatedTaxSaved };
  }, [portfolio]);

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
      <div>
        <div className="flex items-center gap-2">
          <Calculator size={22} style={{ color: 'rgb(var(--color-primary-light))' }} />
          <h1 className="text-2xl font-bold text-white">Wealth &amp; Tax Calculators</h1>
        </div>
        <p className="text-slate-400 text-sm mt-1">
          Interactive simulators for Step-Up SIPs, Home Loan Prepayment, Inflation, and ₹1.25L LTCG Tax Harvesting
        </p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'sip',       label: 'Step-Up SIP',       icon: TrendingUp },
          { id: 'emi',       label: 'EMI & Prepayment',  icon: Home },
          { id: 'inflation', label: 'Inflation Impact',  icon: Percent },
          { id: 'harvest',   label: 'LTCG Tax Harvest',  icon: Leaf },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id as any)}
              className={tab === t.id ? 'btn-primary py-2 px-4' : 'btn-secondary py-2 px-4'}
            >
              <Icon size={15} /> {t.label}
            </button>
          );
        })}
      </div>

      {/* Tab 1: Step-Up SIP */}
      {tab === 'sip' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="card space-y-4">
            <h2 className="text-base font-semibold text-white">SIP Parameters</h2>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Monthly SIP</span>
                <span className="text-white font-semibold">{formatINR(sipMonthly)}</span>
              </div>
              <input type="range" min={1000} max={200000} step={1000} value={sipMonthly} onChange={(e) => setSipMonthly(Number(e.target.value))} className="w-full accent-indigo-500" />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Annual Step-Up</span>
                <span className="text-white font-semibold">{sipStepUp}% / yr</span>
              </div>
              <input type="range" min={0} max={25} step={1} value={sipStepUp} onChange={(e) => setSipStepUp(Number(e.target.value))} className="w-full accent-indigo-500" />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Expected Return</span>
                <span className="text-white font-semibold">{sipReturn}% p.a.</span>
              </div>
              <input type="range" min={6} max={20} step={0.5} value={sipReturn} onChange={(e) => setSipReturn(Number(e.target.value))} className="w-full accent-indigo-500" />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Tenure</span>
                <span className="text-white font-semibold">{sipYears} years</span>
              </div>
              <input type="range" min={1} max={35} step={1} value={sipYears} onChange={(e) => setSipYears(Number(e.target.value))} className="w-full accent-indigo-500" />
            </div>
          </div>

          <div className="lg:col-span-2 card space-y-5">
            <div className="grid grid-cols-3 gap-4">
              <div className="p-3.5 rounded-xl bg-slate-800/60 border border-slate-700/70">
                <p className="text-xs text-slate-400">Total Invested</p>
                <p className="text-lg font-bold text-white mt-1">{formatINR(sipCalc.totalInvested, true)}</p>
              </div>
              <div className="p-3.5 rounded-xl bg-slate-800/60 border border-slate-700/70">
                <p className="text-xs text-slate-400">Wealth Gained</p>
                <p className="text-lg font-bold text-emerald-400 mt-1">{formatINR(sipCalc.wealthGain, true)}</p>
              </div>
              <div className="p-3.5 rounded-xl bg-indigo-500/15 border border-indigo-500/30">
                <p className="text-xs text-indigo-300">Projected Value</p>
                <p className="text-xl font-bold text-white mt-1">{formatINR(sipCalc.finalCorpus, true)}</p>
              </div>
            </div>

            <ResponsiveContainer width="100%" height={240}>
              <AreaChart data={sipCalc.chart} margin={{ top: 5, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgb(51,65,85)" />
                <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatINR(v, true)} tick={{ fontSize: 11 }} width={76} />
                <Tooltip formatter={(v: any) => formatINR(Number(v) || 0, true)} />
                <Area type="monotone" dataKey="corpus" name="Total Corpus" stroke="#6366f1" fill="#6366f1" fillOpacity={0.25} strokeWidth={2} />
                <Area type="monotone" dataKey="invested" name="Amount Invested" stroke="#10b981" fill="#10b981" fillOpacity={0.15} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Tab 2: EMI & Prepayment */}
      {tab === 'emi' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="card space-y-4">
            <h2 className="text-base font-semibold text-white">Loan &amp; Prepayment Inputs</h2>
            <div>
              <label className="input-label">Loan Principal (₹)</label>
              <input type="number" step="50000" className="input" value={loanAmt} onChange={(e) => setLoanAmt(Number(e.target.value) || 0)} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="input-label">Interest Rate (% p.a.)</label>
                <input type="number" step="0.05" className="input" value={loanRate} onChange={(e) => setLoanRate(Number(e.target.value) || 0)} />
              </div>
              <div>
                <label className="input-label">Tenure (Years)</label>
                <input type="number" min="1" max="35" className="input" value={loanYears} onChange={(e) => setLoanYears(Number(e.target.value) || 1)} />
              </div>
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Extra Monthly Prepayment</span>
                <span className="text-emerald-400 font-bold">{formatINR(extraPrepay)}/mo</span>
              </div>
              <input type="range" min={0} max={50000} step={1000} value={extraPrepay} onChange={(e) => setExtraPrepay(Number(e.target.value))} className="w-full accent-emerald-500" />
            </div>
          </div>

          <div className="card space-y-4">
            <h2 className="text-base font-semibold text-white">Prepayment Impact Summary</h2>
            <div className="grid grid-cols-2 gap-4">
              <div className="p-4 rounded-xl bg-slate-800/60 border border-slate-700/70">
                <p className="text-xs text-slate-400">Standard Monthly EMI</p>
                <p className="text-2xl font-bold text-white mt-1">{formatINR(emiCalc.emi)}</p>
              </div>
              <div className="p-4 rounded-xl bg-emerald-500/15 border border-emerald-500/30">
                <p className="text-xs text-emerald-300">Total Interest Saved</p>
                <p className="text-2xl font-bold text-emerald-400 mt-1">{formatINR(emiCalc.interestSaved, true)}</p>
              </div>
              <div className="p-4 rounded-xl bg-slate-800/60 border border-slate-700/70">
                <p className="text-xs text-slate-400">Time Saved</p>
                <p className="text-xl font-bold text-indigo-400 mt-1">{emiCalc.monthsSaved} months</p>
                <p className="text-xs text-slate-500">New tenure: {emiCalc.newTenureYears} yrs</p>
              </div>
              <div className="p-4 rounded-xl bg-slate-800/60 border border-slate-700/70">
                <p className="text-xs text-slate-400">Interest: Standard → Prepay</p>
                <p className="text-sm font-semibold text-slate-200 mt-1">
                  {formatINR(emiCalc.baseTotalInterest, true)} → {formatINR(emiCalc.interestWithPrepay, true)}
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Inflation Impact */}
      {tab === 'inflation' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="card space-y-4">
            <h2 className="text-base font-semibold text-white">Inflation Eroder</h2>
            <div>
              <label className="input-label">Amount Today (₹)</label>
              <input type="number" step="50000" className="input" value={infCurrent} onChange={(e) => setInfCurrent(Number(e.target.value) || 0)} />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Annual Inflation Rate</span>
                <span className="text-white font-semibold">{infRate}%</span>
              </div>
              <input type="range" min={2} max={12} step={0.5} value={infRate} onChange={(e) => setInfRate(Number(e.target.value))} className="w-full accent-amber-500" />
            </div>
            <div>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-slate-400">Years Ahead</span>
                <span className="text-white font-semibold">{infYears} years</span>
              </div>
              <input type="range" min={1} max={40} step={1} value={infYears} onChange={(e) => setInfYears(Number(e.target.value))} className="w-full accent-amber-500" />
            </div>
          </div>

          <div className="card space-y-4">
            <h2 className="text-base font-semibold text-white">Purchasing Power Analysis</h2>
            <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/25">
              <p className="text-xs text-amber-300">Purchasing power of {formatINR(infCurrent, true)} in {infYears} years</p>
              <p className="text-3xl font-bold text-amber-400 mt-1">{formatINR(infCalc.purchasingPower, true)}</p>
            </div>
            <div className="p-4 rounded-xl bg-slate-800/60 border border-slate-700/70">
              <p className="text-xs text-slate-400">Equivalent corpus needed in {infYears} years to match today&apos;s lifestyle</p>
              <p className="text-2xl font-bold text-white mt-1">{formatINR(infCalc.futureEquivalent, true)}</p>
            </div>
            <p className="text-xs text-slate-400">
              <strong>Rule of 72:</strong> At {infRate}% inflation, prices double roughly every <strong>{infCalc.rule72Years} years</strong>.
            </p>
          </div>
        </div>
      )}

      {/* Tab 4: LTCG Tax Harvesting Helper */}
      {tab === 'harvest' && (
        <div className="card space-y-5">
          <div>
            <h2 className="text-base font-semibold text-white">Indian Equity LTCG Tax Harvesting Helper (₹1.25L Exemption)</h2>
            <p className="text-xs text-slate-400 mt-1">
              Under Indian tax rules, up to ₹1,25,000 in Long-Term Capital Gains per FY is exempt from 12.5% LTCG tax. Selling and immediately re-buying resets your cost basis tax-free.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 rounded-xl bg-slate-800/60 border border-slate-700">
              <p className="text-xs text-slate-400">Unrealized Equity Gains</p>
              <p className="text-2xl font-bold text-white mt-1" data-sensitive="true">{formatINR(harvestCalc.totalUnrealizedGain)}</p>
            </div>
            <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/25">
              <p className="text-xs text-emerald-300">Harvestable Tax-Free (Max ₹1.25L)</p>
              <p className="text-2xl font-bold text-emerald-400 mt-1" data-sensitive="true">{formatINR(harvestCalc.harvestable)}</p>
            </div>
            <div className="p-4 rounded-xl bg-indigo-500/10 border border-indigo-500/25">
              <p className="text-xs text-indigo-300">Potential LTCG Tax Saved (12.5%)</p>
              <p className="text-2xl font-bold text-indigo-400 mt-1" data-sensitive="true">{formatINR(harvestCalc.estimatedTaxSaved)}</p>
            </div>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Eligible Profitable Equity / Mutual Fund Holdings</p>
            {harvestCalc.equityHoldings.length === 0 ? (
              <p className="text-sm text-slate-500">No profitable equity holdings found in your portfolio yet.</p>
            ) : (
              <div className="table-container">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Holding</th>
                      <th className="text-right">Invested</th>
                      <th className="text-right">Current Value</th>
                      <th className="text-right">Unrealized Gain</th>
                    </tr>
                  </thead>
                  <tbody>
                    {harvestCalc.equityHoldings.map((h: any) => (
                      <tr key={h._id}>
                        <td className="text-white font-medium">{h.name}</td>
                        <td className="text-right">{formatINR(h.invested_amount)}</td>
                        <td className="text-right">{formatINR(h.current_value)}</td>
                        <td className="text-right text-emerald-400 font-semibold">+{formatINR(h.profit_loss)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
