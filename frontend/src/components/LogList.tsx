import { CircleAlert, Info, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { api } from '../lib/api'
import { count, dateTime, timeOfDay } from '../lib/format'
import { useLab } from '../lib/hooks'
import { Button, Empty, ErrorNotice, Loading } from './ui'

const ICON = { info: Info, warning: TriangleAlert, error: CircleAlert }
const TONE = { info: 'text-muted', warning: 'text-review', error: 'text-suspicious' }
const PAGE = 50

export function LogList({ experimentId }: { experimentId?: number }) {
  const [level, setLevel] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const { data, error } = useLab(['logs', experimentId, level, limit], () =>
    api.logs({ level: level || undefined, experiment_id: experimentId, limit }))
  return (
    <>
      <select aria-label="Log level" className="field mb-3" value={level}
        onChange={(e) => { setLevel(e.target.value); setLimit(PAGE) }}>
        <option value="">All levels</option>
        <option value="error">Errors</option>
        <option value="warning">Warnings</option>
        <option value="info">Information</option>
      </select>
      <ErrorNotice error={error} />
      {!data && !error && <Loading />}
      {data && !data.items.length && <Empty>{level ? 'Nothing at this level.' : 'Nothing has been logged.'}</Empty>}
      {data && data.items.length > 0 && (
        <ul className="max-h-96 overflow-y-auto text-sm" tabIndex={0} aria-label="Log entries">
          {data.items.map((l) => {
            const Icon = ICON[l.level]
            return (
              <li key={l.id} className="grid grid-cols-[1.25rem_1fr] gap-x-2 border-b py-2 last:border-0 sm:grid-cols-[1.25rem_1fr_auto]">
                <Icon size={16} aria-label={l.level} className={`mt-0.5 ${TONE[l.level]}`} />
                <span className="min-w-0 break-words">{l.message}</span>
                <time dateTime={l.created_at} title={dateTime(l.created_at)} className="text-muted tabular-nums max-sm:col-start-2">
                  {experimentId ? timeOfDay(l.created_at) : dateTime(l.created_at)}
                </time>
              </li>
            )
          })}
        </ul>
      )}
      {data && data.total > data.items.length && limit < 500 && (
        <Button className="mt-3" onClick={() => setLimit(Math.min(500, limit + 150))}>Show more of {count(data.total)}</Button>
      )}
    </>
  )
}
