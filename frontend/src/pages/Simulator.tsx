import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Play, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { EventLog } from '../components/SessionDrawer'
import { SessionsTable } from '../components/SessionsTable'
import { Button, ErrorNotice, Facts, Loading, PageHeader, Panel, StatusMark, VerdictMark } from '../components/ui'
import { api } from '../lib/api'
import { clock, count, plural, score, seconds } from '../lib/format'
import { useLab } from '../lib/hooks'
import type { Platform } from '../lib/types'

const COPY = {
  reels: {
    title: 'Instagram simulator', name: 'Shortloop',
    intro: 'Shortloop is a mock vertical video feed in the style of Instagram Reels. A view counts after 1 second.',
    frame: 'mx-auto aspect-[9/16] w-full max-w-[23rem]',
  },
  video: {
    title: 'YouTube simulator', name: 'Longview',
    intro: 'Longview is a mock video site in the style of YouTube. A view counts after 3 seconds.',
    frame: 'h-[36rem] w-full',
  },
}

function YourSession({ id }: { id: string }) {
  const { data: s, error } = useQuery({
    queryKey: ['lab', 'session', id], queryFn: () => api.session(id),
    refetchInterval: (q) => (q.state.data?.verdict ? false : 1000),
  })
  if (error) return <ErrorNotice error={error} />
  if (!s) return <Loading />
  return (
    <>
      <Facts className="mb-4" items={[
        ['Status', <StatusMark key="s" status={s.status} />],
        ['Watched', seconds(s.watch_ms)],
        ['Real interactions', s.trusted_interactions],
        ['Counted as a view', s.counted_view ? 'Yes' : 'Not yet'],
        ['Verdict', s.verdict
          ? <span key="v" className="inline-flex gap-2"><VerdictMark verdict={s.verdict} />{score(s.score)}</span>
          : 'Scored when you end the session'],
      ]} />
      <EventLog events={s.events.slice().reverse()} />
    </>
  )
}

export default function Simulator({ platform }: { platform: Platform }) {
  const copy = COPY[platform]
  const { data: videos, error } = useLab(['videos'], api.videos)
  const { data: overview } = useLab(['overview', { platform }], () => api.overview({ platform }))
  const mine = videos?.filter((v) => v.platform === platform) ?? []
  const [picked, setPicked] = useState<string | null>(null)
  const [watching, setWatching] = useState(false)
  const [sessionId, setSessionId] = useState<string | null>(null)
  const frame = useRef<HTMLIFrameElement>(null)
  const video = mine.find((v) => v.id === picked) ?? mine[0]

  // Keep the counts current while you watch, and once more after you leave.
  const client = useQueryClient()
  useEffect(() => {
    if (!watching) return
    const refresh = () => void client.invalidateQueries({ queryKey: ['lab'] })
    const timer = setInterval(refresh, 2000)
    return () => { clearInterval(timer); setTimeout(refresh, 500) }
  }, [watching, client])

  // The mock page announces its session id, including after moving to the next reel.
  useEffect(() => {
    const onMessage = (e: MessageEvent<{ source?: string; sessionId?: string }>) => {
      if (e.origin === location.origin && e.source === frame.current?.contentWindow
        && e.data?.source === 'viewbot-lab' && e.data.sessionId) {
        setSessionId(e.data.sessionId)
      }
    }
    addEventListener('message', onMessage)
    return () => removeEventListener('message', onMessage)
  }, [])

  return (
    <>
      <PageHeader title={copy.title} />
      <p className="max-w-[70ch] text-muted">
        {copy.intro} It runs on this machine, and it is the only place experiments send traffic.
      </p>
      <ErrorNotice error={error} />
      {video && (
        <div className={`grid gap-5 ${platform === 'reels' ? 'lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]' : 'xl:grid-cols-[minmax(0,1fr)_23rem]'}`}>
          <Panel className="self-start">
            <div className={`relative overflow-hidden rounded-md bg-graphite ${copy.frame}`}>
              {watching ? (
                <iframe ref={frame} title={`${copy.name}, mock platform`} src={video.page} allow="autoplay" className="size-full" />
              ) : (
                <>
                  <img src={video.poster} alt="" className="size-full object-cover opacity-60" />
                  <div className="absolute inset-0 grid place-items-center">
                    <Button variant="primary" onClick={() => { setSessionId(null); setWatching(true) }}>
                      <Play size={16} aria-hidden fill="currentColor" />Watch as yourself
                    </Button>
                  </div>
                </>
              )}
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-muted">
                {watching ? 'Move the pointer, pause or skip, then end the session.' : 'Starts a manual session that the detector scores like any other.'}
              </p>
              {watching && <Button onClick={() => setWatching(false)}><Square size={14} aria-hidden fill="currentColor" />End session</Button>}
            </div>
          </Panel>

          <div className="min-w-0 space-y-5">
            {sessionId && <Panel title="Your session"><YourSession key={sessionId} id={sessionId} /></Panel>}
            <Panel title={`${copy.name} content`}>
              <ul className="space-y-1">
                {mine.map((v) => (
                  <li key={v.id}>
                    <button type="button" aria-pressed={v.id === video.id}
                      onClick={() => { setPicked(v.id); setWatching(false); setSessionId(null) }}
                      className={`flex w-full items-center gap-3 rounded-md p-2 text-left ${v.id === video.id ? 'bg-raised' : 'hover:bg-raised/60'}`}>
                      <img src={v.poster} alt="" className={`rounded object-cover ${platform === 'reels' ? 'h-16 w-9' : 'h-12 w-20'}`} />
                      <span className="min-w-0">
                        <span className="block font-medium">{v.title}</span>
                        <span className="block text-sm text-muted">{v.creator}, {clock(v.duration_s)}, {plural(v.views, 'view')}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </Panel>
            {overview && (
              <Panel title="All sessions here">
                <Facts items={[
                  ['Sessions', count(overview.total_sessions)],
                  ['Plays', count(overview.total_plays)],
                  ['Counted views', count(overview.counted_views)],
                  ['Views left after detection', count(overview.verified_views)],
                  ['Average watch time', seconds(overview.avg_watch_ms)],
                  ['Open right now', count(overview.active)],
                ]} />
              </Panel>
            )}
          </div>
        </div>
      )}
      <SessionsTable title={`Sessions on ${copy.name}`} filters={{ platform }} />
    </>
  )
}
