import { Button } from './ui'
import { useFilters } from '../lib/hooks'
import type { Filters } from '../lib/types'

const SELECTS: { key: keyof Filters; label: string; all: string; options: [string, string][] }[] = [
  { key: 'platform', label: 'Platform', all: 'Both platforms', options: [['reels', 'Reels'], ['video', 'Video']] },
  { key: 'session_type', label: 'Session type', all: 'All session types',
    options: [['human_like', 'Human-like'], ['automated', 'Automated'], ['manual', 'Manual']] },
  { key: 'verdict', label: 'Detection status', all: 'Any verdict',
    options: [['human', 'Looks human'], ['review', 'Needs review'], ['suspicious', 'Suspicious']] },
  { key: 'period', label: 'Date', all: 'All time',
    options: [['15m', 'Last 15 minutes'], ['1h', 'Last hour'], ['24h', 'Last 24 hours'], ['7d', 'Last 7 days'], ['custom', 'Custom range']] },
]

export function FilterBar() {
  const { filters, setFilters, active } = useFilters()
  const reversed = filters.period === 'custom' && filters.from && filters.to && filters.from > filters.to
  return (
    <div>
      <div role="group" aria-label="Filters" className="flex flex-wrap items-center gap-2">
        {SELECTS.map(({ key, label, all, options }) => (
          <select
            key={key} aria-label={label} value={filters[key] ?? ''} className="field max-sm:flex-1"
            onChange={(e) => setFilters(key === 'period'
              ? { period: e.target.value, from: undefined, to: undefined }
              : { [key]: e.target.value })}
          >
            <option value="">{all}</option>
            {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        ))}
        {filters.period === 'custom' && (['from', 'to'] as const).map((key) => (
          <label key={key} className="flex items-center gap-2 text-muted">
            {key === 'from' ? 'From' : 'To'}
            <input type="datetime-local" className="field text-ink" value={filters[key] ?? ''}
              onChange={(e) => setFilters({ [key]: e.target.value })} />
          </label>
        ))}
        {active && (
          <Button variant="quiet" onClick={() => setFilters({
            platform: undefined, session_type: undefined, verdict: undefined,
            period: undefined, from: undefined, to: undefined,
          })}>Clear filters</Button>
        )}
      </div>
      {reversed && <p role="alert" className="mt-2 text-sm text-review">The start date is after the end date.</p>}
    </div>
  )
}
