import { Link, useNavigate } from 'react-router-dom'
import { buttonClass, Empty, ErrorNotice, Loading, PageHeader, Panel, StatusMark } from '../components/ui'
import { api } from '../lib/api'
import { clock, count, dateTime, percent, PLATFORM_LABEL } from '../lib/format'
import { useLab } from '../lib/hooks'

export default function History() {
  const { data, error } = useLab(['experiments'], api.experiments)
  const navigate = useNavigate()
  return (
    <>
      <PageHeader title="Experiment history">
        <Link to="/control" className={buttonClass()}>New experiment</Link>
      </PageHeader>
      <ErrorNotice error={error} />
      {!data && !error && <Loading />}
      {data && !data.length && <Empty action={<Link to="/control" className={buttonClass('primary')}>Set up an experiment</Link>}>No experiments have run yet.</Empty>}
      {data && data.length > 0 && (
        <Panel>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[52rem] text-sm tabular-nums">
              <thead><tr>{['Experiment', 'Status', 'Platform', 'Sessions', 'Automated share', 'Suspicious', 'Accuracy', 'Run time'].map((h) => <th key={h} className="pr-4 pb-2">{h}</th>)}</tr></thead>
              <tbody>{data.map((e) => (
                <tr key={e.id} onClick={() => navigate(`/history/${e.id}`)} className="cursor-pointer border-t hover:bg-raised">
                  <td className="py-2.5 pr-4">
                    <Link to={`/history/${e.id}`} onClick={(x) => x.stopPropagation()} className="text-[15px] font-medium hover:underline">{e.name}</Link>
                    <span className="block text-muted">{dateTime(e.created_at)}</span>
                  </td>
                  <td className="pr-4"><StatusMark status={e.status} /></td>
                  <td className="pr-4 whitespace-nowrap">{PLATFORM_LABEL[e.platform]}</td>
                  <td className="pr-4">{e.progress.completed} of {e.progress.total}</td>
                  <td className="pr-4">{e.config.bot_percent}%</td>
                  <td className="pr-4">{count(e.results.by_verdict.suspicious)}</td>
                  <td className="pr-4">{percent(e.results.detection.accuracy)}</td>
                  <td className="pr-4">{clock(e.active_seconds)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </Panel>
      )}
    </>
  )
}
