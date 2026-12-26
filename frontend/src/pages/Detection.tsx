import { Link } from 'react-router-dom'
import { SplitBar } from '../components/charts'
import { FilterBar } from '../components/FilterBar'
import { SessionsTable } from '../components/SessionsTable'
import { Empty, ErrorNotice, Facts, Loading, PageHeader, Panel, TypeMark } from '../components/ui'
import { api } from '../lib/api'
import { count, percent, score, TYPE_COLOR, TYPE_LABEL, TYPES } from '../lib/format'
import { useFilters, useLab } from '../lib/hooks'
import type { Accuracy } from '../lib/types'

function Outcomes({ d }: { d: Accuracy }) {
  const cell = (value: number, text: string, wrong: boolean) => (
    <td className="p-0.5">
      <div className={`rounded-md px-3 py-2.5 ${wrong && value ? 'bg-suspicious/15' : 'bg-raised'}`}>
        <span className="block text-2xl leading-tight font-semibold">{count(value)}</span>
        <span className="text-sm text-muted">{text}</span>
      </div>
    </td>
  )
  return (
    <>
      <table className="mb-4 w-full table-fixed">
        <thead><tr><th className="w-24" /><th className="px-1 pb-1 text-sm">Flagged</th><th className="px-1 pb-1 text-sm">Not flagged</th></tr></thead>
        <tbody>
          <tr><th className="text-sm" scope="row">Automated</th>{cell(d.true_positive, 'caught', false)}{cell(d.false_negative, 'missed', true)}</tr>
          <tr><th className="text-sm" scope="row">Human-like</th>{cell(d.false_positive, 'false alarms', true)}{cell(d.true_negative, 'left alone', false)}</tr>
        </tbody>
      </table>
      <Facts items={[
        ['Accuracy', percent(d.accuracy, 1)],
        ['Flagged sessions that were bots', percent(d.precision, 1)],
        ['Bots that were flagged', percent(d.recall, 1)],
        ['People wrongly flagged', percent(d.false_positive_rate, 1)],
      ]} />
    </>
  )
}

export default function Detection() {
  const { filters } = useFilters()
  const { data: overview, error } = useLab(['overview', filters], () => api.overview(filters))
  const { data: report } = useLab(['signals', filters], () => api.signals(filters))
  if (error) return <><PageHeader title="Bot detection" /><ErrorNotice error={error} /></>
  if (!overview || !report) return <Loading />
  const most = Math.max(1, ...report.signals.map((s) => s.fired))
  const v = overview.by_verdict

  return (
    <>
      <PageHeader title="Bot detection"><FilterBar /></PageHeader>
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_24rem]">
        <Panel title="Signals" note={<>How many sessions each signal fired on. Signals add up to a score from 0 to 100, and their weights are in <Link to="/settings" className="underline underline-offset-4 hover:text-ink">Settings</Link>.</>}>
          {!report.scored ? <Empty>No scored sessions match these filters.</Empty> : (
            <ul>
              {report.signals.map((s) => (
                <li key={s.key} className="border-b py-3 last:border-0">
                  <div className="flex items-baseline justify-between gap-4">
                    <span className="font-medium">{s.label}</span>
                    <span className="font-medium tabular-nums">{count(s.fired)}</span>
                  </div>
                  <p className="text-sm text-muted">{s.description}</p>
                  <div role="img" aria-label={TYPES.map((t) => `${TYPE_LABEL[t]} ${s.by_type[t]}`).join(', ')}
                    title={TYPES.map((t) => `${TYPE_LABEL[t]}: ${s.by_type[t]}`).join('\n')} className="mt-2 flex h-2.5 gap-0.5">
                    {TYPES.filter((t) => s.by_type[t]).map((t) => (
                      <span key={t} className="last:rounded-r-[4px]" style={{ width: `${(s.by_type[t] / most) * 100}%`, background: TYPE_COLOR[t] }} />
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <div className="min-w-0 space-y-5">
          <Panel title="Verdicts">
            <SplitBar label="Sessions by verdict" parts={[
              { name: 'look human', value: v.human, color: 'var(--color-edge)' },
              { name: 'need review', value: v.review, color: 'var(--color-review)' },
              { name: 'suspicious', value: v.suspicious, color: 'var(--color-suspicious)' },
            ]} />
          </Panel>
          <Panel title="Right and wrong calls" note="Simulated sessions only. Only “suspicious” counts as flagged.">
            {overview.detection.labelled ? <Outcomes d={overview.detection} /> : <Empty>No scored test sessions match these filters.</Empty>}
          </Panel>
        </div>
      </div>
      {report.profiles.length > 0 && (
        <Panel title="Results by viewer profile">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[36rem] text-sm tabular-nums">
              <thead><tr><th className="py-2 pr-4">Profile</th><th className="pr-4">Actual type</th><th className="pr-4">Sessions</th><th className="pr-4">Suspicious</th><th className="pr-4">Needs review</th><th>Average score</th></tr></thead>
              <tbody>{report.profiles.map((p) => (
                <tr key={p.id} className="border-t">
                  <td className="py-2 pr-4 font-medium">{p.label}</td><td className="pr-4"><TypeMark type={p.kind} /></td>
                  <td className="pr-4">{count(p.sessions)}</td>
                  <td className="pr-4">{count(p.suspicious)} <span className="text-muted">({percent(p.suspicious / p.sessions)})</span></td>
                  <td className="pr-4">{count(p.review)}</td><td>{score(p.avg_score)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </Panel>
      )}
      <SessionsTable title="Sessions by score" filters={filters} initialSort="score" />
    </>
  )
}
