import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { LogList } from '../components/LogList'
import { Button, Confirm, ErrorNotice, Facts, Loading, Notice, PageHeader, Panel } from '../components/ui'
import { api } from '../lib/api'
import { plural } from '../lib/format'
import { useLab } from '../lib/hooks'
import type { DetectionSettings, SystemSettings } from '../lib/types'

const pick = ({ weights, review_threshold, suspicious_threshold }: DetectionSettings): DetectionSettings =>
  ({ weights, review_threshold, suspicious_threshold })

function Slider({ label, hint, value, min, max, onChange }: {
  label: string; hint: string; value: number; min: number; max: number; onChange: (v: number) => void
}) {
  return (
    <label className="grid items-center gap-x-6 gap-y-1 border-b py-3 last:border-0 grid-cols-[minmax(0,1fr)_2.5rem] sm:grid-cols-[minmax(0,1fr)_14rem_2.5rem]">
      <span className="max-sm:col-span-2"><span className="block font-medium">{label}</span><span className="block text-sm text-muted">{hint}</span></span>
      <input type="range" min={min} max={max} value={Math.round(value * 100)} onChange={(e) => onChange(e.target.valueAsNumber / 100)} />
      <output className="text-right font-medium tabular-nums">{Math.round(value * 100)}</output>
    </label>
  )
}

function DetectionForm({ saved }: { saved: SystemSettings }) {
  const client = useQueryClient()
  const [draft, setDraft] = useState(() => pick(saved))
  const done = (next: SystemSettings) => {
    setDraft(pick(next))
    client.setQueryData(['lab', 'settings'], next)
    void client.invalidateQueries({ queryKey: ['lab'] })
  }
  const save = useMutation({ mutationFn: () => api.saveSettings(draft), onSuccess: done })
  const reset = useMutation({ mutationFn: api.resetSettings, onSuccess: done })
  const change = (patch: Partial<DetectionSettings>) => { save.reset(); reset.reset(); setDraft({ ...draft, ...patch }) }

  const same = (a: DetectionSettings, b: DetectionSettings) =>
    a.review_threshold === b.review_threshold && a.suspicious_threshold === b.suspicious_threshold
    && saved.signals.every((s) => a.weights[s.key] === b.weights[s.key])
  const invalid = draft.review_threshold >= draft.suspicious_threshold
  const busy = save.isPending || reset.isPending
  const result = save.data ?? reset.data

  return (
    <Panel title="Detection" note="A weight is the score a signal gives on its own at full strength. Zero switches it off. Saving rescores every stored session.">
      {saved.signals.map((s) => (
        <Slider key={s.key} label={s.label} hint={s.description} min={0} max={95} value={draft.weights[s.key]}
          onChange={(v) => change({ weights: { ...draft.weights, [s.key]: v } })} />
      ))}
      <h2 className="mt-6 mb-1">Thresholds</h2>
      <Slider label="Needs review from" hint="Scores below this look human." min={1} max={99} value={draft.review_threshold} onChange={(v) => change({ review_threshold: v })} />
      <Slider label="Suspicious from" hint="These sessions are flagged and their views are not counted as verified." min={1} max={100} value={draft.suspicious_threshold} onChange={(v) => change({ suspicious_threshold: v })} />
      <div className="mt-4 space-y-3">
        {invalid && <Notice>“Needs review” must start below “Suspicious”.</Notice>}
        <ErrorNotice error={save.error ?? reset.error} />
        {result && <Notice>Saved. {plural(result.rescored, 'session')} rescored.</Notice>}
        <div className="flex flex-wrap gap-2">
          <Button variant="primary" disabled={busy || invalid || same(draft, saved)} onClick={() => { reset.reset(); save.mutate() }}>Save and rescore</Button>
          <Button disabled={busy || (same(saved, saved.defaults) && same(draft, saved.defaults))} onClick={() => { save.reset(); reset.mutate() }}>Restore defaults</Button>
        </div>
      </div>
    </Panel>
  )
}

export default function Settings() {
  const client = useQueryClient()
  const { data: settings, error } = useLab(['settings'], api.settings)
  const { data: health } = useLab(['health'], api.health)
  const [confirming, setConfirming] = useState(false)
  const clear = useMutation({
    mutationFn: api.clearData,
    onSuccess: () => { setConfirming(false); void client.invalidateQueries({ queryKey: ['lab'] }) },
  })
  return (
    <>
      <PageHeader title="Settings" />
      <ErrorNotice error={error} />
      {!settings && !error && <Loading />}
      {settings && <DetectionForm saved={settings} />}
      {health && (
        <Panel title="This lab" note="Set in the .env file and read when the server starts.">
          <Facts items={[
            ['Mock platform address', health.target],
            ['Database file', health.database],
            ['Browser windows', health.headless ? 'Hidden' : 'Visible'],
          ]} />
        </Panel>
      )}
      <Panel title="Log"><LogList /></Panel>
      <Panel title="Data" note="Removes every experiment, session and log entry. Detection settings stay."
        actions={<Button variant="danger" onClick={() => setConfirming(true)}>Clear all data</Button>}>
        {clear.isSuccess && <Notice>All data was cleared.</Notice>}
      </Panel>
      {confirming && (
        <Confirm title="Clear all data?" action="Clear all data" busy={clear.isPending} error={clear.error}
          onConfirm={() => clear.mutate()} onClose={() => setConfirming(false)}>
          Every experiment, session, event and log entry will be deleted. This cannot be undone.
        </Confirm>
      )}
    </>
  )
}
