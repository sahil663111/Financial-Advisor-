import { ROUTE_PATHS } from './routes';
import type { UIActionDirective } from './types';

export interface PageAdapter {
  pageKey: string;
  applyFilter?: (filters: Record<string, unknown>) => Promise<boolean> | boolean;
  openModal?: (modalId: string, prefill?: Record<string, unknown>) => boolean;
  refresh?: () => Promise<void> | void;
}

export interface DispatcherDeps {
  navigate: (url: string) => void;
  setTheme?: (mode?: 'light' | 'dark', accent?: string) => void;
  setPrivacy?: (enabled: boolean) => void;
  showChart?: (chart: Record<string, unknown>) => void;
  downloadReport?: (url: string, filename: string) => Promise<void>;
  closeOverlay?: () => void;
  getAdapter?: (pageKey?: string) => PageAdapter | undefined;
  activePageKey?: string;
}

export async function dispatchUIAction(
  action: UIActionDirective,
  deps: DispatcherDeps,
): Promise<{ status: 'SUCCEEDED' | 'FAILED'; detail: string }> {
  const { tool, params } = action;

  if (tool === 'ui.navigate') {
    const pageKey = String(params.page_key || '');
    const basePath = ROUTE_PATHS[pageKey] || String(params.path || '');
    if (!basePath || !basePath.startsWith('/')) {
      return { status: 'FAILED', detail: `Unregistered route '${pageKey}'` };
    }
    const qp = (params.query_params || {}) as Record<string, string>;
    const qs = new URLSearchParams(
      Object.entries(qp).filter(([, v]) => v !== undefined && v !== null && String(v).trim() !== ''),
    ).toString();
    const target = qs ? `${basePath}?${qs}` : basePath;
    deps.navigate(target);
    return { status: 'SUCCEEDED', detail: `Navigated to ${target}` };
  }

  if (tool === 'ui.set_filter' || tool === 'ui.set_date_range') {
    const targetKey = String(params.page_key || deps.activePageKey || '');
    const adapter = deps.getAdapter?.(targetKey);
    if (adapter?.applyFilter) {
      const ok = await adapter.applyFilter(params);
      return ok
        ? { status: 'SUCCEEDED', detail: `Applied filter on '${targetKey}'` }
        : { status: 'FAILED', detail: `Page '${targetKey}' rejected filter parameters` };
    }
    return { status: 'FAILED', detail: `No active page adapter registered for '${targetKey || 'current page'}' yet` };
  }

  if (tool === 'ui.open_modal') {
    const adapter = deps.getAdapter?.(deps.activePageKey);
    const modalId = String(params.modal_id || '');
    if (adapter?.openModal?.(modalId, (params.prefill as Record<string, unknown>) || {})) {
      return { status: 'SUCCEEDED', detail: `Opened modal ${modalId}` };
    }
    return { status: 'FAILED', detail: `Modal '${modalId}' unsupported on current page` };
  }

  if (tool === 'ui.show_chart') {
    deps.showChart?.(params);
    return { status: 'SUCCEEDED', detail: `Displayed chart '${String(params.title || '')}'` };
  }

  if (tool === 'ui.set_theme') {
    deps.setTheme?.(params.mode as 'light' | 'dark' | undefined, params.accent as string | undefined);
    return { status: 'SUCCEEDED', detail: 'Theme updated' };
  }

  if (tool === 'ui.set_privacy') {
    deps.setPrivacy?.(Boolean(params.enabled));
    return { status: 'SUCCEEDED', detail: `Privacy ${params.enabled ? 'enabled' : 'disabled'}` };
  }

  if (tool === 'ui.refresh') {
    const adapter = deps.getAdapter?.(String(params.page_key || deps.activePageKey || ''));
    if (adapter?.refresh) await adapter.refresh();
    return { status: 'SUCCEEDED', detail: 'Refreshed page data' };
  }

  if (tool === 'ui.download_report') {
    const url = String(params.url || '');
    const filename = String(params.filename || 'report.pdf');
    if (!url.startsWith('/api/v1/')) {
      return { status: 'FAILED', detail: 'Rejected non-same-origin report URL' };
    }
    if (deps.downloadReport) {
      await deps.downloadReport(url, filename);
      return { status: 'SUCCEEDED', detail: `Downloaded ${filename}` };
    }
    return { status: 'FAILED', detail: 'Download handler unavailable' };
  }

  if (tool === 'ui.close_overlay') {
    deps.closeOverlay?.();
    return { status: 'SUCCEEDED', detail: 'Overlay closed' };
  }

  return { status: 'FAILED', detail: `Unsupported UI action '${tool}'` };
}
