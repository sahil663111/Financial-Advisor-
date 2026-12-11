'use client';

import React, { createContext, useContext, useEffect, useState } from 'react';

export type ColorMode = 'light' | 'dark';
export type AccentTheme = 'coral' | 'lime' | 'indigo' | 'emerald' | 'violet' | 'cyan' | 'amber' | 'rose';
export type SurfaceStyle = 'midnight' | 'glass' | 'obsidian';
export type DensityMode = 'comfortable' | 'compact';

export interface DashboardWidgetConfig {
  id: string;
  label: string;
  enabled: boolean;
}

export const DEFAULT_DASHBOARD_WIDGETS: DashboardWidgetConfig[] = [
  { id: 'hero_bento',  label: 'Balance Hero, 2×2 KPIs & Cashflow Bars', enabled: true },
  { id: 'lower_bento', label: 'Spending Limit, Cards & Recent Activity',  enabled: true },
  { id: 'age_plan',    label: 'Age-Based Strategy & Risk Glide Path',     enabled: true },
  { id: 'budgets',     label: 'Monthly Budgets & Savings Pots',           enabled: true },
  { id: 'health_goals',label: 'Health Score Ring, Credit & Goals',        enabled: true },
];

export const ACCENT_PALETTES: Record<AccentTheme, { label: string; rgb: string; lightRgb: string; hex: string }> = {
  coral:   { label: 'Finexy Coral', rgb: '255 90 38',  lightRgb: '255 117 71',  hex: '#FF5A26' },
  lime:    { label: 'Fresh Lime',   rgb: '101 163 13', lightRgb: '132 204 22',  hex: '#65A30D' },
  indigo:  { label: 'Indigo',       rgb: '99 102 241', lightRgb: '129 140 248', hex: '#6366F1' },
  emerald: { label: 'Emerald',      rgb: '16 185 129', lightRgb: '52 211 153',  hex: '#10B981' },
  violet:  { label: 'Violet',       rgb: '139 92 246', lightRgb: '167 139 250', hex: '#8B5CF6' },
  cyan:    { label: 'Cyan',         rgb: '6 182 212',  lightRgb: '34 211 238',  hex: '#06B6D4' },
  amber:   { label: 'Amber',        rgb: '245 158 11', lightRgb: '251 191 36',  hex: '#F59E0B' },
  rose:    { label: 'Rose',         rgb: '244 63 94',  lightRgb: '251 113 133', hex: '#F43F5E' },
};

interface ThemeContextValue {
  colorMode: ColorMode;
  accent: AccentTheme;
  surface: SurfaceStyle;
  density: DensityMode;
  privacyMode: boolean;
  widgets: DashboardWidgetConfig[];
  setColorMode: (m: ColorMode) => void;
  toggleColorMode: () => void;
  setAccent: (a: AccentTheme) => void;
  setSurface: (s: SurfaceStyle) => void;
  setDensity: (d: DensityMode) => void;
  togglePrivacyMode: () => void;
  toggleWidget: (id: string) => void;
  moveWidget: (id: string, dir: 'up' | 'down') => void;
  resetDashboardWidgets: () => void;
}

const STORAGE_KEY = 'financial_os_ui_prefs_v2';

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [colorMode, setColorModeState] = useState<ColorMode>('light');
  const [accent, setAccentState] = useState<AccentTheme>('coral');
  const [surface, setSurfaceState] = useState<SurfaceStyle>('glass');
  const [density, setDensityState] = useState<DensityMode>('comfortable');
  const [privacyMode, setPrivacyMode] = useState<boolean>(false);
  const [widgets, setWidgets] = useState<DashboardWidgetConfig[]>(DEFAULT_DASHBOARD_WIDGETS);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed.colorMode === 'light' || parsed.colorMode === 'dark') {
          setColorModeState(parsed.colorMode);
        }
        if (parsed.accent && ACCENT_PALETTES[parsed.accent as AccentTheme]) {
          setAccentState(parsed.accent);
        }
        if (parsed.surface) setSurfaceState(parsed.surface);
        if (parsed.density) setDensityState(parsed.density);
        if (typeof parsed.privacyMode === 'boolean') setPrivacyMode(parsed.privacyMode);
        if (Array.isArray(parsed.widgets) && parsed.widgets.length > 0) {
          const knownIds = new Set(parsed.widgets.map((w: any) => w.id));
          const merged = [
            ...parsed.widgets.filter((w: any) =>
              DEFAULT_DASHBOARD_WIDGETS.some((d) => d.id === w.id)
            ),
            ...DEFAULT_DASHBOARD_WIDGETS.filter((d) => !knownIds.has(d.id)),
          ];
          setWidgets(merged);
        }
      }
    } catch {}
    setHydrated(true);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    const pal = ACCENT_PALETTES[accent];
    root.style.setProperty('--color-primary', pal.rgb);
    root.style.setProperty('--color-primary-light', pal.lightRgb);
    root.style.setProperty('--accent-hex', pal.hex);
    root.setAttribute('data-theme', colorMode);
    root.setAttribute('data-surface', surface);
    root.setAttribute('data-density', density);
    root.setAttribute('data-privacy', privacyMode ? 'true' : 'false');

    if (colorMode === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }

    if (hydrated) {
      try {
        localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({ colorMode, accent, surface, density, privacyMode, widgets })
        );
      } catch {}
    }
  }, [colorMode, accent, surface, density, privacyMode, widgets, hydrated]);

  const setColorMode = (m: ColorMode) => setColorModeState(m);
  const toggleColorMode = () => setColorModeState((m) => (m === 'light' ? 'dark' : 'light'));
  const setAccent = (a: AccentTheme) => setAccentState(a);
  const setSurface = (s: SurfaceStyle) => setSurfaceState(s);
  const setDensity = (d: DensityMode) => setDensityState(d);
  const togglePrivacyMode = () => setPrivacyMode((p) => !p);

  const toggleWidget = (id: string) => {
    setWidgets((prev) =>
      prev.map((w) => (w.id === id ? { ...w, enabled: !w.enabled } : w))
    );
  };

  const moveWidget = (id: string, dir: 'up' | 'down') => {
    setWidgets((prev) => {
      const idx = prev.findIndex((w) => w.id === id);
      if (idx === -1) return prev;
      const target = dir === 'up' ? idx - 1 : idx + 1;
      if (target < 0 || target >= prev.length) return prev;
      const copy = [...prev];
      const [item] = copy.splice(idx, 1);
      copy.splice(target, 0, item);
      return copy;
    });
  };

  const resetDashboardWidgets = () => setWidgets(DEFAULT_DASHBOARD_WIDGETS);

  return (
    <ThemeContext.Provider
      value={{
        colorMode,
        accent,
        surface,
        density,
        privacyMode,
        widgets,
        setColorMode,
        toggleColorMode,
        setAccent,
        setSurface,
        setDensity,
        togglePrivacyMode,
        toggleWidget,
        moveWidget,
        resetDashboardWidgets,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error('useTheme must be used within ThemeProvider');
  return ctx;
}
