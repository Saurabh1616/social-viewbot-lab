import type { SessionType, Verdict } from './types'

export const TYPES: SessionType[] = ['human_like', 'automated', 'manual']
export const TYPE_LABEL: Record<SessionType, string> = {
  human_like: 'Human-like', automated: 'Automated', manual: 'Manual',
}
export const TYPE_COLOR: Record<SessionType, string> = {
  human_like: 'var(--color-human)', automated: 'var(--color-automated)', manual: 'var(--color-manual)',
}
export const VERDICT_LABEL: Record<Verdict, string> = {
  human: 'Looks human', review: 'Needs review', suspicious: 'Suspicious',
}
export const PLATFORM_LABEL: Record<string, string> = {
  reels: 'Reels', video: 'Video', both: 'Reels and video',
}

export const count = (n: number) => n.toLocaleString()
export const plural = (n: number, one: string, many = `${one}s`) => `${count(n)} ${n === 1 ? one : many}`
export const seconds = (ms: number | null | undefined) => (ms == null ? 'n/a' : `${(ms / 1000).toFixed(1)} s`)
export const millis = (ms: number | null | undefined) => (ms == null ? 'n/a' : `${Math.round(ms)} ms`)
export const percent = (r: number | null | undefined, digits = 0) =>
  r == null ? 'n/a' : `${(r * 100).toFixed(digits)}%`
export const score = (s: number | null | undefined) => (s == null ? 'Not scored' : String(Math.round(s * 100)))

export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
export const timeOfDay = (iso: string) => new Date(iso).toLocaleTimeString()

export function clock(totalSeconds: number) {
  const s = Math.max(0, Math.round(totalSeconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export function duration(totalSeconds: number) {
  const s = Math.max(1, Math.round(totalSeconds))
  if (s < 60) return plural(s, 'second')
  const m = Math.floor(s / 60)
  return s % 60 ? `${m} min ${s % 60} s` : `${m} min`
}

/** Axis label for a time bucket, as precise as the bucket needs. */
export function bucketLabel(iso: string, size: number | null) {
  const d = new Date(iso)
  if (size && size >= 86400) return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  if (size && size >= 3600) {
    return d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric' })
  }
  return d.toLocaleTimeString(undefined, {
    hour: '2-digit', minute: '2-digit', second: size && size < 60 ? '2-digit' : undefined,
  })
}
