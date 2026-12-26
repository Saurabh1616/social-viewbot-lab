import { ChevronDown, ChevronUp, Download } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { count, dateTime, PLATFORM_LABEL, score, seconds } from '../lib/format'
import { useLab } from '../lib/hooks'
import type { Filters } from '../lib/types'
import { SessionDrawer } from './SessionDrawer'
import { Button, buttonClass, Empty, ErrorNotice, Loading, Panel, StatusMark, TypeMark, VerdictMark } from './ui'

const PAGE = 15
type Sort = 'started_at' | 'score' | 'watch_ms'

export function SessionsTable({ filters, title = 'Sessions', initialSort = 'started_at' }: {
  filters: Filters; title?: string; initialSort?: Sort
}) {
  const [sort, setSort] = useState<{ by: Sort; order: 'asc' | 'desc' }>({ by: initialSort, order: 'desc' })
  const [page, setPage] = useState(0)
  const [open, setOpen] = useState<string | null>(null)
  const key = JSON.stringify(filters)
  useEffect(() => setPage(0), [key])
  const { data, error } = useLab(['sessions', filters, sort, page], () =>
    api.sessions(filters, { limit: PAGE, offset: page * PAGE, sort: sort.by, order: sort.order }))

  const header = (by: Sort, text: string) => (
    <th className="py-2 pr-4" aria-sort={sort.by === by ? (sort.order === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button type="button" className="inline-flex items-center gap-1 hover:text-ink"
        onClick={() => { setPage(0); setSort({ by, order: sort.by === by && sort.order === 'desc' ? 'asc' : 'desc' }) }}>
        {text}{sort.by === by && (sort.order === 'asc' ? <ChevronUp size={14} /> : <ChevronDown size={14} />)}
      </button>
    </th>
  )

  return (
    <Panel title={title} actions={
      <a className={`${buttonClass()} ${data?.total ? '' : 'pointer-events-none opacity-45'}`}
        aria-disabled={!data?.total} href={api.csvUrl(filters)} download>
        <Download size={16} aria-hidden />Download CSV
      </a>
    }>
      <ErrorNotice error={error} />
      {!data && !error && <Loading />}
      {data && !data.total && <Empty>No sessions match.</Empty>}
      {data && data.total > 0 && (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[46rem] text-sm tabular-nums">
              <thead><tr>
                {header('started_at', 'Started')}
                <th className="pr-4">Actual type</th><th className="pr-4">Profile</th><th className="pr-4">Platform</th>
                {header('watch_ms', 'Watched')}{header('score', 'Score')}<th>Verdict</th>
              </tr></thead>
              <tbody>
                {data.items.map((s) => (
                  <tr key={s.id} onClick={() => setOpen(s.id)} className="cursor-pointer border-t hover:bg-raised">
                    <td className="py-2 pr-4 whitespace-nowrap">
                      <button type="button" className="hover:underline" onClick={(e) => { e.stopPropagation(); setOpen(s.id) }}>
                        {dateTime(s.started_at)}
                      </button>
                    </td>
                    <td className="pr-4"><TypeMark type={s.session_type} /></td>
                    <td className="pr-4 whitespace-nowrap">{s.profile_label ?? 'You'}</td>
                    <td className="pr-4">{PLATFORM_LABEL[s.platform]}</td>
                    <td className="pr-4 whitespace-nowrap">{seconds(s.watch_ms)}</td>
                    <td className="pr-4">{s.score == null ? '' : score(s.score)}</td>
                    <td className="py-1">
                      {s.verdict ? <VerdictMark verdict={s.verdict} /> : <StatusMark status={s.status} />}
                      {s.top_signal && <span className="block text-[13px] text-muted">{s.top_signal}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex items-center justify-between gap-4 text-sm text-muted">
            <span>{count(page * PAGE + 1)} to {count(Math.min(data.total, (page + 1) * PAGE))} of {count(data.total)}</span>
            {data.total > PAGE && (
              <span className="flex gap-2">
                <Button disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
                <Button disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>Next</Button>
              </span>
            )}
          </div>
        </>
      )}
      {open && <SessionDrawer id={open} onClose={() => setOpen(null)} />}
    </Panel>
  )
}
