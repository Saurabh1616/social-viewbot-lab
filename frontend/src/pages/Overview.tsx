import { Link } from 'react-router-dom'
import { ActivityChart, SplitBar, TrafficChart } from '../components/charts'
import { FilterBar } from '../components/FilterBar'
import { SessionsTable } from '../components/SessionsTable'
import { Tracks } from '../components/Tracks'
import { buttonClass, Empty, ErrorNotice, Facts, Loading, PageHeader, Panel } from '../components/ui'
import { api } from '../lib/api'
import { count, percent, seconds } from '../lib/format'
import { useFilters, useLab } from '../lib/hooks'

export default function Overview() {
  const { filters, active } = useFilters()
  const { data: o, error } = useLab(['overview', filters], () => api.overview(filters))
  const { data: series } = useLab(['timeseries', filters], () => api.timeseries(filters))
  const { data: tracks } = useLab(['tracks', filters], () => api.tracks(filters, 48))

  if (error) return <><PageHeader title="Overview" /><ErrorNotice error={error} /></>
  if (!o) return <Loading />
  if (!o.total_sessions && !active) {
    return (
      <>
        <PageHeader title="Overview" />
        <Empty action={<div className="flex flex-wrap justify-center gap-2">
          <Link to="/control" className={buttonClass('primary')}>Set up an experiment</Link>
          <Link to="/instagram" className={buttonClass()}>Watch a reel yourself</Link>
        </div>}>
          The lab has no traffic yet. Run an experiment to send simulated viewers to the mock platforms, or watch something yourself and see how the detector reads you.
        </Empty>
      </>
    )
  }

  const filtered = o.counted_views - o.verified_views
  return (
    <>
      <PageHeader title="Overview"><FilterBar /></PageHeader>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_21rem]">
        <Panel>
          <p className="max-w-[24ch] text-3xl leading-[1.12] font-[640] tracking-tight text-balance font-stretch-expanded sm:text-4xl">
            {o.counted_views === 0 ? 'No views were counted for this traffic.'
              : filtered === 0 ? `All ${count(o.counted_views)} counted views hold up.`
                : `${count(o.verified_views)} of ${count(o.counted_views)} counted views hold up.`}
          </p>
          <p className="mt-2 mb-5 max-w-[62ch] text-muted">
            The mock platforms count a view as soon as someone watches long enough. {filtered > 0
              && `Dropping the sessions the detector finds suspicious removes ${percent(filtered / o.counted_views)} of them.`}
          </p>
          <SplitBar label="Sessions by actual type" parts={[
            { name: 'human-like', value: o.by_type.human_like, color: 'var(--color-human)' },
            { name: 'automated', value: o.by_type.automated, color: 'var(--color-automated)' },
            { name: 'manual', value: o.by_type.manual, color: 'var(--color-manual)' },
          ]} />
          <div className="mt-7 mb-3">
            <h2>Session timelines</h2>
            <p className="max-w-[70ch] text-sm text-muted">
              The latest {tracks?.length ?? ''} sessions. People leave uneven marks. Scripts repeat themselves, so their marks line up in columns.
            </p>
          </div>
          {tracks?.length ? <Tracks tracks={tracks} /> : <Empty>No sessions match these filters.</Empty>}
        </Panel>

        <Panel title="At a glance" className="self-start xl:sticky xl:top-8">
          <Facts items={[
            ['Simulated sessions', count(o.by_type.human_like + o.by_type.automated)],
            ['Human-like test sessions', count(o.by_type.human_like)],
            ['Automated test sessions', count(o.by_type.automated)],
            ['Manual sessions', count(o.by_type.manual)],
            ['Mock video plays', count(o.total_plays)],
            ['Average watch time', seconds(o.avg_watch_ms)],
            ['Suspicious sessions', count(o.by_verdict.suspicious)],
            ['Needs review', count(o.by_verdict.review)],
            ['Detection accuracy', percent(o.detection.accuracy, 1)],
          ]} />
          <p className="mt-3 text-sm text-muted">
            {o.detection.labelled
              ? `Accuracy compares ${count(o.detection.labelled)} verdicts with what each simulated session really was. “Needs review” counts as not flagged.`
              : 'Accuracy appears once simulated sessions have been scored.'}
          </p>
        </Panel>
      </div>

      {series && (
        <div className="grid gap-5 lg:grid-cols-2">
          <TrafficChart data={series} />
          <ActivityChart data={series} />
        </div>
      )}
      <SessionsTable title="Detection results" filters={filters} />
    </>
  )
}
