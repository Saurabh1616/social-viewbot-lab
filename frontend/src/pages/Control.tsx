import { Play } from 'lucide-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Monitor } from '../components/Monitor'
import { Button, ErrorNotice, Loading, Notice, PageHeader, Panel, TypeMark } from '../components/ui'
import { api } from '../lib/api'
import { duration } from '../lib/format'
import { useLab, useLive } from '../lib/hooks'
import type { ExperimentConfig, ExperimentInput, Options } from '../lib/types'

type Form = Omit<ExperimentInput, 'seed'> & { seed: string }

const BASE: Form = {
  name: 'Balanced mix', platform: 'both', session_count: 40, concurrency: 5, bot_percent: 50,
  min_watch_s: 2, max_watch_s: 10, max_duration_s: 300, profiles: [], seed: '',
}
const PRESETS: { name: string; about: string; values: Partial<Form> }[] = [
  { name: 'Quick check', about: '16 short sessions', values: { session_count: 16, max_watch_s: 6 } },
  { name: 'Balanced mix', about: 'Half people, half scripts', values: {} },
  { name: 'Bot flood', about: '90% automated', values: { session_count: 60, bot_percent: 90, concurrency: 6 } },
  { name: 'People only', about: 'Shows false positives', values: { session_count: 30, bot_percent: 0 } },
]

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block cursor-default!">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
    </label>
  )
}

function NumberField({ label, hint, value, onChange, min, max, step = 1 }: {
  label: string; hint?: string; value: number; min: number; max: number; step?: number
  onChange: (n: number) => void
}) {
  return (
    <Field label={label} hint={hint ?? `${min} to ${max}`}>
      <input type="number" required className="field w-full" min={min} max={max} step={step}
        value={Number.isNaN(value) ? '' : value} onChange={(e) => onChange(e.target.valueAsNumber)} />
    </Field>
  )
}

