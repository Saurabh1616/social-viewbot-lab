import type { CSSProperties } from 'react'
import { useState } from 'react'
import { seconds, TYPE_COLOR, TYPE_LABEL, TYPES } from '../lib/format'
import { useLab } from '../lib/hooks'
import { api } from '../lib/api'
import type { Track } from '../lib/types'
import { SessionDrawer } from './SessionDrawer'
import { VerdictMark } from './ui'

const INPUT = new Set(['pointer', 'scroll', 'click', 'key'])

export function useProfileLabels() {
  const { data } = useLab(['options'], api.options)
  return (id: string | null) => data?.profiles.find((p) => p.id === id)?.label ?? (id ? id : 'You')
}

/**
 * The lab's signature view: every session is one line, time runs left to right
 * and each tick is an event. People leave uneven marks; scripts line up.
 */
export function Tracks({ tracks }: { tracks: Track[] }) {
  const [open, setOpen] = useState<string | null>(null)
  const label = useProfileLabels()
  const longest = Math.max(1000, ...tracks.map((t) => Math.max(t.duration_ms, t.watch_ms)))
  const x = (ms: number) => `${Math.min(100, (ms / longest) * 100)}%`
  const groups = TYPES.map((type) => ({
    type,
    rows: tracks
      .filter((t) => t.session_type === type)
      .sort((a, b) => (a.profile ?? '').localeCompare(b.profile ?? '') || a.started_at.localeCompare(b.started_at)),
  })).filter((g) => g.rows.length)
  const step = [1, 2, 5, 10, 30, 60, 300, 3600].find((s) => longest / 1000 / s <= 8) ?? 86400
  const marks = Array.from({ length: Math.floor(longest / 1000 / step) + 1 }, (_, i) => i * step)

  return (
    <div>
      {groups.map(({ type, rows }) => (
        <div key={type} className="mb-3">
          <p className="mb-1 text-sm">
            <span className="font-medium">{TYPE_LABEL[type]}</span> <span className="text-muted">{rows.length}</span>
          </p>
          {rows.map((t, i) => (
            <button key={t.id} type="button" onClick={() => setOpen(t.id)}
              aria-label={`${label(t.profile)}, watched ${seconds(t.watch_ms)}, ${t.events.length} events. Show details`}
              className="group grid w-full grid-cols-[6.5rem_1fr_1.25rem] items-center gap-3 rounded-sm text-left hover:bg-raised sm:grid-cols-[9rem_1fr_1.25rem]">
              <span className="truncate text-[13px] leading-[15px] text-muted group-hover:text-ink">
                {rows[i - 1]?.profile === t.profile && i > 0 ? '' : label(t.profile)}
              </span>
              <span className="relative block h-[15px]" style={{ '--c': TYPE_COLOR[type] } as CSSProperties}>
                <span className="absolute inset-y-[4px] left-0 rounded-r-[3px] opacity-45" style={{ width: x(t.watch_ms), background: 'var(--c)' }} />
                {t.events.map(([kind, at], j) => (
                  <span key={j} className="absolute w-[2px] rounded-full"
                    style={INPUT.has(kind)
                      ? { left: x(at), top: 1, bottom: 1, background: 'var(--color-ink)' }
                      : { left: x(at), top: 3, bottom: 3, background: 'var(--c)' }} />
                ))}
              </span>
              <VerdictMark verdict={t.verdict} compact />
            </button>
          ))}
        </div>
      ))}
      <div aria-hidden className="grid grid-cols-[6.5rem_1fr_1.25rem] gap-3 text-xs text-muted sm:grid-cols-[9rem_1fr_1.25rem]">
        <span />
        <span className="relative block h-5 border-t pt-1">
          {marks.map((s) => (
            <span key={s} className={`absolute tabular-nums ${s ? '-translate-x-1/2' : ''}`} style={{ left: x(s * 1000) }}>{s} s</span>
          ))}
        </span>
      </div>
      <p className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
        <span className="flex items-center gap-2"><span className="h-[7px] w-5 rounded-r-[3px] bg-human/45" />Time watched</span>
        <span className="flex items-center gap-2"><span className="h-3 w-[2px] bg-ink" />Pointer, scroll, click or key</span>
        <span className="flex items-center gap-2"><span className="h-2 w-[2px] bg-human" />Play, pause or seek</span>
      </p>
      {open && <SessionDrawer id={open} onClose={() => setOpen(null)} />}
    </div>
  )
}
