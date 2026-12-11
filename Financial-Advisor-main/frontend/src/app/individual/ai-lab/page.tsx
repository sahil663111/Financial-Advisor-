'use client';

import { useEffect, useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  aiLab as labApi,
  indNetWorth as netWorthApi,
  personalizedPlan as planApi,
} from '@/lib/api';
import { formatINR } from '@/lib/utils';
import Wealth3DScene, { Glide3DPoint, Wealth3DItem } from '@/components/Wealth3DScene';
import {
  Boxes, Cpu, GitBranch, Sparkles, Terminal, Play, CheckCircle2,
  RotateCw, Copy, Check, Send, Loader2, ArrowRight
} from 'lucide-react';

const NLP_EXAMPLES = [
  'Spent 450 rs on Swiggy dinner via UPI yesterday',
  'Paid 2499 for JioFiber broadband bill via card',
  'Invested 15k in Nifty 50 SIP via NetBanking',
  'Received 25000 freelance payment from TechCorp',
];

const GRAPH_PROMPTS = [
  'Run a full audit of my cashflow, age-based risk allocation, business CFO metrics, and Financial Twin',
  'Can I safely withdraw ₹50,000/month from my business without risking payroll or personal goals?',
  'Check my business cashflow forecast, invoice delays, and stress-test runway',
];

type LabTab = '3d' | 'langgraph' | 'nlp' | 'mcp';

interface NetWorthAssetItem {
  label: string;
  category: string;
  amount: number;
}

interface NetWorthLiabilityItem {
  name: string;
  category: string;
  amount: number;
}

interface NetWorthData {
  summary: { net_worth: number };
  asset_breakdown?: NetWorthAssetItem[];
  liabilities?: NetWorthLiabilityItem[];
}

interface AgePlanData {
  age?: number;
  risk_appetite_score?: number;
  glide_path_curve?: Glide3DPoint[];
  profile?: { age: number };
  glide_path?: Glide3DPoint[];
}

interface ExecutionTraceStep {
  node: string;
  duration_ms: number;
  summary: string;
}

interface LangGraphResult {
  total_duration_ms: number;
  route: string;
  llm_model_used: string;
  execution_trace: ExecutionTraceStep[];
  final_advice: string;
}

interface NlpPrediction {
  category: string;
  confidence: number;
}

interface NlpParsedResult {
  intent?: string;
  amount: number | null;
  category: string;
  confidence?: number;
  payment_method?: string;
  merchant?: string;
  date_label?: string;
  tokens?: string[];
  top_predictions?: NlpPrediction[];
  nlp_engine?: string;
}

interface NlpCommitResponse {
  parsed: NlpParsedResult;
  saved_to: string;
  record_id?: string;
}

interface McpToolDef {
  name: string;
  description?: string;
}

interface McpResourceDef {
  uri: string;
}

interface McpManifest {
  server_name?: string;
  tools?: McpToolDef[];
  resources?: McpResourceDef[];
  client_config?: Record<string, unknown>;
}

interface McpOutput {
  parsed?: unknown;
  [key: string]: unknown;
}

const LAB_TABS: Array<{ id: LabTab; label: string; icon: typeof Boxes }> = [
  { id: '3d',        label: '3D Wealth Universe (Three.js)',   icon: Boxes },
  { id: 'langgraph', label: 'LangGraph Multi-Agent',           icon: GitBranch },
  { id: 'nlp',       label: 'Smart NLP Logger (spaCy)',        icon: Sparkles },
  { id: 'mcp',       label: 'MCP Server Explorer',             icon: Terminal },
];