function ExperimentForm({ options, from }: { options: Options; from?: { name: string; config: ExperimentConfig } }) {
  const client = useQueryClient()
  const everyone = options.profiles.map((p) => p.id)
  const [form, setForm] = useState<Form>(() => from
    ? { ...BASE, ...from.config, name: from.name, seed: String(from.config.seed) }
    : { ...BASE, profiles: everyone })
  const set = (patch: Partial<Form>) => setForm((f) => ({ ...f, ...patch }))
  const start = useMutation({
    mutationFn: () => api.start({ ...form, seed: form.seed === '' ? undefined : Number(form.seed) }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['live'] }),
  })

  const { limits } = options
  const kinds = new Set(options.profiles.filter((p) => form.profiles.includes(p.id)).map((p) => p.kind))
  const problem = form.max_watch_s <= form.min_watch_s ? 'The longest watch time must be greater than the shortest.'
    : form.bot_percent > 0 && !kinds.has('automated') ? 'Select an automated profile, or set the automated share to 0%.'
      : form.bot_percent < 100 && !kinds.has('human_like') ? 'Select a human-like profile, or set the automated share to 100%.'
        : null
  const estimate = (form.session_count * ((form.min_watch_s + form.max_watch_s) / 2 + 1)) / form.concurrency

  const submit = (e: FormEvent) => { e.preventDefault(); if (!problem) start.mutate() }

  return (
    <form onSubmit={submit} className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_24rem]">
      <Panel title="New experiment">
        <div role="group" aria-label="Presets" className="mb-6 grid grid-cols-2 gap-2 md:grid-cols-4">
          {PRESETS.map((p) => (
            <button key={p.name} type="button" aria-pressed={form.name === p.name}
              onClick={() => setForm({ ...BASE, profiles: everyone, name: p.name, ...p.values })}
              className="rounded-md border px-3 py-2 text-left transition-colors hover:border-edge hover:bg-raised aria-pressed:border-human aria-pressed:bg-human/10">
              <span className="block font-medium">{p.name}</span>
              <span className="block text-sm text-muted">{p.about}</span>
            </button>
          ))}
        </div>
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Name">
            <input required maxLength={80} className="field w-full" value={form.name} onChange={(e) => set({ name: e.target.value })} />
          </Field>
          <Field label="Platform">
            <select className="field w-full" value={form.platform} onChange={(e) => set({ platform: e.target.value as Form['platform'] })}>
              <option value="both">Both platforms</option>
              <option value="reels">Shortloop (Reels style)</option>
              <option value="video">Longview (YouTube style)</option>
            </select>
          </Field>
          <NumberField label="Sessions" {...limits.session_count} value={form.session_count} onChange={(session_count) => set({ session_count })} />
          <NumberField label="Open at once" {...limits.concurrency} value={form.concurrency} onChange={(concurrency) => set({ concurrency })}
            hint={`${limits.concurrency.min} to ${limits.concurrency.max} browser contexts`} />
          <NumberField label="Shortest watch time (seconds)" {...limits.watch_s} step={0.5} value={form.min_watch_s} onChange={(min_watch_s) => set({ min_watch_s })} />
          <NumberField label="Longest watch time (seconds)" {...limits.watch_s} step={0.5} value={form.max_watch_s} onChange={(max_watch_s) => set({ max_watch_s })} />
          <NumberField label="Time limit (seconds)" {...limits.max_duration_s} value={form.max_duration_s} onChange={(max_duration_s) => set({ max_duration_s })}
            hint="Sessions not started by then are skipped" />
          <Field label="Seed" hint="Same seed, same plan. Leave empty for a random one.">
            <input type="number" min={0} max={2147483647} className="field w-full" value={form.seed} onChange={(e) => set({ seed: e.target.value })} />
          </Field>
          <div className="sm:col-span-2">
            <Field label={`Automated share: ${form.bot_percent}%`}>
              <input type="range" min={0} max={100} step={5} className="w-full" value={form.bot_percent} onChange={(e) => set({ bot_percent: e.target.valueAsNumber })} />
            </Field>
          </div>
        </div>
      </Panel>

      <Panel title="Viewer profiles">
        {(['human_like', 'automated'] as const).map((kind) => (
          <fieldset key={kind} className="mb-4">
            <legend className="mb-1 font-medium"><TypeMark type={kind} /></legend>
            {options.profiles.filter((p) => p.kind === kind).map((p) => (
              <label key={p.id} className="flex gap-3 rounded-md px-2 py-1.5 hover:bg-raised">
                <input type="checkbox" className="mt-1 size-4 shrink-0" checked={form.profiles.includes(p.id)}
                  onChange={(e) => set({ profiles: e.target.checked ? [...form.profiles, p.id] : form.profiles.filter((x) => x !== p.id) })} />
                <span>{p.label}<span className="block text-sm text-muted">{p.description}</span></span>
              </label>
            ))}
          </fieldset>
        ))}
        <div className="space-y-3 border-t pt-4">
          {problem && <Notice>{problem}</Notice>}
          <ErrorNotice error={start.error} />
          <Button type="submit" variant="primary" className="w-full" disabled={Boolean(problem) || start.isPending}>
            <Play size={16} aria-hidden fill="currentColor" />{start.isPending ? 'Starting…' : 'Start experiment'}
          </Button>
          {Number.isFinite(estimate) && (
            <p className="text-center text-sm text-muted">Takes about {duration(Math.min(estimate, form.max_duration_s))}</p>
          )}
        </div>
      </Panel>
    </form>
  )
}

export default function Control() {
  const { data: live, isPending, error } = useLive()
  const { data: options, error: optionsError } = useLab(['options'], api.options)
  const { state } = useLocation() as { state: { from?: { name: string; config: ExperimentConfig } } | null }
  const navigate = useNavigate()
  const [finished, setFinished] = useState<{ id: number; name: string } | null>(null)
  const last = useRef<{ id: number; name: string } | null>(null)

  useEffect(() => {
    if (live) {
      last.current = { id: live.id, name: live.name }
      setFinished(null)
      if (state) navigate('.', { replace: true, state: null }) // the copied settings are used up
    } else if (live === null && last.current) {
      setFinished(last.current)
      last.current = null
    }
  }, [live, state, navigate])

  return (
    <>
      <PageHeader title="Experiment control" />
      <ErrorNotice error={error ?? optionsError} />
      {finished && (
        <Notice>
          <span className="mr-4">“{finished.name}” has finished.</span>
          <Link to={`/history/${finished.id}`} className="font-medium underline underline-offset-4">See the results</Link>
        </Notice>
      )}
      {isPending ? <Loading /> : live ? <Monitor experiment={live} />
        : options ? <ExperimentForm options={options} from={state?.from} /> : null}
      {!live && !isPending && !finished && (
        <p className="text-sm text-muted">Earlier runs are in the <Link className="underline underline-offset-4 hover:text-ink" to="/history">experiment history</Link>.</p>
      )}
    </>
  )
}
