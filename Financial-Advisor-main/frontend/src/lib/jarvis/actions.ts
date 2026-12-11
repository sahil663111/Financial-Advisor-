import { ROUTE_PATHS } from './routes';
import type { UIActionDirective } from './types';

export interface PageAdapter {
  pageKey: string;
  supportedActions?: string[];
  applyFilter?: (filters: Record<string, unknown>) => Promise<boolean> | boolean;
  applyDateRange?: (dateRange: Record<string, unknown>) => Promise<boolean> | boolean;
  openModal?: (modalId: string, prefill?: Record<string, unknown>) => boolean;
  fillForm?: (fields: Record<string, unknown>) => boolean;
  highlight?: (targetId: string, label?: string) => boolean;
  getContext?: () => Record<string, unknown>;
  refresh?: () => Promise<boolean | void> | boolean | void;
}

export interface DispatcherDeps {
  navigate: (url: string, expectedPath: string) => Promise<boolean> | boolean;
  setTheme?: (mode?: 'light' | 'dark', accent?: string) => Promise<boolean> | boolean;
  setPrivacy?: (enabled: boolean) => Promise<boolean> | boolean;
  showChart?: (chart: Record<string, unknown>) => Promise<boolean> | boolean;
  downloadReport?: (url: string, filename: string) => Promise<boolean>;
  closeOverlay?: () => boolean;
  disarmMic?: () => boolean;
  getAdapter?: (pageKey?: string) => PageAdapter | undefined;
  activePageKey?: string;
}

export type UIReceiptStatus = 'QUEUED' | 'DISPATCHED' | 'SUCCEEDED' | 'FAILED' | 'UNSUPPORTED' | 'CANCELLED';

