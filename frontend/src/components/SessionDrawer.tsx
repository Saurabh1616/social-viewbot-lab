import { X } from 'lucide-react'
import { api } from '../lib/api'
import { dateTime, millis, PLATFORM_LABEL, plural, score, seconds } from '../lib/format'
import { useLab } from '../lib/hooks'
import type { SessionDetail } from '../lib/types'
import { Button, Dialog, Empty, ErrorNotice, Facts, Loading, StatusMark, TypeMark, VerdictMark } from './ui'

export const EVENT_LABEL: Record<string, string> = {
  play: 'Playback started', pause: 'Playback paused', seek: 'Jumped to another point', ended: 'Reached the end',
  first_frame: 'First frame shown', visible: 'Tab became visible', hidden: 'Tab was hidden',
  pointer: 'Pointer moved', click: 'Click', scroll: 'Scroll', key: 'Key pressed',
}

export function EventLog({ events }: { events: SessionDetail['events'] }) {
  if (!events.length) return <Empty>No events were recorded.</Empty>
  return (
    <div className="max-h-80 overflow-y-auto" tabIndex={0} role="region" aria-label="Browser events">
      <table className="w-full text-sm tabular-nums">
        <thead className="sticky top-0 bg-panel"><tr><th className="py-1.5">Time</th><th>Event</th><th>Video position</th></tr></thead>
        <tbody>
          {events.map((e, i) => (
            <tr key={i} className="border-t">
              <td className="py-1.5 pr-3 text-muted">{(e.t_ms / 1000).toFixed(2)} s</td>
              <td className="pr-3">{EVENT_LABEL[e.type] ?? e.type}{e.trusted === false && <span className="text-suspicious"> (scripted)</span>}</td>
              <td className="text-muted">{(e.position_ms / 1000).toFixed(1)} s</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function SessionDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const { data: s, error } = useLab(['session', id], () => api.session(id))
  return (
    <Dialog drawer label="Session details" onClose={onClose}>
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <h2 className="text-xl">{s?.profile_label ?? (s ? 'Manual session' : 'Session')}</h2>
          {s && <p className="text-muted">{s.video_title}</p>}
        </div>
        <Button variant="quiet" aria-label="Close" onClick={onClose} className="px-2!"><X size={18} /></Button>
      </div>
      <ErrorNotice error={error} />
      {!s && !error && <Loading />}
      {s && (
        <div className="space-y-7">
          <section>
            <div className="flex items-center justify-between gap-4 text-lg font-medium">
              <VerdictMark verdict={s.verdict} />
              {s.score != null && <span className="tabular-nums">{score(s.score)}<span className="text-sm text-muted"> of 100 bot likelihood</span></span>}
            </div>
            {s.score != null && (
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-raised">
                <div className="h-full rounded-full" style={{
                  width: `${s.score * 100}%`,
                  background: `var(--color-${s.verdict === 'human' ? 'muted' : s.verdict})`,
                }} />
              </div>
            )}
            {s.error && <div className="mt-3"><ErrorNotice error={new Error(s.error)} /></div>}
          </section>

          <section>
            <h2 className="mb-1">Why this score</h2>
            {s.verdict === null ? <p className="text-muted">The session is scored when it ends.</p>
              : !s.signals.length ? <p className="text-muted">No detection signal fired.</p> : (
                <ul>
                  {s.signals.map((g) => (
                    <li key={g.key} className="border-b py-3 last:border-0">
                      <div className="flex items-baseline justify-between gap-4">
                        <span className="font-medium">{g.label}</span>
                        <span className="tabular-nums">+{(g.contribution * 100).toFixed(0)}</span>
                      </div>
                      <p className="text-sm text-muted">{g.explanation}</p>
                    </li>
                  ))}
                </ul>
              )}
          </section>

          <section>
            <h2 className="mb-1">Session</h2>
            <Facts items={[
              ['Actual type', <TypeMark key="t" type={s.session_type} />],
              ['Status', <StatusMark key="s" status={s.status} />],
              ['Platform', PLATFORM_LABEL[s.platform]],
              ['Started', dateTime(s.started_at)],
              ['Watched', `${seconds(s.watch_ms)} of ${seconds(s.duration_ms)} open`],
              ['Page loads and plays', `${s.page_loads} and ${s.play_count}`],
              ['Real interactions', s.trusted_interactions],
              ['Scripted interactions', s.synthetic_interactions],
              ['Counted as a view', s.counted_view ? 'Yes' : 'No'],
              ['Page load', millis(s.page_load_ms)],
              ['First frame', millis(s.first_frame_ms)],
              ['Window', `${s.viewport}, ${s.language}`],
              ['Automation flag', s.webdriver ? 'Set (not scored)' : 'Not set'],
            ]} />
            <p className="mt-3 text-sm break-words text-muted">{s.user_agent}</p>
          </section>

          <section>
            <h2 className="mb-2">{plural(s.events.length, 'browser event')}</h2>
            <EventLog events={s.events} />
          </section>
        </div>
      )}
    </Dialog>
  )
}
