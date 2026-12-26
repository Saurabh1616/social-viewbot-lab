import { Repeat, Trash2 } from 'lucide-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { SplitBar } from '../components/charts'
import { LogList } from '../components/LogList'
import { progressParts } from '../components/Monitor'
import { SessionsTable } from '../components/SessionsTable'
import { Tracks, useProfileLabels } from '../components/Tracks'
import { Button, buttonClass, Confirm, ErrorNotice, Facts, Loading, Notice, PageHeader, Panel, StatusMark } from '../components/ui'
import { api } from '../lib/api'
import { clock, count, dateTime, millis, percent, PLATFORM_LABEL, seconds } from '../lib/format'
import { useLab } from '../lib/hooks'

const LIVE = ['queued', 'running', 'paused', 'stopping']

export default function ExperimentDetail() {
  const id = Number(useParams().id)
  const { data: e, error } = useLab(['experiment', id], () => api.experiment(id))
  const { data: tracks } = useLab(['tracks', id], () => api.tracks({ experiment_id: id }, 60))
  const label = useProfileLabels()
  const client = useQueryClient()
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)
  const remove = useMutation({
    mutationFn: () => api.deleteExperiment(id),
    onSuccess: () => {
      navigate('/history')
      client.removeQueries({ queryKey: ['lab', 'experiment', id] })
      void client.invalidateQueries({ queryKey: ['lab'] })
    },
  })

  if (error) return <><PageHeader title="Experiment" /><ErrorNotice error={error} /><Link to="/history" className={buttonClass()}>Back to history</Link></>
  if (!e) return <Loading />
  const { results: r, performance: p, config: c } = e
  const live = LIVE.includes(e.status)

  return (
    <>
      <PageHeader title={e.name}>
        {live ? <Link to="/control" className={buttonClass('primary')}>Open the live monitor</Link> : <>
          <Link to="/control" state={{ from: { name: e.name, config: c } }} className={buttonClass()}><Repeat size={16} aria-hidden />Use these settings again</Link>
          <Button variant="danger" onClick={() => setConfirming(true)}><Trash2 size={16} aria-hidden />Delete</Button>
        </>}
      </PageHeader>
      <p className="flex flex-wrap items-center gap-x-5 text-muted"><StatusMark status={e.status} /><span>{dateTime(e.created_at)}</span></p>
      {e.note && <Notice tone={e.status === 'failed' ? 'error' : 'info'}>{e.note}</Notice>}
      <Panel><SplitBar label="Session outcomes" parts={progressParts(e.progress).filter((x) => live || x.value)} /></Panel>
      <div className="grid gap-5 lg:grid-cols-3">
        <Panel title="Results"><Facts items={[
          ['Detection accuracy', percent(r.detection.accuracy, 1)],
          ['Suspicious sessions', count(r.by_verdict.suspicious)],
          ['Needs review', count(r.by_verdict.review)],
          ['Bots missed', count(r.detection.false_negative)],
          ['People wrongly flagged', count(r.detection.false_positive)],
          ['Average watch time', seconds(r.avg_watch_ms)],
        ]} /></Panel>
        <Panel title="Performance"><Facts items={[
          ['Run time', clock(e.active_seconds)],
          ['Sessions per minute', p?.sessions_per_minute ?? 'n/a'],
          ['Page load, median', millis(p?.page_load_ms_median)],
          ['Page load, 95th percentile', millis(p?.page_load_ms_p95)],
          ['First frame, median', millis(p?.first_frame_ms_median)],
          ['Failed sessions', percent(p?.error_rate, 1)],
        ]} /></Panel>
        <Panel title="Settings"><Facts items={[
          ['Platform', PLATFORM_LABEL[c.platform]],
          ['Sessions, open at once', `${c.session_count}, ${c.concurrency}`],
          ['Automated share', `${c.bot_percent}%`],
          ['Watch time', `${c.min_watch_s} to ${c.max_watch_s} s`],
          ['Seed', String(c.seed)],
          ['Profiles', c.profiles.map(label).join(', ')],
        ]} /></Panel>
      </div>
      {tracks && tracks.length > 0 && (
        <Panel title="Session timelines" note={tracks.length === 60 ? 'The latest 60 sessions.' : undefined}><Tracks tracks={tracks} /></Panel>
      )}
      <SessionsTable filters={{ experiment_id: id }} />
      <Panel title="Log"><LogList experimentId={id} /></Panel>
      {confirming && (
        <Confirm title="Delete this experiment?" action="Delete experiment" busy={remove.isPending} error={remove.error}
          onConfirm={() => remove.mutate()} onClose={() => setConfirming(false)}>
          “{e.name}” and its {count(e.progress.total)} sessions will be removed. This cannot be undone.
        </Confirm>
      )}
    </>
  )
}
