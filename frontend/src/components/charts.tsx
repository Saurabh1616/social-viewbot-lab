import { Table2, ChartColumn } from 'lucide-react'
import type { ReactNode } from 'react'
import { useState } from 'react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { bucketLabel, count, TYPE_COLOR, TYPE_LABEL, TYPES } from '../lib/format'
import type { Bin, ByType, Timeseries } from '../lib/types'
import { Empty, Panel } from './ui'

const AXIS = { stroke: 'var(--color-line)', tick: { fill: 'var(--color-muted)', fontSize: 12 }, tickLine: false } as const
const MARGIN = { top: 12, right: 8, bottom: 0, left: 0 }
const GRID = <CartesianGrid vertical={false} stroke="var(--color-line)" />

export function Legend({ types = TYPES }: { types?: typeof TYPES }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
      {types.map((t) => (
        <li key={t} className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-[3px]" style={{ background: TYPE_COLOR[t] }} />{TYPE_LABEL[t]}
        </li>
      ))}
    </ul>
  )
}

interface TableData { columns: string[]; rows: (string | number)[][] }

/** A chart with its legend and an equivalent table one click away. */
export function ChartPanel({ title, note, legend, empty, table, children }: {
  title: string; note?: string; legend?: ReactNode; empty?: boolean; table: TableData; children: ReactNode
}) {
  const [asTable, setAsTable] = useState(false)
  const Icon = asTable ? ChartColumn : Table2
  return (
    <Panel title={title} note={note} actions={!empty && (
      <button type="button" onClick={() => setAsTable(!asTable)}
        className="inline-flex items-center gap-1.5 rounded px-1.5 py-1 text-sm text-muted hover:text-ink">
        <Icon size={15} aria-hidden />{asTable ? 'Show chart' : 'Show table'}
      </button>
    )}>
      {empty ? <Empty>No sessions match these filters.</Empty> : asTable ? (
        <div className="max-h-72 overflow-auto" tabIndex={0} role="region" aria-label={`${title}, table`}>
          <table className="w-full text-sm tabular-nums">
            <thead><tr>{table.columns.map((c) => <th key={c} className="sticky top-0 bg-panel py-1.5 pr-4">{c}</th>)}</tr></thead>
            <tbody>{table.rows.map((r, i) => (
              <tr key={i} className="border-t">{r.map((v, j) => <td key={j} className="py-1.5 pr-4">{v}</td>)}</tr>
            ))}</tbody>
          </table>
        </div>
      ) : (
        <>
          {legend && <div className="mb-2">{legend}</div>}
          {children}
        </>
      )}
    </Panel>
  )
}

function Tip({ heading, rows }: { heading: string; rows: [string, string | null, number | string][] }) {
  return (
    <div className="rounded-md border bg-raised px-3 py-2 text-sm shadow-lg shadow-black/40">
      <p className="mb-1 text-muted">{heading}</p>
      {rows.map(([label, color, value]) => (
        <p key={label} className="flex items-center gap-2 tabular-nums">
          {color && <span className="h-3 w-1 rounded-full" style={{ background: color }} />}
          <span className="font-semibold">{value}</span><span className="text-muted">{label}</span>
        </p>
      ))}
    </div>
  )
}

const typeRows = (d: ByType): [string, string, number][] => TYPES.map((t) => [TYPE_LABEL[t], TYPE_COLOR[t], d[t]])

// Bars stack from the baseline; the surface-coloured stroke leaves a gap between segments.
const typeBars = () => TYPES.map((t) => (
  <Bar key={t} dataKey={t} stackId="type" fill={TYPE_COLOR[t]} stroke="var(--color-panel)" strokeWidth={1.5}
    radius={[3, 3, 0, 0]} maxBarSize={24} isAnimationActive={false} />
))

export function TrafficChart({ data }: { data: Timeseries }) {
  const { points, bucket_seconds: size } = data
  return (
    <ChartPanel title="Traffic over time" note="Sessions started, by type" legend={<Legend />} empty={!points.length}
      table={{
        columns: ['Time', ...TYPES.map((t) => TYPE_LABEL[t]), 'Suspicious'],
        rows: points.map((p) => [bucketLabel(p.t, size), ...TYPES.map((t) => p[t]), p.suspicious]),
      }}>
      <ResponsiveContainer width="100%" height={230}>
        <BarChart data={points} margin={MARGIN} accessibilityLayer>
          {GRID}
          <XAxis dataKey="t" tickFormatter={(t: string) => bucketLabel(t, size)} minTickGap={40} {...AXIS} />
          <YAxis allowDecimals={false} width={32} {...AXIS} axisLine={false} />
          <Tooltip cursor={{ fill: 'var(--color-raised)' }} content={({ active, payload }) => {
            const p = payload?.[0]?.payload as Timeseries['points'][number] | undefined
            return active && p ? (
              <Tip heading={bucketLabel(p.t, size)} rows={[...typeRows(p), ['flagged suspicious', null, p.suspicious]]} />
            ) : null
          }} />
          {typeBars()}
        </BarChart>
      </ResponsiveContainer>
    </ChartPanel>
  )
}

