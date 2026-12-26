import { Download } from 'lucide-react'
import type { ReactNode } from 'react'
import { ActivityChart, Histogram, TrafficChart } from '../components/charts'
import { FilterBar } from '../components/FilterBar'
import { buttonClass, Empty, ErrorNotice, Loading, PageHeader, Panel, TypeMark } from '../components/ui'
import { api } from '../lib/api'
import { count, percent, score, seconds, TYPES } from '../lib/format'
import { useFilters, useLab } from '../lib/hooks'
import type { TypeSummary } from '../lib/types'

const ROWS: [string, (s: TypeSummary) => ReactNode][] = [
  ['Sessions', (s) => count(s.sessions)],
  ['Average watch time', (s) => seconds(s.avg_watch_ms)],
  ['Median watch time', (s) => seconds(s.median_watch_ms)],
  ['Variation in watch time', (s) => percent(s.watch_variation)],
  ['Real interactions per session', (s) => s.avg_interactions.toFixed(1)],
  ['Sessions without interaction', (s) => percent(s.no_interaction_share)],
  ['Page loads per session', (s) => s.avg_page_loads.toFixed(1)],
  ['Different user agents', (s) => count(s.user_agents)],
  ['Average score', (s) => score(s.avg_score)],
  ['Flagged suspicious', (s) => percent(s.suspicious_share)],
]

export default function Traffic() {
  const { filters } = useFilters()
  const { data: series, error } = useLab(['timeseries', filters], () => api.timeseries(filters))
  const { data: comparison } = useLab(['comparison', filters], () => api.comparison(filters))
  const { data: settings } = useLab(['settings'], api.settings)
  if (error) return <><PageHeader title="Traffic analytics" /><ErrorNotice error={error} /></>
  if (!series || !comparison) return <Loading />
  const present = TYPES.filter((t) => comparison.by_type[t])
  const limit = settings?.suspicious_threshold ?? 0.6

  return (
    <>
      <PageHeader title="Traffic analytics">
        <a href={api.csvUrl(filters)} download className={buttonClass()}><Download size={16} aria-hidden />Download CSV</a>
      </PageHeader>
      <FilterBar />
      <div className="grid gap-5 lg:grid-cols-2">
        <TrafficChart data={series} />
        <ActivityChart data={series} />
        <Histogram title="Watch time" note="Scripts bunch up at one length. People spread out." bins={comparison.watch_histogram}
          label={(b) => `${b.from}–${b.to} s`} />
        <Histogram title="Bot-likelihood score" note="The further apart the colours, the better the detector separates them." bins={comparison.score_histogram}
          label={(b) => `${Math.round(b.from * 100)}–${Math.round(b.to * 100)}`}
          marker={{ bin: Math.min(9, Math.floor(limit * 10 + 1e-9)), text: `Suspicious from ${Math.round(limit * 100)}` }} />
      </div>
      <Panel title="People and scripts side by side">
        {!present.length ? <Empty>No sessions match these filters.</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[30rem] tabular-nums">
              <thead><tr><th />{present.map((t) => <th key={t} className="py-2 pr-4 text-ink!"><TypeMark type={t} /></th>)}</tr></thead>
              <tbody>{ROWS.map(([label, value]) => (
                <tr key={label} className="border-t">
                  <th scope="row" className="py-2 pr-4">{label}</th>
                  {present.map((t) => <td key={t} className="pr-4 font-medium">{value(comparison.by_type[t]!)}</td>)}
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  )
}