export async function dispatchUIAction(
  action: UIActionDirective,
  deps: DispatcherDeps,
): Promise<{ status: 'SUCCEEDED' | 'FAILED' | 'UNSUPPORTED'; detail: string; verifiedState?: Record<string, unknown> }> {
  const { tool, params } = action;

  if (tool === 'ui.navigate') {
    const pageKey = String(params.page_key || '').trim();
    const basePath = ROUTE_PATHS[pageKey];
    if (!basePath) {
      return { status: 'FAILED', detail: `Rejected unregistered route '${pageKey || 'empty'}'` };
    }
    const qp = (params.query_params || {}) as Record<string, unknown>;
    const cleanEntries = Object.entries(qp)
      .filter(([, v]) => v !== undefined && v !== null && String(v).trim() !== '')
      .map(([k, v]) => [k, String(v)] as [string, string]);
    const qs = new URLSearchParams(cleanEntries).toString();
    const target = qs ? `${basePath}?${qs}` : basePath;
    const navOk = await deps.navigate(target, basePath);
    return navOk
      ? { status: 'SUCCEEDED', detail: `Verified route transition to ${target}`, verifiedState: { path: basePath, page_key: pageKey } }
      : { status: 'FAILED', detail: `Timed out verifying navigation to ${basePath}` };
  }

  if (tool === 'ui.set_filter') {
    const targetKey = String(params.page_key || deps.activePageKey || '');
    const adapter = deps.getAdapter?.(targetKey);
    if (!adapter?.applyFilter) {
      return { status: 'UNSUPPORTED', detail: `Filter controls are not supported on '${targetKey || 'current page'}'` };
    }
    const ok = await adapter.applyFilter(params);
    return ok
      ? { status: 'SUCCEEDED', detail: `Applied filter on '${targetKey}'`, verifiedState: adapter.getContext?.() || params }
      : { status: 'FAILED', detail: `Page '${targetKey}' rejected filter parameters` };
  }

  if (tool === 'ui.set_date_range') {
    const targetKey = String(params.page_key || deps.activePageKey || '');
    const adapter = deps.getAdapter?.(targetKey);
    const handler = adapter?.applyDateRange || adapter?.applyFilter;
    if (!handler) {
      return { status: 'UNSUPPORTED', detail: `Date range filter is not supported on '${targetKey || 'current page'}'` };
    }
    const ok = await handler(params);
    return ok
      ? { status: 'SUCCEEDED', detail: `Applied date range on '${targetKey}'`, verifiedState: adapter?.getContext?.() || params }
      : { status: 'FAILED', detail: `Page '${targetKey}' rejected date range parameters` };
  }

  if (tool === 'ui.open_modal') {
    const targetKey = String(params.page_key || deps.activePageKey || '');
    const adapter = deps.getAdapter?.(targetKey);
    const modalId = String(params.modal_id || '');
    if (!adapter?.openModal) {
      return { status: 'UNSUPPORTED', detail: `Modal controls unavailable on '${targetKey || 'current page'}'` };
    }
    const ok = adapter.openModal(modalId, (params.prefill as Record<string, unknown>) || {});
    return ok
      ? { status: 'SUCCEEDED', detail: `Opened modal '${modalId}'` }
      : { status: 'UNSUPPORTED', detail: `Modal '${modalId}' unsupported on '${targetKey}'` };
  }

  if (tool === 'ui.fill_form') {
    const targetKey = String(params.page_key || deps.activePageKey || '');
    const adapter = deps.getAdapter?.(targetKey);
    if (!adapter?.fillForm) {
      return { status: 'UNSUPPORTED', detail: `Structured form prefill unsupported on '${targetKey || 'current page'}'` };
    }
    const fields = (params.fields as Record<string, unknown>) || params;
    const ok = adapter.fillForm(fields);
    return ok
      ? { status: 'SUCCEEDED', detail: `Prefilled form fields on '${targetKey}'` }
      : { status: 'FAILED', detail: `Form prefill rejected on '${targetKey}'` };
  }

  if (tool === 'ui.highlight') {
    const targetKey = String(params.page_key || deps.activePageKey || '');
    const adapter = deps.getAdapter?.(targetKey);
    const targetId = String(params.target_id || params.metric || '');
    if (adapter?.highlight && targetId) {
      const ok = adapter.highlight(targetId, typeof params.label === 'string' ? params.label : undefined);
      return ok
        ? { status: 'SUCCEEDED', detail: `Highlighted '${targetId}' on '${targetKey}'` }
        : { status: 'FAILED', detail: `Target '${targetId}' not found on '${targetKey}'` };
    }
    if (typeof document !== 'undefined' && targetId) {
      const el = document.querySelector(`[data-jarvis-target="${targetId.replace(/"/g, '')}"]`) as HTMLElement | null;
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        el.classList.add('ring-2', 'ring-cyan-400', 'ring-offset-2', 'ring-offset-slate-950');
        setTimeout(() => {
          el.classList.remove('ring-2', 'ring-cyan-400', 'ring-offset-2', 'ring-offset-slate-950');
        }, 4000);
        return { status: 'SUCCEEDED', detail: `Highlighted '${targetId}' in viewport` };
      }
    }
    return { status: 'UNSUPPORTED', detail: `Target '${targetId || 'unknown'}' could not be highlighted on '${targetKey || 'current page'}'` };
  }

  if (tool === 'ui.show_chart') {
    if (!deps.showChart) {
      return { status: 'UNSUPPORTED', detail: 'Chart renderer not registered' };
    }
    const ok = await deps.showChart(params);
    return ok
      ? { status: 'SUCCEEDED', detail: `Rendered chart '${String(params.title || 'Comparison')}'` }
      : { status: 'FAILED', detail: 'Chart data rejected' };
  }

  if (tool === 'ui.set_theme') {
    if (!deps.setTheme) return { status: 'UNSUPPORTED', detail: 'Theme controller unavailable' };
    const ok = await deps.setTheme(params.mode as 'light' | 'dark' | undefined, params.accent as string | undefined);
    return ok ? { status: 'SUCCEEDED', detail: 'Theme updated and verified' } : { status: 'FAILED', detail: 'Theme update failed' };
  }

  if (tool === 'ui.set_privacy') {
    if (!deps.setPrivacy) return { status: 'UNSUPPORTED', detail: 'Privacy mode controller unavailable' };
    const ok = await deps.setPrivacy(Boolean(params.enabled));
    return ok
      ? { status: 'SUCCEEDED', detail: `Privacy ${params.enabled ? 'enabled' : 'disabled'}` }
      : { status: 'FAILED', detail: 'Privacy state update failed' };
  }

  if (tool === 'ui.refresh') {
    const targetKey = String(params.page_key || deps.activePageKey || '');
    const adapter = deps.getAdapter?.(targetKey);
    if (!adapter?.refresh) {
      return { status: 'UNSUPPORTED', detail: `Refresh handler not available on '${targetKey || 'current page'}'` };
    }
    const out = await adapter.refresh();
    return out === false
      ? { status: 'FAILED', detail: `Refresh failed on '${targetKey}'` }
      : { status: 'SUCCEEDED', detail: `Refreshed '${targetKey}' data` };
  }

  if (tool === 'ui.download_report') {
    const url = String(params.url || '');
    const filename = String(params.filename || 'report.pdf').replace(/[\\/:*?"<>|]/g, '_');
    if (!url.startsWith('/api/v1/') || url.includes('://') || url.startsWith('//')) {
      return { status: 'FAILED', detail: 'Rejected non-same-origin report URL' };
    }
    if (!deps.downloadReport) {
      return { status: 'UNSUPPORTED', detail: 'Download handler unavailable' };
    }
    const ok = await deps.downloadReport(url, filename);
    return ok
      ? { status: 'SUCCEEDED', detail: `Downloaded ${filename}` }
      : { status: 'FAILED', detail: `Report download failed for ${filename}` };
  }

  if (tool === 'ui.close_overlay') {
    if (!deps.closeOverlay) return { status: 'UNSUPPORTED', detail: 'Overlay handler unavailable' };
    return deps.closeOverlay()
      ? { status: 'SUCCEEDED', detail: 'Overlay closed cleanly' }
      : { status: 'FAILED', detail: 'Failed to close overlay' };
  }

  if (tool === 'ui.disarm_mic') {
    if (!deps.disarmMic) return { status: 'UNSUPPORTED', detail: 'Mic control unavailable' };
    return deps.disarmMic()
      ? { status: 'SUCCEEDED', detail: 'Microphone fully disarmed' }
      : { status: 'FAILED', detail: 'Failed to disarm microphone' };
  }

  return { status: 'UNSUPPORTED', detail: `Unsupported UI action '${tool}'` };
}
