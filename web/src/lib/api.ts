import type {
  Channel,
  QueryGroup,
  SearchRun,
  SettingsState,
  SortOption,
  StatsResponse,
} from '../types';

function getHeaders(): HeadersInit {
  const initData = typeof window !== 'undefined' ? window.Telegram?.WebApp?.initData : undefined;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  if (initData) {
    headers['X-Telegram-Init-Data'] = initData;
  }
  return headers;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      ...getHeaders(),
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    const body = errBody as { error?: string; detail?: string };
    throw new Error(body.error || body.detail || `Ошибка запроса (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export interface ChannelsListResponse {
  items: Channel[];
  total: number;
  offset: number;
  limit: number;
  hasMore: boolean;
}

export function fetchChannels(params: {
  category?: string;
  language?: string;
  sort?: SortOption;
  archived?: boolean;
  run_id?: number | null;
  offset?: number;
  limit?: number;
}): Promise<ChannelsListResponse> {
  const qs = new URLSearchParams();
  if (params.category) qs.set('category', params.category);
  if (params.language) qs.set('language', params.language);
  if (params.sort) qs.set('sort', params.sort);
  if (params.archived) qs.set('archived', 'true');
  if (params.run_id) qs.set('run_id', String(params.run_id));
  qs.set('offset', String(params.offset ?? 0));
  qs.set('limit', String(params.limit ?? 20));
  return requestJson<ChannelsListResponse>(`/api/channels?${qs.toString()}`);
}

export function searchLocalChannels(q: string, archived = false): Promise<{ items: Channel[]; total: number }> {
  const qs = new URLSearchParams({ q });
  if (archived) qs.set('archived', 'true');
  return requestJson<{ items: Channel[]; total: number }>(`/api/search?${qs.toString()}`);
}

export function fetchChannelDetail(username: string): Promise<Channel> {
  return requestJson<Channel>(`/api/channels/${encodeURIComponent(username.replace(/^@/, ''))}`);
}

export function refreshChannel(username: string): Promise<Channel> {
  return requestJson<Channel>(`/api/channels/${encodeURIComponent(username)}/refresh`, { method: 'POST' });
}

export function rejectChannel(username: string): Promise<Channel> {
  return requestJson<Channel>(`/api/channels/${encodeURIComponent(username)}/reject`, { method: 'POST' });
}

export function restoreChannel(username: string): Promise<Channel> {
  return requestJson<Channel>(`/api/channels/${encodeURIComponent(username)}/restore`, { method: 'POST' });
}

export function fetchStats(): Promise<StatsResponse> {
  return requestJson<StatsResponse>('/api/stats');
}

export function fetchQueryGroups(): Promise<QueryGroup[]> {
  return requestJson<QueryGroup[]>('/api/query-groups');
}

export function fetchRuns(): Promise<SearchRun[]> {
  return requestJson<SearchRun[]>('/api/runs');
}

export function fetchRunStatus(id: number): Promise<SearchRun> {
  return requestJson<SearchRun>(`/api/runs/${id}`);
}

export function startSearchRun(payload: {
  mode: SearchRun['mode'];
  query_group?: string | null;
  language_filter?: SearchRun['language_filter'];
  seed_channel?: string | null;
}): Promise<SearchRun> {
  return requestJson<SearchRun>('/api/runs', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function resumeSearchRun(id: number): Promise<SearchRun> {
  return requestJson<SearchRun>(`/api/runs/${id}/resume`, { method: 'POST' });
}

export async function downloadCsv(): Promise<void> {
  const res = await fetch('/api/export.csv', { headers: getHeaders() });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error((errBody as { detail?: string }).detail || `Ошибка выгрузки (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'channels.csv';
  link.click();
  URL.revokeObjectURL(url);
}

export function fetchSettings(): Promise<SettingsState> {
  return requestJson<SettingsState>('/api/settings');
}
