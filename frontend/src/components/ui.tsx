import { CircleAlert, CircleCheck, CircleHelp, Eye, OctagonAlert } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { useEffect, useRef } from 'react'
import { TYPE_COLOR, TYPE_LABEL, VERDICT_LABEL } from '../lib/format'
import type { SessionType, Verdict } from '../lib/types'

const BUTTON = {
  primary: 'bg-linear-to-r from-human to-[#5f9dff] text-graphite font-semibold hover:brightness-110',
  secondary: 'border border-edge hover:border-ink hover:bg-raised',
  danger: 'border border-suspicious text-[#ff908b] hover:bg-suspicious/15',
  quiet: 'text-muted hover:text-ink hover:bg-raised',
}

export function buttonClass(variant: keyof typeof BUTTON = 'secondary') {
  return `inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-md px-3.5 whitespace-nowrap transition-[background-color,border-color,filter] duration-150 disabled:opacity-45 disabled:pointer-events-none ${BUTTON[variant]}`
}

export function Button({ variant, className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof BUTTON
}) {
  return <button type="button" className={`${buttonClass(variant)} ${className}`} {...props} />
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
      <h1>{title}</h1>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  )
}

export function Panel({ title, note, actions, children, className = '' }: {
  title?: string; note?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string
}) {
  return (
    <section className={`min-w-0 rounded-lg bg-panel p-5 ${className}`}>
      {title && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
          <div className="min-w-0 flex-1 basis-56">
            <h2>{title}</h2>
            {note && <p className="max-w-[70ch] text-sm text-muted">{note}</p>}
          </div>
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

export function TypeMark({ type }: { type: SessionType }) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span className="h-3 w-1 rounded-full" style={{ background: TYPE_COLOR[type] }} />
      {TYPE_LABEL[type]}
    </span>
  )
}

const VERDICT_ICON = { human: CircleCheck, review: Eye, suspicious: OctagonAlert }
const VERDICT_TONE = { human: 'text-muted', review: 'text-review', suspicious: 'text-suspicious' }

export function VerdictMark({ verdict, compact }: { verdict: Verdict | null; compact?: boolean }) {
  const Icon = verdict ? VERDICT_ICON[verdict] : CircleHelp
  const label = verdict ? VERDICT_LABEL[verdict] : 'Not scored yet'
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap" title={compact ? label : undefined}>
      <Icon size={16} aria-hidden className={verdict ? VERDICT_TONE[verdict] : 'text-muted'} />
      <span className={compact ? 'sr-only' : ''}>{label}</span>
    </span>
  )
}

const STATUS: Record<string, [string, string]> = {
  queued: ['Starting', 'bg-human'], running: ['Running', 'bg-human animate-pulse'],
  paused: ['Paused', 'bg-review'], stopping: ['Stopping', 'bg-review animate-pulse'],
  completed: ['Completed', 'bg-manual'], stopped: ['Stopped', 'bg-muted'],
  failed: ['Failed', 'bg-suspicious'], interrupted: ['Interrupted', 'bg-suspicious'],
  active: ['Watching', 'bg-human animate-pulse'],
}

export function StatusMark({ status }: { status: string }) {
  const [label, tone] = STATUS[status] ?? [status, 'bg-muted']
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span className={`size-2 rounded-full ${tone}`} />
      {label}
    </span>
  )
}

export function Facts({ items, className = '' }: { items: [string, ReactNode][]; className?: string }) {
  return (
    <dl className={className}>
      {items.map(([label, value]) => (
        <div key={label} className="flex items-baseline justify-between gap-4 border-b py-2 last:border-0">
          <dt className="text-muted">{label}</dt>
          <dd className="min-w-0 text-right font-medium break-words tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

export function Notice({ tone = 'info', children }: { tone?: 'info' | 'error'; children: ReactNode }) {
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`flex items-start gap-2.5 rounded-md border px-3.5 py-2.5 ${tone === 'error' ? 'border-suspicious/60 bg-suspicious/10' : 'bg-raised'}`}
    >
      <CircleAlert size={18} aria-hidden className={`mt-0.5 shrink-0 ${tone === 'error' ? 'text-suspicious' : 'text-muted'}`} />
      <div className="min-w-0 break-words">{children}</div>
    </div>
  )
}

export const ErrorNotice = ({ error }: { error: unknown }) =>
  error ? <Notice tone="error">{error instanceof Error ? error.message : 'Something failed.'}</Notice> : null

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="grid place-items-center gap-4 rounded-md border border-dashed px-6 py-10 text-center text-muted">
      <p className="max-w-[52ch]">{children}</p>
      {action}
    </div>
  )
}

export const Loading = () => <p role="status" className="py-8 text-center text-muted">Loading…</p>

/** Native dialog, so focus trapping, Escape and the backdrop come from the browser. */
export function Dialog({ onClose, label, drawer, children }: {
  onClose: () => void; label: string; drawer?: boolean; children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current
    if (el && !el.open) el.showModal()
    return () => el?.close()
  }, [])
  return (
    <dialog
      ref={ref} aria-label={label}
      onCancel={(e) => { e.preventDefault(); onClose() }}
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}
      className={drawer
        ? 'drawer fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-xl overflow-y-auto border-l bg-panel'
        : 'm-auto w-[min(28rem,calc(100vw-2rem))] rounded-lg border bg-panel'}
    >
      <div className="p-6">{children}</div>
    </dialog>
  )
}

export function Confirm({ title, children, action, busy, error, onConfirm, onClose }: {
  title: string; children: ReactNode; action: string; busy: boolean; error: unknown
  onConfirm: () => void; onClose: () => void
}) {
  return (
    <Dialog label={title} onClose={onClose}>
      <h2 className="mb-2">{title}</h2>
      <p className="mb-5 text-muted">{children}</p>
      <ErrorNotice error={error} />
      <div className="mt-5 flex justify-end gap-2">
        <Button onClick={onClose} autoFocus>Cancel</Button>
        <Button variant="danger" disabled={busy} onClick={onConfirm}>{action}</Button>
      </div>
    </Dialog>
  )
}