export default function AILabPage() {
  const [tab, setTab] = useState<LabTab>('3d');

  // ── 3D Scene State ────────────────────────────────────────────────────────
  const [sceneMode, setSceneMode] = useState<'wealth' | 'glide_path'>('wealth');
  const [autoRotate, setAutoRotate] = useState(true);
  const [netWorth, setNetWorth] = useState<NetWorthData | null>(null);
  const [agePlan, setAgePlan] = useState<AgePlanData | null>(null);
  const [loading3D, setLoading3D] = useState(true);

  // ── LangGraph State ───────────────────────────────────────────────────────
  const [graphQuery, setGraphQuery] = useState(GRAPH_PROMPTS[0]);
  const [focusMode, setFocusMode] = useState('AUTO');
  const [graphRunning, setGraphRunning] = useState(false);
  const [graphResult, setGraphResult] = useState<LangGraphResult | null>(null);

  // ── NLP State ─────────────────────────────────────────────────────────────
  const [nlpText, setNlpText] = useState(NLP_EXAMPLES[0]);
  const [nlpParsed, setNlpParsed] = useState<NlpParsedResult | null>(null);
  const [nlpSavedMsg, setNlpSavedMsg] = useState('');
  const [nlpLoading, setNlpLoading] = useState(false);

  // ── MCP State ─────────────────────────────────────────────────────────────
  const [mcpManifest, setMcpManifest] = useState<McpManifest | null>(null);
  const [selectedTool, setSelectedTool] = useState<string>('');
  const [toolArgsText, setToolArgsText] = useState<string>('{}');
  const [mcpOutput, setMcpOutput] = useState<McpOutput | null>(null);
  const [mcpRunning, setMcpRunning] = useState(false);
  const [copiedCfg, setCopiedCfg] = useState(false);

  useEffect(() => {
    Promise.all([
      netWorthApi.get(0).catch(() => null),
      planApi.get().catch(() => null),
      labApi.mcpManifest().catch(() => null),
    ]).then(([nw, ap, mf]) => {
      setNetWorth((nw as NetWorthData | null) ?? null);
      setAgePlan((ap as AgePlanData | null) ?? null);
      const manifest = (mf as McpManifest | null) ?? null;
      setMcpManifest(manifest);
      if (manifest?.tools?.length) {
        setSelectedTool(manifest.tools[0].name);
      }
      setLoading3D(false);
    });
  }, []);

  const items3D: Wealth3DItem[] = useMemo(() => {
    if (!netWorth) return [];
    const list: Wealth3DItem[] = [];
    const palette = ['#6366f1', '#10b981', '#06b6d4', '#f59e0b', '#8b5cf6'];
    (netWorth.asset_breakdown || []).forEach((a: NetWorthAssetItem, idx: number) => {
      list.push({
        name: a.label,
        category: a.category,
        amount: a.amount,
        kind: 'ASSET',
        color: palette[idx % palette.length],
      });
    });
    (netWorth.liabilities || []).forEach((l: NetWorthLiabilityItem) => {
      list.push({
        name: l.name,
        category: l.category,
        amount: l.amount,
        kind: 'LIABILITY',
        color: '#ef4444',
      });
    });
    return list;
  }, [netWorth]);

  const handleRunGraph = async () => {
    if (!graphQuery.trim() || graphRunning) return;
    setGraphRunning(true);
    try {
      const res = (await labApi.runLangGraph(graphQuery, focusMode)) as LangGraphResult;
      setGraphResult(res);
    } finally {
      setGraphRunning(false);
    }
  };

  const handleParseNLP = async () => {
    if (!nlpText.trim()) return;
    setNlpLoading(true);
    setNlpSavedMsg('');
    try {
      const res = (await labApi.nlpParse(nlpText)) as NlpParsedResult;
      setNlpParsed(res);
    } finally {
      setNlpLoading(false);
    }
  };

  const handleCommitNLP = async () => {
    if (!nlpText.trim()) return;
    setNlpLoading(true);
    setNlpSavedMsg('');
    try {
      const res = (await labApi.nlpCommit(nlpText)) as NlpCommitResponse;
      setNlpParsed(res.parsed);
      setNlpSavedMsg(`Saved ₹${res.parsed.amount} to ${res.saved_to.toUpperCase()} (${res.parsed.category})`);
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Could not save';
      setNlpSavedMsg(`Error: ${msg}`);
    } finally {
      setNlpLoading(false);
    }
  };

  const handleCallMcpTool = async () => {
    if (!selectedTool) return;
    setMcpRunning(true);
    try {
      let args: Record<string, unknown> = {};
      try {
        args = JSON.parse(toolArgsText || '{}') as Record<string, unknown>;
      } catch {}
      const res = (await labApi.mcpCall(selectedTool, args)) as McpOutput;
      setMcpOutput(res);
    } finally {
      setMcpRunning(false);
    }
  };

  const handleReadResource = async (uri: string) => {
    setMcpRunning(true);
    try {
      const res = (await labApi.mcpReadResource(uri)) as McpOutput;
      setMcpOutput(res);
    } finally {
      setMcpRunning(false);
    }
  };

  const copyConfig = () => {
    if (!mcpManifest?.client_config) return;
    navigator.clipboard.writeText(JSON.stringify(mcpManifest.client_config, null, 2));
    setCopiedCfg(true);
    setTimeout(() => setCopiedCfg(false), 2000);
  };

  return (
    <div className="p-6 md:p-8 max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Boxes size={22} style={{ color: 'rgb(var(--color-primary-light))' }} />
            <h1 className="text-2xl font-bold text-white">AI, NLP, LangGraph &amp; 3D Lab</h1>
          </div>
          <p className="text-slate-400 text-sm mt-1">
            Interactive Three.js 3D wealth universe, LangChain + LangGraph multi-agent orchestration, spaCy NLP parser, and live MCP server
          </p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        {LAB_TABS.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={tab === t.id ? 'btn-primary py-2 px-4' : 'btn-secondary py-2 px-4'}
            >
              <Icon size={15} /> {t.label}
            </button>
          );
        })}
      </div>

      {/* ══ TAB 1: THREE.JS 3D VISUALIZER ══════════════════════════════════════ */}
      {tab === '3d' && (
        <div className="card space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-3">
            <div>
              <h2 className="text-base font-semibold text-white">
                {sceneMode === 'wealth' ? '3D Assets vs Liabilities Universe' : '3D Age-Risk Glide Path Landscape'}
              </h2>
              <p className="text-xs text-slate-400">
                Real-time WebGL scene built from your live Net Worth, Portfolio holdings, and Age-Based Risk curve
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => setSceneMode('wealth')}
                className={sceneMode === 'wealth' ? 'btn-primary py-1.5 px-3 text-xs' : 'btn-secondary py-1.5 px-3 text-xs'}
              >
                Wealth Pillars
              </button>
              <button
                onClick={() => setSceneMode('glide_path')}
                className={sceneMode === 'glide_path' ? 'btn-primary py-1.5 px-3 text-xs' : 'btn-secondary py-1.5 px-3 text-xs'}
              >
                3D Age Glide Path
              </button>
              <button
                onClick={() => setAutoRotate((r) => !r)}
                className="btn-secondary py-1.5 px-3 text-xs"
                title="Toggle auto-rotation"
              >
                <RotateCw size={13} className={autoRotate ? 'animate-spin' : ''} style={{ animationDuration: '6s' }} />
                {autoRotate ? 'Rotating' : 'Paused'}
              </button>
            </div>
          </div>

          {loading3D ? (
            <div className="skeleton h-[430px] rounded-2xl" />
          ) : (
            <Wealth3DScene
              mode={sceneMode}
              items={items3D}
              glideCurve={agePlan?.glide_path_curve || []}
              currentAge={agePlan?.age || 32}
              autoRotate={autoRotate}
            />
          )}

          {netWorth && (
            <div className="grid grid-cols-3 gap-4 pt-1">
              <div className="p-3 rounded-xl bg-slate-800/60 border border-slate-800">
                <p className="text-xs text-slate-400">Net Worth Core</p>
                <p className="text-lg font-bold text-emerald-400" data-sensitive="true">{formatINR(netWorth.summary.net_worth, true)}</p>
              </div>
              <div className="p-3 rounded-xl bg-slate-800/60 border border-slate-800">
                <p className="text-xs text-slate-400">3D Asset Nodes</p>
                <p className="text-lg font-bold text-white">{items3D.filter((i) => i.kind === 'ASSET').length} buckets</p>
              </div>
              <div className="p-3 rounded-xl bg-slate-800/60 border border-slate-800">
                <p className="text-xs text-slate-400">Age Risk Highlight</p>
                <p className="text-lg font-bold text-amber-400">Age {agePlan?.age || 32} ({agePlan?.risk_appetite_score || 80}/100)</p>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ══ TAB 2: LANGCHAIN + LANGGRAPH MULTI-AGENT ═══════════════════════════ */}
      {tab === 'langgraph' && (
        <div className="space-y-6">
          <div className="card space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <h2 className="text-base font-semibold text-white">LangGraph Multi-Agent Orchestrator</h2>
                <p className="text-xs text-slate-400">
                  Conditional `StateGraph` routing across Cashflow, Portfolio/Age, and Tax/Credit agents, synthesized via LangChain `ChatOpenAI`
                </p>
              </div>
              <select
                value={focusMode}
                onChange={(e) => setFocusMode(e.target.value)}
                className="select w-44 py-2 text-xs"
              >
                <option value="AUTO">Route: Auto-Detect</option>
                <option value="FULL">Route: Full All Agents</option>
                <option value="CASHFLOW">Route: Cashflow &amp; Budgets</option>
                <option value="PORTFOLIO">Route: Portfolio &amp; Age</option>
                <option value="TAX_CREDIT">Route: Credit &amp; Health</option>
                <option value="BUSINESS">Route: Business CFO &amp; ML</option>
                <option value="TWIN">Route: Personal–Business Twin</option>
              </select>
            </div>

            <div className="flex flex-wrap gap-2">
              {GRAPH_PROMPTS.map((q) => (
                <button
                  key={q}
                  onClick={() => setGraphQuery(q)}
                  className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-slate-300 hover:text-white cursor-pointer"
                >
                  {q}
                </button>
              ))}
            </div>

            <div className="flex gap-3">
              <input
                type="text"
                value={graphQuery}
                onChange={(e) => setGraphQuery(e.target.value)}
                placeholder="Ask the multi-agent financial graph..."
                className="input flex-1"
              />
              <button onClick={handleRunGraph} disabled={graphRunning} className="btn-primary shrink-0">
                {graphRunning ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
                {graphRunning ? 'Running Graph...' : 'Run LangGraph'}
              </button>
            </div>
          </div>

          {/* Graph Topology + Execution Trace */}
          {graphResult && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="card space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white">Executed StateGraph Trace</h3>
                  <span className="badge-info">{graphResult.total_duration_ms} ms</span>
                </div>
                <p className="text-xs text-slate-400">
                  Selected Route: <strong className="text-indigo-400">{graphResult.route}</strong> · Model: {graphResult.llm_model_used}
                </p>

                <div className="space-y-2 pt-1">
                  {graphResult.execution_trace.map((step: ExecutionTraceStep, i: number) => (
                    <div key={i} className="p-3 rounded-xl bg-slate-800/60 border border-emerald-500/30 space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-mono font-semibold text-emerald-400 flex items-center gap-1.5">
                          <CheckCircle2 size={13} /> {step.node}
                        </span>
                        <span className="text-slate-400">{step.duration_ms} ms</span>
                      </div>
                      <p className="text-[11px] text-slate-300">{step.summary}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="lg:col-span-2 card space-y-3">
                <h3 className="text-sm font-semibold text-white">Synthesized Multi-Agent Strategy</h3>
                <div className="prose prose-invert prose-sm max-w-none text-slate-200">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{graphResult.final_advice}</ReactMarkdown>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ══ TAB 3: SMART NLP PARSER (spaCy + TF-IDF) ═══════════════════════════ */}
      {tab === 'nlp' && (
        <div className="card space-y-5">
          <div>
            <h2 className="text-base font-semibold text-white">Natural Language Expense &amp; Income Parser (spaCy + scikit-learn TF-IDF)</h2>
            <p className="text-xs text-slate-400 mt-1">
              Type a plain-English Indian financial sentence — extracts amount (`₹`, `k`, `L`), merchant, payment mode, date, and predicts category confidence
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {NLP_EXAMPLES.map((ex) => (
              <button
                key={ex}
                onClick={() => setNlpText(ex)}
                className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-slate-300 hover:text-white cursor-pointer"
              >
                {ex}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap gap-3">
            <input
              type="text"
              value={nlpText}
              onChange={(e) => setNlpText(e.target.value)}
              placeholder="e.g. Paid 650 rs for Uber airport ride via UPI yesterday"
              className="input flex-1 min-w-[260px]"
            />
            <button onClick={handleParseNLP} disabled={nlpLoading} className="btn-secondary">
              <Cpu size={15} /> Inspect NLP Entities
            </button>
            <button onClick={handleCommitNLP} disabled={nlpLoading} className="btn-primary">
              <Send size={15} /> Parse &amp; Log to DB
            </button>
          </div>

          {nlpSavedMsg && (
            <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-medium">
              ✅ {nlpSavedMsg}
            </div>
          )}

          {nlpParsed && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 pt-2">
              <div className="p-4 rounded-xl bg-slate-800/50 border border-slate-700/70 space-y-3">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Extracted Entities &amp; Intent</p>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div><span className="text-slate-500">Intent:</span> <strong className="text-indigo-400">{nlpParsed.intent || 'EXPENSE'}</strong></div>
                  <div><span className="text-slate-500">Amount:</span> <strong className="text-white">{nlpParsed.amount ? formatINR(nlpParsed.amount) : 'None'}</strong></div>
                  <div><span className="text-slate-500">Category:</span> <strong className="text-emerald-400">{nlpParsed.category} ({Math.round((nlpParsed.confidence ?? 0) * 100)}%)</strong></div>
                  <div><span className="text-slate-500">Payment:</span> <strong className="text-white">{nlpParsed.payment_method || 'UPI'}</strong></div>
                  <div><span className="text-slate-500">Merchant:</span> <strong className="text-white">{nlpParsed.merchant || 'General'}</strong></div>
                  <div><span className="text-slate-500">Date:</span> <strong className="text-white">{nlpParsed.date_label || 'Today'}</strong></div>
                </div>

                <div>
                  <p className="text-[11px] text-slate-500 mb-1.5">spaCy Tokens ({(nlpParsed.tokens || []).length})</p>
                  <div className="flex flex-wrap gap-1.5">
                    {(nlpParsed.tokens || []).map((tok: string, i: number) => (
                      <span key={i} className="px-2 py-0.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-300">
                        {tok}
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              <div className="p-4 rounded-xl bg-slate-800/50 border border-slate-700/70 space-y-3">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">TF-IDF Top-3 Category Probabilities</p>
                <div className="space-y-2.5">
                  {(nlpParsed.top_predictions || []).map((pred: NlpPrediction) => (
                    <div key={pred.category} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="text-slate-200 font-medium">{pred.category}</span>
                        <span className="text-slate-400">{Math.round(pred.confidence * 100)}%</span>
                      </div>
                      <div className="progress-bar">
                        <div className="progress-fill bg-indigo-500" style={{ width: `${Math.min(100, pred.confidence * 100)}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
                <p className="text-[11px] text-slate-500 pt-1">Engine: {nlpParsed.nlp_engine}</p>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ══ TAB 4: MCP SERVER EXPLORER ═════════════════════════════════════════ */}
      {tab === 'mcp' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="card space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold text-white">Live MCP Server ({mcpManifest?.server_name || 'ai-financial-os'})</h2>
                <p className="text-xs text-slate-400">Model Context Protocol v2 tools &amp; resources callable in-app or via stdio</p>
              </div>
              <span className="badge-success">MCP 2.x Ready</span>
            </div>

            <div>
              <label className="input-label">Select MCP Tool ({mcpManifest?.tools?.length || 0})</label>
              <select
                className="select"
                value={selectedTool}
                onChange={(e) => {
                  setSelectedTool(e.target.value);
                  if (e.target.value === 'parse_financial_nlp_command') {
                    setToolArgsText('{"text": "Spent 1200 on BigBasket groceries via UPI"}');
                  } else if (e.target.value === 'get_age_based_glide_path_plan') {
                    setToolArgsText('{"age": 35}');
                  } else {
                    setToolArgsText('{}');
                  }
                }}
              >
                {(mcpManifest?.tools || []).map((t: McpToolDef) => (
                  <option key={t.name} value={t.name}>{t.name}</option>
                ))}
              </select>
              <p className="text-xs text-slate-400 mt-1.5">
                {mcpManifest?.tools?.find((t: McpToolDef) => t.name === selectedTool)?.description}
              </p>
            </div>

            <div>
              <label className="input-label">Tool Arguments (JSON)</label>
              <textarea
                rows={3}
                className="input font-mono text-xs"
                value={toolArgsText}
                onChange={(e) => setToolArgsText(e.target.value)}
              />
            </div>

            <button onClick={handleCallMcpTool} disabled={mcpRunning} className="btn-primary">
              {mcpRunning ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
              Invoke MCP Tool
            </button>

            {/* MCP Resources */}
            <div className="pt-2 border-t border-slate-800 space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Registered MCP Resources</p>
              <div className="flex flex-wrap gap-2">
                {(mcpManifest?.resources || []).map((r: McpResourceDef) => (
                  <button
                    key={r.uri}
                    onClick={() => handleReadResource(r.uri)}
                    className="btn-secondary py-1.5 px-3 text-xs font-mono"
                  >
                    {r.uri} <ArrowRight size={11} />
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="card space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">MCP Response / Client Config</h3>
              <button onClick={copyConfig} className="btn-secondary py-1 px-2.5 text-xs">
                {copiedCfg ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
                {copiedCfg ? 'Copied mcp.json' : 'Copy mcp.json'}
              </button>
            </div>

            {mcpOutput ? (
              <pre className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 text-xs font-mono text-emerald-300 overflow-x-auto max-h-72">
                {JSON.stringify(mcpOutput.parsed || mcpOutput, null, 2)}
              </pre>
            ) : (
              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-400">
                Invoke an MCP tool or click a resource URI to inspect live protocol output.
              </div>
            )}

            <div>
              <p className="text-xs font-semibold text-slate-400 mb-1.5">Connect Claude Desktop / Cursor / Antigravity (`mcp.json`)</p>
              <pre className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-[11px] font-mono text-indigo-300 overflow-x-auto">
                {JSON.stringify(mcpManifest?.client_config || {}, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