export function ActivityChart({ data }: { data: Timeseries }) {
  const { points, bucket_seconds: size } = data
  return (
    <ChartPanel title="Session activity" note="Sessions open during each interval" empty={!points.length}
      table={{ columns: ['Time', 'Open sessions'], rows: points.map((p) => [bucketLabel(p.t, size), p.open]) }}>
      <ResponsiveContainer width="100%" height={254}>
        <AreaChart data={points} margin={MARGIN} accessibilityLayer>
          {GRID}
          <XAxis dataKey="t" tickFormatter={(t: string) => bucketLabel(t, size)} minTickGap={40} {...AXIS} />
          <YAxis allowDecimals={false} width={32} {...AXIS} axisLine={false} />
          <Tooltip cursor={{ stroke: 'var(--color-edge)' }} content={({ active, payload }) => {
            const p = payload?.[0]?.payload as Timeseries['points'][number] | undefined
            return active && p ? <Tip heading={bucketLabel(p.t, size)} rows={[['open', null, p.open]]} /> : null
          }} />
          <Area dataKey="open" type="stepAfter" stroke="var(--color-muted)" strokeWidth={2}
            fill="var(--color-muted)" fillOpacity={0.12} isAnimationActive={false} dot={points.length === 1} />
        </AreaChart>
      </ResponsiveContainer>
    </ChartPanel>
  )
}

export function Histogram({ title, note, bins, label, marker }: {
  title: string; note: string; bins: Bin[]; label: (b: Bin) => string
  marker?: { bin: number; text: string }
}) {
  const data = bins.map((b) => ({ ...b, label: label(b) }))
  const total = bins.reduce((n, b) => n + b.human_like + b.automated + b.manual, 0)
  return (
    <ChartPanel title={title} note={note} legend={<Legend />} empty={!total}
      table={{
        columns: ['Range', ...TYPES.map((t) => TYPE_LABEL[t])],
        rows: data.map((b) => [b.label, ...TYPES.map((t) => b[t])]),
      }}>
      <ResponsiveContainer width="100%" height={230}>
        <BarChart data={data} margin={{ ...MARGIN, top: 22 }} accessibilityLayer>
          {GRID}
          <XAxis dataKey="label" minTickGap={8} {...AXIS} />
          <YAxis allowDecimals={false} width={32} {...AXIS} axisLine={false} />
          <Tooltip cursor={{ fill: 'var(--color-raised)' }} content={({ active, payload }) => {
            const b = payload?.[0]?.payload as (Bin & { label: string }) | undefined
            return active && b ? <Tip heading={b.label} rows={typeRows(b)} /> : null
          }} />
          {marker && data[marker.bin] && (
            <ReferenceLine x={data[marker.bin].label} stroke="var(--color-muted)" strokeWidth={1.5} strokeDasharray="6 4"
              position="start" label={{ value: marker.text, position: 'top', fill: 'var(--color-muted)', fontSize: 12 }} />
          )}
          {typeBars()}
        </BarChart>
      </ResponsiveContainer>
    </ChartPanel>
  )
}

/** One whole split into parts, with the legend carrying names and amounts. */
export function SplitBar({ parts, label }: { parts: { name: string; value: number; color: string }[]; label: string }) {
  const total = parts.reduce((n, p) => n + p.value, 0)
  const shown = parts.filter((p) => p.value > 0)
  return (
    <div>
      <div role="img" aria-label={`${label}: ${parts.map((p) => `${p.name} ${p.value}`).join(', ')}`}
        className="flex h-2 gap-0.5 overflow-hidden rounded-full bg-raised">
        {total > 0 && shown.map((p) => (
          <span key={p.name} className="transition-[flex-grow] duration-500" style={{ flexGrow: p.value, background: p.color }} />
        ))}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {parts.map((p) => (
          <li key={p.name} className="flex items-center gap-1.5">
            <span className="size-2.5 rounded-[3px]" style={{ background: p.color }} />
            <span className="font-medium tabular-nums">{count(p.value)}</span>
            <span className="text-muted">{p.name}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
