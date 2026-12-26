import type {
  Comparison, DetectionSettings, Experiment, ExperimentInput, Filters, Health, LogEntry, Options,
  Overview, SessionDetail, SessionRow, SignalReport, SystemSettings, Timeseries, Track, Video,
} from './types'

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function describe(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d: { msg?: string }) => (d.msg ?? '').replace(/^Value error, /, ''))
      .filter(Boolean)
      .join('. ')
  }
  return 'The request failed.'
}

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'The lab server is not responding. Check that it is still running.')
  }
  if (!res.ok) {
    const data = (await res.json().catch(() => null)) as { detail?: unknown } | null
    throw new ApiError(
      res.status,
      data ? describe(data.detail) : 'The lab server is not responding. Check that it is still running.',
    )
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

const PERIOD_MS: Record<string, number> = {
  '15m': 15 * 60e3, '1h': 3600e3, '24h': 86400e3, '7d': 7 * 86400e3,
}

/** Relative periods resolve when the request is made, so polling keeps them current. */
export function toQuery(filters: Filters = {}, extra: Record<string, string | number | undefined> = {}) {
  const q = new URLSearchParams()
  const { period, from, to, ...rest } = filters
  for (const [k, v] of Object.entries({ ...rest, ...extra })) {
    if (v !== undefined && v !== '') q.set(k, String(v))
  }
  if (period && PERIOD_MS[period]) {
    q.set('date_from', new Date(Date.now() - PERIOD_MS[period]).toISOString())
  } else if (period === 'custom') {
    if (from) q.set('date_from', new Date(from).toISOString())
    if (to) q.set('date_to', new Date(to).toISOString())
  }
  const s = q.toString()
  return s ? `?${s}` : ''
}

export const api = {
  health: () => request<Health>('/health'),
  videos: () => request<Video[]>('/videos'),
  options: () => request<Options>('/experiments/options'),

  overview: (f?: Filters) => request<Overview>(`/analytics/overview${toQuery(f)}`),
  timeseries: (f?: Filters) => request<Timeseries>(`/analytics/timeseries${toQuery(f)}`),
  comparison: (f?: Filters) => request<Comparison>(`/analytics/comparison${toQuery(f)}`),
  signals: (f?: Filters) => request<SignalReport>(`/analytics/signals${toQuery(f)}`),
  tracks: (f?: Filters, limit = 40) => request<Track[]>(`/analytics/tracks${toQuery(f, { limit })}`),

  sessions: (f: Filters, page: { limit: number; offset: number; sort: string; order: string }) =>
    request<{ total: number; items: SessionRow[] }>(`/sessions${toQuery(f, page)}`),
  session: (id: string) => request<SessionDetail>(`/sessions/${id}`),
  csvUrl: (f?: Filters) => `/api/sessions.csv${toQuery(f)}`,

  experiments: () => request<Experiment[]>('/experiments'),
  experiment: (id: number) => request<Experiment>(`/experiments/${id}`),
  live: () => request<Experiment | null>('/experiments/live'),
  start: (body: ExperimentInput) => request<{ id: number }>('/experiments', 'POST', body),
  control: (id: number, action: 'pause' | 'resume' | 'stop') =>
    request<{ ok: true }>(`/experiments/${id}/${action}`, 'POST'),
  deleteExperiment: (id: number) => request<void>(`/experiments/${id}`, 'DELETE'),

  settings: () => request<SystemSettings>('/settings/detection'),
  saveSettings: (body: DetectionSettings) =>
    request<SystemSettings & { rescored: number }>('/settings/detection', 'PUT', body),
  resetSettings: () => request<SystemSettings & { rescored: number }>('/settings/detection', 'DELETE'),
  logs: (q: { level?: string; experiment_id?: number; limit: number; offset?: number }) =>
    request<{ total: number; items: LogEntry[] }>(`/logs${toQuery({}, q)}`),
  clearData: () => request<void>('/data', 'DELETE'),
}
