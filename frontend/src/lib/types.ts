export type Platform = 'reels' | 'video'
export type SessionType = 'human_like' | 'automated' | 'manual'
export type Verdict = 'human' | 'review' | 'suspicious'
export type ByType = Record<SessionType, number>

export interface Filters {
  platform?: string
  session_type?: string
  verdict?: string
  period?: string
  from?: string
  to?: string
  experiment_id?: number
}

export interface Health {
  status: string
  target: string
  database: string
  headless: boolean
  experiment_running: boolean
}

export interface Video {
  id: string
  platform: Platform
  title: string
  creator: string
  handle: string
  description: string
  duration_s: number
  page: string
  poster: string
  views: number
}

export interface Accuracy {
  labelled: number
  true_positive: number
  false_positive: number
  true_negative: number
  false_negative: number
  accuracy: number | null
  precision: number | null
  recall: number | null
  false_positive_rate: number | null
}

export interface Overview {
  total_sessions: number
  total_plays: number
  counted_views: number
  verified_views: number
  by_type: ByType
  by_verdict: Record<Verdict, number>
  unscored: number
  active: number
  avg_watch_ms: number | null
  detection: Accuracy
}

export type TimePoint = ByType & { t: string; suspicious: number; watch_ms: number; open: number }
export interface Timeseries { bucket_seconds: number | null; points: TimePoint[] }
export type Bin = ByType & { from: number; to: number }

export interface TypeSummary {
  sessions: number
  avg_watch_ms: number
  median_watch_ms: number
  watch_variation: number | null
  avg_interactions: number
  no_interaction_share: number | null
  avg_page_loads: number
  user_agents: number
  avg_score: number | null
  suspicious_share: number | null
}

export interface Comparison {
  by_type: Record<SessionType, TypeSummary | null>
  watch_histogram: Bin[]
  score_histogram: Bin[]
}

export interface SignalReport {
  scored: number
  signals: { key: string; label: string; description: string; fired: number; by_type: ByType }[]
  profiles: {
    id: string; label: string; kind: SessionType; sessions: number
    suspicious: number; review: number; avg_score: number
  }[]
}

export interface Track {
  id: string
  session_type: SessionType
  profile: string | null
  verdict: Verdict | null
  score: number | null
  status: string
  started_at: string
  duration_ms: number
  watch_ms: number
  events: [string, number][]
}

export interface SessionRow {
  id: string
  experiment_id: number | null
  platform: Platform
  video_id: string
  video_title: string
  session_type: SessionType
  profile: string | null
  profile_label: string | null
  status: string
  started_at: string
  ended_at: string | null
  duration_ms: number
  watch_ms: number
  page_loads: number
  play_count: number
  event_count: number
  trusted_interactions: number
  synthetic_interactions: number
  counted_view: boolean
  score: number | null
  verdict: Verdict | null
  top_signal: string | null
  error: string | null
}

export interface SessionDetail extends SessionRow {
  user_agent: string
  viewport: string
  language: string
  webdriver: boolean
  page_load_ms: number | null
  first_frame_ms: number | null
  signals: {
    key: string; label: string; strength: number; weight: number
    contribution: number; explanation: string
  }[]
  events: { type: string; t_ms: number; position_ms: number; trusted: boolean | null }[]
}

export interface ExperimentConfig {
  platform: 'reels' | 'video' | 'both'
  session_count: number
  concurrency: number
  bot_percent: number
  min_watch_s: number
  max_watch_s: number
  max_duration_s: number
  profiles: string[]
  seed: number
}
export type ExperimentInput = Omit<ExperimentConfig, 'seed'> & { name: string; seed?: number }

export interface Performance {
  page_load_ms_median: number | null
  page_load_ms_p95: number | null
  first_frame_ms_median: number | null
  first_frame_ms_p95: number | null
  sessions_per_minute: number | null
  error_rate: number | null
}

export interface Experiment {
  id: number
  name: string
  platform: string
  status: string
  config: ExperimentConfig
  created_at: string
  started_at: string | null
  finished_at: string | null
  active_seconds: number
  note: string | null
  progress: {
    total: number; planned: number; active: number; completed: number
    stopped: number; failed: number; skipped: number
  }
  results: Overview
  performance?: Performance
}

export interface Options {
  limits: Record<'session_count' | 'concurrency' | 'watch_s' | 'max_duration_s', { min: number; max: number }>
  profiles: { id: string; label: string; kind: SessionType; description: string }[]
}

export interface DetectionSettings {
  weights: Record<string, number>
  review_threshold: number
  suspicious_threshold: number
}
export interface SystemSettings extends DetectionSettings {
  defaults: DetectionSettings
  signals: { key: string; label: string; description: string }[]
}

export interface LogEntry {
  id: number
  created_at: string
  level: 'info' | 'warning' | 'error'
  source: string
  message: string
  experiment_id: number | null
  session_id: string | null
}
