import { Pause, Play, Square } from 'lucide-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { clock, percent, seconds } from '../lib/format'
import { useLab } from '../lib/hooks'
import type { Experiment } from '../lib/types'
import { SplitBar } from './charts'
import { LogList } from './LogList'
import { Tracks } from './Tracks'
import { Button, Empty, ErrorNotice, Facts, Panel, StatusMark } from './ui'

export function progressParts(p: Experiment['progress']) {
  return [
    { name: 'completed', value: p.completed, color: 'var(--color-human)' },
    { name: 'watching', value: p.active, color: 'var(--color-ink)' },
    { name: 'failed', value: p.failed, color: 'var(--color-suspicious)' },
    { name: 'stopped or skipped', value: p.stopped + p.skipped, color: 'var(--color-edge)' },
    { name: 'waiting', value: p.planned, color: 'var(--color-line)' },
  ]
}

export function Monitor({ experiment: e }: { experiment: Experiment }) {
  const client = useQueryClient()
  const control = useMutation({
    mutationFn: (action: 'pause' | 'resume' | 'stop') => api.control(e.id, action),
    onSettled: () => client.invalidateQueries({ queryKey: ['live'] }),
  })
  const { data: tracks } = useLab(['tracks', e.id], () => api.tracks({ experiment_id: e.id }, 60))
  const stopping = e.status === 'stopping'

  return (
    <>
      <Panel title={e.name} note={<StatusMark status={e.status} />} actions={
        <div className="flex gap-2">
          {e.status === 'paused'
            ? <Button variant="primary" disabled={control.isPending} onClick={() => control.mutate('resume')}><Play size={15} aria-hidden fill="currentColor" />Resume</Button>
            : <Button disabled={control.isPending || stopping || e.status === 'queued'} onClick={() => control.mutate('pause')}><Pause size={15} aria-hidden fill="currentColor" />Pause</Button>}
          <Button variant="danger" disabled={control.isPending || stopping} onClick={() => control.mutate('stop')}><Square size={14} aria-hidden fill="currentColor" />Stop</Button>
        </div>
      }>
        <ErrorNotice error={control.error} />
        <SplitBar label="Session progress" parts={progressParts(e.progress)} />
        {e.status === 'paused' && <p className="mt-3 text-sm text-muted">No new sessions start while paused. Sessions already open finish normally.</p>}
        <div className="mt-5 grid gap-x-10 sm:grid-cols-2">
          <Facts items={[
            ['Time used', `${clock(e.active_seconds)} of ${clock(e.config.max_duration_s)}`],
            ['Average watch time', seconds(e.results.avg_watch_ms)],
            ['Suspicious so far', e.results.by_verdict.suspicious],
          ]} />
          <Facts items={[
            ['Accuracy so far', percent(e.results.detection.accuracy)],
            ['Sessions per minute', e.performance?.sessions_per_minute ?? 'n/a'],
            ['Error rate', percent(e.performance?.error_rate)],
          ]} />
        </div>
      </Panel>
      <Panel title="Live sessions" note="Scores change as more of the batch arrives, because the detector compares sessions with each other.">
        {tracks?.length ? <Tracks tracks={tracks} /> : <Empty>The first session is about to start.</Empty>}
      </Panel>
      <Panel title="Log"><LogList experimentId={e.id} /></Panel>
    </>
  )
}
