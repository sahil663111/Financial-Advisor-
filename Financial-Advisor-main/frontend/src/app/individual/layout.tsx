'use client';

import { useState, useEffect, useMemo } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import Link from 'next/link';
import { useAuth } from '@/contexts/AuthContext';
import {
  useTheme, ACCENT_PALETTES, AccentTheme, SurfaceStyle, DensityMode
} from '@/contexts/ThemeContext';
import {
  LayoutDashboard, TrendingUp, CreditCard, Receipt, PieChart,
  Target, Sunset, Heart, Bot, Building2, Users, FileText,
  ShoppingCart, BarChart3, LogOut, Menu, X, Briefcase, Wallet,
  Compass, Repeat, Landmark, Calculator, Palette, Eye, EyeOff,
  Search, PanelLeftClose, PanelLeftOpen, Plus, Sparkles, Check,
  Boxes, Activity, Sun, Moon, GitMerge, ShieldCheck, Mic
} from 'lucide-react';

const INDIVIDUAL_NAV = [
  {
    label: 'Overview',
    defaultHref: '/individual/dashboard',
    items: [
      { href: '/individual/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
      { href: '/individual/net-worth', icon: Landmark,        label: 'Net Worth & Debt' },
    ],
  },
  {
    label: 'Money',
    defaultHref: '/individual/expenses',
    items: [
      { href: '/individual/income',             icon: TrendingUp, label: 'Income' },
      { href: '/individual/expenses',           icon: Receipt,    label: 'Expenses' },
      { href: '/individual/expenses/analytics', icon: BarChart3,  label: 'Spending Analytics' },
      { href: '/individual/budgets',            icon: Wallet,     label: 'Budgets & Pots' },
      { href: '/individual/subscriptions',      icon: Repeat,     label: 'Bills & Subscriptions' },
    ],
  },
  {
    label: 'Investments',
    defaultHref: '/individual/investments/portfolio',
    items: [
      { href: '/individual/investments/portfolio',   icon: PieChart,   label: 'Portfolio' },
      { href: '/individual/investments/performance', icon: TrendingUp, label: 'Performance' },
    ],
  },
  {
    label: 'Planning',
    defaultHref: '/individual/personalized-plan',
    items: [
      { href: '/individual/personalized-plan', icon: Compass,    label: 'Age-Based Plan' },
      { href: '/individual/simulations',       icon: Activity,   label: 'FIRE & Stress Lab' },
      { href: '/individual/calculators',       icon: Calculator, label: 'Wealth Calculators' },
      { href: '/individual/credit',            icon: CreditCard, label: 'Credit Health' },
      { href: '/individual/tax',               icon: FileText,   label: 'Tax Planner' },
      { href: '/individual/goals',             icon: Target,     label: 'Goals' },
      { href: '/individual/retirement',        icon: Sunset,     label: 'Retirement' },
    ],
  },
  {
    label: 'Insights',
    defaultHref: '/individual/ai-lab',
    items: [
      { href: '/individual/financial-health', icon: Heart,       label: 'Financial Health' },
      { href: '/individual/twin',             icon: GitMerge,    label: 'Financial Twin' },
      { href: '/individual/ai-advisor',       icon: Bot,         label: 'AI Advisor' },
      { href: '/individual/avatar',           icon: Mic,         label: '3D Financial Avatar' },
      { href: '/individual/ai-lab',           icon: Boxes,       label: 'AI, MCP & 3D Lab' },
      { href: '/individual/security',         icon: ShieldCheck, label: 'Security & Sessions' },
    ],
  },
];

const RAIL_SHORTCUTS = [
  { href: '/individual/dashboard',             icon: LayoutDashboard, label: 'Dashboard' },
  { href: '/individual/net-worth',             icon: Landmark,        label: 'Net Worth & Debt' },
  { href: '/individual/expenses',              icon: Receipt,         label: 'Expenses' },
  { href: '/individual/budgets',               icon: Wallet,          label: 'Budgets & Pots' },
  { href: '/individual/investments/portfolio', icon: PieChart,        label: 'Portfolio' },
  { href: '/individual/personalized-plan',     icon: Compass,         label: 'Age-Based Plan' },
  { href: '/individual/simulations',           icon: Activity,        label: 'FIRE & Stress Lab' },
  { href: '/individual/avatar',                icon: Mic,             label: '3D Financial Avatar' },
  { href: '/individual/ai-lab',                icon: Boxes,           label: 'AI, MCP & 3D Lab' },
];

const BUSINESS_NAV = [
  {
    label: 'Business',
    defaultHref: '/business/dashboard',
    items: [
      { href: '/business/dashboard',  icon: LayoutDashboard, label: 'Dashboard' },
      { href: '/business/profile',    icon: Building2,       label: 'Company Profile' },
      { href: '/business/accounting', icon: Wallet,          label: 'Accounting' },
      { href: '/business/customers',  icon: Users,           label: 'Customers' },
      { href: '/business/vendors',    icon: Briefcase,       label: 'Vendors' },
      { href: '/business/invoices',   icon: FileText,        label: 'Invoices' },
      { href: '/business/expenses',   icon: ShoppingCart,    label: 'Expenses' },
      { href: '/business/reports',    icon: BarChart3,       label: 'Reports' },
      { href: '/business/ai-cfo',     icon: Bot,             label: 'AI CFO' },
    ],
  },
];

function ThemeCustomizerModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const {
    colorMode, setColorMode,
    accent, surface, density, privacyMode,
    setAccent, setSurface, setDensity, togglePrivacyMode,
  } = useTheme();

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
      <div className="card w-full max-w-md shadow-2xl space-y-5 animate-slide-in">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Palette size={18} style={{ color: 'rgb(var(--color-primary))' }} />
            <h2 className="text-base font-semibold text-white">Customize Appearance</h2>
          </div>
          <button onClick={onClose} className="btn-ghost p-1"><X size={16} /></button>
        </div>

        {/* Light / Dark Mode */}
        <div>
          <p className="input-label">Theme Mode</p>
          <div className="grid grid-cols-2 gap-2">
            <button
              onClick={() => setColorMode('light')}
              className={`flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl border text-xs font-semibold transition-all cursor-pointer ${
                colorMode === 'light'
                  ? 'border-zinc-900 bg-zinc-900 text-white keep-white'
                  : 'border-slate-700 text-slate-400 hover:text-white'
              }`}
            >
              <Sun size={14} /> Crisp Light (Finexy)
            </button>
            <button
              onClick={() => setColorMode('dark')}
              className={`flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl border text-xs font-semibold transition-all cursor-pointer ${
                colorMode === 'dark'
                  ? 'border-indigo-500 bg-indigo-600 text-white keep-white'
                  : 'border-slate-200 text-slate-500 hover:text-slate-800'
              }`}
            >
              <Moon size={14} /> Dark Slate
            </button>
          </div>
        </div>

        {/* Accent Color */}
        <div>
          <p className="input-label">Accent Color</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {(Object.keys(ACCENT_PALETTES) as AccentTheme[]).map((key) => {
              const pal = ACCENT_PALETTES[key];
              const active = accent === key;
              return (
                <button
                  key={key}
                  onClick={() => setAccent(key)}
                  className={`flex items-center gap-1.5 px-2.5 py-2 rounded-xl border text-xs font-medium transition-all cursor-pointer ${
                    active
                      ? 'border-current bg-slate-800/15 font-semibold'
                      : 'border-slate-700/30 opacity-75 hover:opacity-100'
                  }`}
                >
                  <span className="w-3.5 h-3.5 rounded-full shrink-0 flex items-center justify-center" style={{ backgroundColor: pal.hex }}>
                    {active && <Check size={9} className="text-white keep-white" />}
                  </span>
                  <span className="truncate">{pal.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Dark Surface Style */}
        {colorMode === 'dark' && (
          <div>
            <p className="input-label">Dark Surface Style</p>
            <div className="grid grid-cols-3 gap-2">
              {([
                { id: 'glass',    label: 'Glass Glow', desc: 'Translucent blur' },
                { id: 'midnight', label: 'Midnight',   desc: 'Crisp slate' },
                { id: 'obsidian', label: 'Obsidian',   desc: 'High contrast' },
              ] as { id: SurfaceStyle; label: string; desc: string }[]).map((s) => (
                <button
                  key={s.id}
                  onClick={() => setSurface(s.id)}
                  className={`p-2.5 rounded-xl border text-left transition-all cursor-pointer ${
                    surface === s.id ? 'border-white/40 bg-slate-800 text-white' : 'border-slate-800 text-slate-400'
                  }`}
                >
                  <p className="text-xs font-semibold">{s.label}</p>
                  <p className="text-[10px] text-slate-500 mt-0.5">{s.desc}</p>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Layout Density */}
        <div>
          <p className="input-label">Layout Density</p>
          <div className="grid grid-cols-2 gap-2">
            {([
              { id: 'comfortable', label: 'Comfortable' },
              { id: 'compact',     label: 'Compact' },
            ] as { id: DensityMode; label: string }[]).map((d) => (
              <button
                key={d.id}
                onClick={() => setDensity(d.id)}
                className={`py-2 px-3 rounded-xl border text-xs font-medium transition-all cursor-pointer ${
                  density === d.id
                    ? 'border-current bg-slate-800/10 font-semibold'
                    : 'border-slate-700/30 opacity-75'
                }`}
              >
                {d.label}
              </button>
            ))}
          </div>
        </div>

        {/* Privacy Mode */}
        <label className="flex items-center justify-between p-3.5 rounded-xl bg-slate-800/60 border border-slate-700/80 cursor-pointer">
          <div>
            <p className="text-sm font-medium text-white">Privacy Mode (Blur Balances)</p>
            <p className="text-xs text-slate-400">Mask ₹ figures until you hover over them</p>
          </div>
          <input
            type="checkbox"
            checked={privacyMode}
            onChange={togglePrivacyMode}
            className="w-4 h-4 accent-orange-500"
          />
        </label>

        <div className="flex justify-end">
          <button onClick={onClose} className="btn-primary">Done</button>
        </div>
      </div>
    </div>
  );
}

function CommandPaletteModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const [query, setQuery] = useState('');

  const allItems = useMemo(() => {
    const navItems = INDIVIDUAL_NAV.flatMap((g) =>
      g.items.map((i) => ({ ...i, group: g.label }))
    );
    return [
      ...navItems,
      { href: '/business/dashboard', icon: Building2, label: 'Switch to Business Portal', group: 'Workspace' },
    ];
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return allItems;
    return allItems.filter(
      (i) => i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q)
    );
  }, [query, allItems]);

  useEffect(() => {
    if (!open) setQuery('');
  }, [open]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-20 p-4 bg-black/60 backdrop-blur-sm" onClick={onClose}>
      <div
        className="card w-full max-w-lg shadow-2xl overflow-hidden animate-slide-in p-0"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-800">
          <Search size={16} className="text-slate-400" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to page or tool (e.g. FIRE, Budgets, Net Worth, 3D Lab)..."
            className="flex-1 bg-transparent text-sm focus:outline-none"
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose();
              if (e.key === 'Enter' && filtered[0]) {
                router.push(filtered[0].href);
                onClose();
              }
            }}
          />
          <kbd className="text-[10px] text-slate-400 bg-slate-800/40 px-1.5 py-0.5 rounded">ESC</kbd>
        </div>

        <div className="max-h-80 overflow-y-auto p-2 space-y-0.5">
          {filtered.length === 0 ? (
            <p className="text-slate-400 text-xs text-center py-6">No matching pages found</p>
          ) : (
            filtered.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.href}
                  onClick={() => {
                    router.push(item.href);
                    onClose();
                  }}
                  className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-left text-sm hover:bg-slate-800/20 transition-colors cursor-pointer"
                >
                  <span className="flex items-center gap-3 font-medium">
                    <Icon size={15} className="text-slate-400" />
                    {item.label}
                  </span>
                  <span className="text-[11px] text-slate-400">{item.group}</span>
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const { colorMode, toggleColorMode, privacyMode, togglePrivacyMode } = useTheme();
  const router = useRouter();
  const pathname = usePathname();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [expandedSidebar, setExpandedSidebar] = useState(false);
  const [themeModalOpen, setThemeModalOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);

  const isLight = colorMode === 'light';
  const section: 'individual' | 'business' = pathname.startsWith('/business') ? 'business' : 'individual';

  const activeGroup = useMemo(() => {
    const nav = section === 'individual' ? INDIVIDUAL_NAV : BUSINESS_NAV;
    return nav.find((g) => g.items.some((i) => pathname === i.href || pathname.startsWith(i.href + '/'))) || nav[0];
  }, [pathname, section]);

  useEffect(() => {
    if (!loading && !user) {
      router.replace('/login');
    }
  }, [user, loading, router]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div
            className="w-11 h-11 rounded-2xl animate-pulse flex items-center justify-center text-xl text-white"
            style={{ backgroundColor: 'rgb(var(--color-primary))' }}
          >
            💰
          </div>
          <div className="text-slate-400 text-sm">Loading AI Financial OS...</div>
        </div>
      </div>
    );
  }

  if (!user) return null;

  const handleLogout = async () => {
    await logout();
    router.push('/login');
  };

  const initials = (user.full_name || 'U')
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();

  return (
    <div className="min-h-screen flex flex-col">
      {/* ══ TOP PILL NAVBAR (Finexy Style) ══════════════════════════════════════ */}
      <header
        className={`sticky top-0 z-40 px-4 lg:px-6 py-3 flex items-center justify-between gap-3 border-b backdrop-blur-xl transition-colors ${
          isLight
            ? 'bg-[#F4F5F7]/90 border-[#E5E7EB]'
            : 'bg-slate-950/85 border-slate-800/80'
        }`}
      >
        {/* Left: Brand + Workspace Switcher */}
        <div className="flex items-center gap-3 shrink-0">
          <button
            onClick={() => setSidebarOpen(true)}
            className="lg:hidden btn-ghost p-2 rounded-full"
            aria-label="Open menu"
          >
            <Menu size={18} />
          </button>

          <Link href="/individual/dashboard" className="flex items-center gap-2.5">
            <div
              className="w-9 h-9 rounded-full flex items-center justify-center text-white font-bold text-base shadow-md keep-white"
              style={{ backgroundColor: 'rgb(var(--color-primary))' }}
            >
              ₹
            </div>
            <span className="font-bold text-base tracking-tight hidden sm:inline">FinOS</span>
          </Link>

          <div
            className={`hidden md:flex items-center rounded-full p-1 border text-xs ${
              isLight ? 'bg-white border-gray-200' : 'bg-slate-900 border-slate-800'
            }`}
          >
            <button
              onClick={() => router.push('/individual/dashboard')}
              className={`px-3 py-1 rounded-full font-medium transition-all cursor-pointer ${
                section === 'individual'
                  ? isLight
                    ? 'bg-zinc-900 text-white top-pill-active'
                    : 'bg-indigo-600 text-white top-pill-active'
                  : 'text-slate-400 hover:text-slate-700'
              }`}
            >
              Individual
            </button>
            <button
              onClick={() => router.push('/business/dashboard')}
              className={`px-3 py-1 rounded-full font-medium transition-all cursor-pointer ${
                section === 'business'
                  ? isLight
                    ? 'bg-zinc-900 text-white top-pill-active'
                    : 'bg-indigo-600 text-white top-pill-active'
                  : 'text-slate-400 hover:text-slate-700'
              }`}
            >
              Business
            </button>
          </div>
        </div>

        {/* Center: Finexy Pill Navigation */}
        <nav
          className={`hidden xl:flex items-center gap-1 px-1.5 py-1.5 rounded-full border shadow-xs ${
            isLight ? 'bg-white border-gray-200/80' : 'bg-slate-900/90 border-slate-800'
          }`}
        >
          {INDIVIDUAL_NAV.map((group) => {
            const isActive = activeGroup.label === group.label;
            return (
              <Link
                key={group.label}
                href={group.defaultHref}
                className={`px-4 py-1.5 rounded-full text-xs font-medium transition-all ${
                  isActive
                    ? isLight
                      ? 'bg-zinc-900 text-white shadow-sm top-pill-active'
                      : 'text-white shadow-sm top-pill-active'
                    : isLight
                    ? 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
                    : 'text-slate-400 hover:text-white hover:bg-slate-800'
                }`}
                style={isActive && !isLight ? { backgroundColor: 'rgb(var(--color-primary))' } : undefined}
              >
                {group.label}
              </Link>
            );
          })}
        </nav>

        {/* Right: Quick Tools + User Profile Pill */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setCmdOpen(true)}
            title="Search / Jump (Ctrl+K)"
            className={`w-9 h-9 rounded-full flex items-center justify-center border transition-colors cursor-pointer ${
              isLight
                ? 'bg-white border-gray-200 text-gray-600 hover:bg-gray-50'
                : 'bg-slate-900 border-slate-800 text-slate-300 hover:bg-slate-800'
            }`}
          >
            <Search size={15} />
          </button>

          <button
            onClick={togglePrivacyMode}
            title={privacyMode ? 'Show balances' : 'Privacy Blur'}
            className={`w-9 h-9 rounded-full flex items-center justify-center border transition-colors cursor-pointer ${
              privacyMode
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-500'
                : isLight
                ? 'bg-white border-gray-200 text-gray-600 hover:bg-gray-50'
                : 'bg-slate-900 border-slate-800 text-slate-300 hover:bg-slate-800'
            }`}
          >
            {privacyMode ? <EyeOff size={15} /> : <Eye size={15} />}
          </button>

          <button
            onClick={() => setThemeModalOpen(true)}
            title="Customize Accent & Layout"
            className={`w-9 h-9 rounded-full flex items-center justify-center border transition-colors cursor-pointer ${
              isLight
                ? 'bg-white border-gray-200 text-gray-600 hover:bg-gray-50'
                : 'bg-slate-900 border-slate-800 text-slate-300 hover:bg-slate-800'
            }`}
          >
            <Palette size={15} />
          </button>

          <div
            className={`hidden sm:flex items-center gap-2.5 pl-1.5 pr-3 py-1 rounded-full border ${
              isLight ? 'bg-white border-gray-200' : 'bg-slate-900 border-slate-800'
            }`}
          >
            <div
              className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold text-white keep-white"
              style={{ backgroundColor: 'rgb(var(--color-primary))' }}
            >
              {initials}
            </div>
            <div className="leading-tight max-w-[130px]">
              <p className="text-xs font-semibold truncate">{user.full_name}</p>
              <p className="text-[10px] text-slate-400 truncate">{user.email}</p>
            </div>
          </div>
        </div>
      </header>

      {/* ══ BODY: LEFT FLOATING ICON RAIL + CONTENT ═══════════════════════════ */}
      <div className="flex-1 flex gap-4 px-3 lg:px-5 py-4 max-w-[1600px] w-full mx-auto">
        {/* Desktop Floating Left Rail / Expandable Sidebar */}
        <aside className="hidden lg:flex flex-col items-center gap-3 shrink-0 sticky top-20 self-start">
          {/* Light/Dark Pill Toggle (Finexy top-left widget) */}
          <div
            className={`flex flex-col items-center gap-1 p-1.5 rounded-full border shadow-xs ${
              isLight ? 'bg-white border-gray-200/80' : 'bg-slate-900 border-slate-800'
            }`}
          >
            <button
              onClick={() => toggleColorMode()}
              title="Crisp Light Mode"
              className={`w-8 h-8 rounded-full flex items-center justify-center transition-all cursor-pointer ${
                isLight ? 'bg-zinc-900 text-white keep-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              <Sun size={14} />
            </button>
            <button
              onClick={() => toggleColorMode()}
              title="Dark Mode"
              className={`w-8 h-8 rounded-full flex items-center justify-center transition-all cursor-pointer ${
                !isLight ? 'bg-indigo-600 text-white keep-white' : 'text-gray-400 hover:text-gray-900'
              }`}
            >
              <Moon size={14} />
            </button>
          </div>

          {/* Main Floating Icon Dock (or Expanded Full Nav) */}
          {!expandedSidebar ? (
            <div
              className={`flex flex-col items-center gap-1.5 p-2 rounded-full border shadow-xs ${
                isLight ? 'bg-white border-gray-200/80' : 'bg-slate-900 border-slate-800'
              }`}
            >
              {RAIL_SHORTCUTS.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    title={item.label}
                    className={`w-10 h-10 rounded-full flex items-center justify-center transition-all ${
                      active
                        ? isLight
                          ? 'bg-zinc-900 text-white shadow-md keep-white'
                          : 'text-white shadow-md keep-white'
                        : isLight
                        ? 'text-gray-500 hover:text-gray-900 hover:bg-gray-100'
                        : 'text-slate-400 hover:text-white hover:bg-slate-800'
                    }`}
                    style={active && !isLight ? { backgroundColor: 'rgb(var(--color-primary))' } : undefined}
                  >
                    <Icon size={17} />
                  </Link>
                );
              })}

              <button
                onClick={() => setExpandedSidebar(true)}
                title="Expand Full Menu"
                className={`w-10 h-10 rounded-full flex items-center justify-center mt-1 border-t cursor-pointer ${
                  isLight
                    ? 'border-gray-100 text-gray-500 hover:text-gray-900'
                    : 'border-slate-800 text-slate-400 hover:text-white'
                }`}
              >
                <PanelLeftOpen size={16} />
              </button>
            </div>
          ) : (
            <div
              className={`w-60 rounded-3xl border p-3 shadow-sm space-y-1 ${
                isLight ? 'bg-white border-gray-200/80' : 'bg-slate-900 border-slate-800'
              }`}
            >
              <div className="flex items-center justify-between px-2 pb-2 border-b border-slate-800/40">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">All Tools</span>
                <button onClick={() => setExpandedSidebar(false)} className="btn-ghost p-1" title="Collapse to Icon Rail">
                  <PanelLeftClose size={15} />
                </button>
              </div>
              {INDIVIDUAL_NAV.map((group) => (
                <div key={group.label}>
                  <p className="nav-section-label">{group.label}</p>
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    const active = pathname === item.href;
                    return (
                      <Link key={item.href} href={item.href} className={active ? 'nav-item-active' : 'nav-item'}>
                        <Icon size={15} className="shrink-0" />
                        <span className="truncate">{item.label}</span>
                      </Link>
                    );
                  })}
                </div>
              ))}
            </div>
          )}

          {/* Bottom Dock: AI Advisor + Logout */}
          <div
            className={`flex flex-col items-center gap-1.5 p-2 rounded-full border shadow-xs ${
              isLight ? 'bg-white border-gray-200/80' : 'bg-slate-900 border-slate-800'
            }`}
          >
            <Link
              href="/individual/ai-advisor"
              title="AI Financial Advisor"
              className="w-9 h-9 rounded-full flex items-center justify-center text-white shadow-sm keep-white"
              style={{ backgroundColor: 'rgb(var(--color-primary))' }}
            >
              <Sparkles size={15} />
            </Link>
            <button
              onClick={handleLogout}
              title="Sign Out"
              className="w-9 h-9 rounded-full flex items-center justify-center text-rose-500 hover:bg-rose-500/10 transition-colors cursor-pointer"
            >
              <LogOut size={15} />
            </button>
          </div>
        </aside>

        {/* Mobile Drawer */}
        {sidebarOpen && (
          <div className="fixed inset-0 z-50 lg:hidden">
            <div className="absolute inset-0 bg-black/50" onClick={() => setSidebarOpen(false)} />
            <div className="relative w-72 h-full card rounded-none p-4 overflow-y-auto space-y-2">
              <div className="flex items-center justify-between pb-3 border-b border-slate-800/30">
                <span className="font-bold text-base">AI Financial OS</span>
                <button onClick={() => setSidebarOpen(false)} className="btn-ghost p-1"><X size={18} /></button>
              </div>
              {INDIVIDUAL_NAV.map((group) => (
                <div key={group.label}>
                  <p className="nav-section-label">{group.label}</p>
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setSidebarOpen(false)}
                        className={pathname === item.href ? 'nav-item-active' : 'nav-item'}
                      >
                        <Icon size={16} />
                        <span>{item.label}</span>
                      </Link>
                    );
                  })}
                </div>
              ))}
              <button onClick={handleLogout} className="nav-item w-full text-rose-500 mt-4">
                <LogOut size={16} /> <span>Sign Out</span>
              </button>
            </div>
          </div>
        )}

        {/* Main Content Column */}
        <main className="flex-1 min-w-0 flex flex-col gap-4">
          {/* Sub-section quick pills (so every page in a group is 1 click away) */}
          <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
            {activeGroup.items.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap border transition-all ${
                    active
                      ? isLight
                        ? 'bg-zinc-900 text-white border-zinc-900 top-pill-active'
                        : 'text-white border-transparent top-pill-active'
                      : isLight
                      ? 'bg-white border-gray-200 text-gray-600 hover:text-gray-900'
                      : 'bg-slate-900/70 border-slate-800 text-slate-400 hover:text-white'
                  }`}
                  style={active && !isLight ? { backgroundColor: 'rgb(var(--color-primary))' } : undefined}
                >
                  <Icon size={13} />
                  {item.label}
                </Link>
              );
            })}
          </div>

          <div className="flex-1 animate-fade-in">
            {children}
          </div>
        </main>
      </div>

      <ThemeCustomizerModal open={themeModalOpen} onClose={() => setThemeModalOpen(false)} />
      <CommandPaletteModal open={cmdOpen} onClose={() => setCmdOpen(false)} />
    </div>
  );
}
