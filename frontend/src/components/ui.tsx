import { CircleAlert, Upload, X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, type Job, type Lang } from '../lib/api'
import { go, useStore } from '../lib/store'
import Kolam, { KolamDots } from './Kolam'

export function Notice({ children, tone = 'bad' }: { children: ReactNode; tone?: 'bad' | 'warn' }) {
  return <div className={`notice ${tone}`} role={tone === 'bad' ? 'alert' : 'status'}><CircleAlert size={18} /><div>{children}</div></div>
}

export function Dropzone({ onFile, accept, title, hint, busy }: {
  onFile: (f: File) => void; accept: string; title: string; hint: string; busy?: string | null
}) {
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  return (
    <button
      type="button" className={`dropzone ${over ? 'over' : ''}`} disabled={!!busy}
      onClick={() => input.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files[0]; if (f && !busy) onFile(f) }}
    >
      <Upload size={26} />
      <strong>{busy ?? title}</strong>
      <span>{hint}</span>
      <input ref={input} type="file" accept={accept} hidden onClick={(e) => e.stopPropagation()}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onFile(f) }} />
    </button>
  )
}

export function JobProgress({ job, label }: { job: Job; label?: string }) {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    setSlow(false)
    const t = setTimeout(() => setSlow(true), 15_000)
    return () => clearTimeout(t)
  }, [job.stage])
  return (
    <div className="job" role="status">
      <div className="job-line">
        <span>{label && <strong>{label} </strong>}{job.stage}</span>
        <button type="button" className="quiet" onClick={() => api.post(`/jobs/${job.id}/cancel`)}><X size={16} /> Cancel</button>
      </div>
      <progress value={job.status === 'queued' ? undefined : job.progress} max={1} />
      {slow && job.stage.startsWith('Loading') && <p className="hint">The first time, the model has to be downloaded. This can take several minutes and only happens once.</p>}
    </div>
  )
}

/** Deleting asks once more in place, instead of with a pop-up. */
export function DeleteButton({ onDelete, what }: { onDelete: () => void; what: string }) {
  const [sure, setSure] = useState(false)
  useEffect(() => {
    if (!sure) return
    const t = setTimeout(() => setSure(false), 4000)
    return () => clearTimeout(t)
  }, [sure])
  return (
    <button type="button" className={sure ? 'quiet danger' : 'quiet'} onClick={() => (sure ? onDelete() : setSure(true))} aria-label={`Delete ${what}`}>
      {sure ? 'Delete for good?' : 'Delete'}
    </button>
  )
}

export function LanguageSelect({ value, onChange, label = 'Language' }: { value: Lang; onChange: (l: Lang) => void; label?: string }) {
  const { info } = useStore()
  return (
    <label className="field">
      <span>{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value as Lang)}>
        {Object.entries(info.languages).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
    </label>
  )
}

export function VoicePicker({ value, onChange }: { value: string | null; onChange: (id: string) => void }) {
  const { voices } = useStore()
  return (
    <fieldset className="voice-picker">
      <legend>Voice</legend>
      <div>
        {voices.map((v) => (
          <label key={v.id}>
            <input type="radio" name="voice" checked={value === v.id} onChange={() => onChange(v.id)} />
            <Kolam signature={v.signature} size={52} />
            <span>{v.name}</span>
          </label>
        ))}
        <button type="button" onClick={() => go('/voices/new')}><KolamDots size={52} /><span>New voice</span></button>
      </div>
    </fieldset>
  )
}

export function Choice<T extends string>({ legend, value, onChange, options }: {
  legend: string; value: T; onChange: (v: T) => void; options: { value: T; label: string; note?: string }[]
}) {
  return (
    <fieldset className="choice">
      <legend>{legend}</legend>
      {options.map((o) => (
        <label key={o.value}>
          <input type="radio" name={legend} checked={value === o.value} onChange={() => onChange(o.value)} />
          <span><strong>{o.label}</strong>{o.note && <small>{o.note}</small>}</span>
        </label>
      ))}
    </fieldset>
  )
}

export function useError() {
  const [error, setError] = useState<string | null>(null)
  /** Run an action and show its message if it fails. */
  const attempt = async (fn: () => Promise<unknown>) => {
    setError(null)
    try { await fn() } catch (e) { setError((e as Error).message) }
  }
  return { error, setError, attempt }
}
