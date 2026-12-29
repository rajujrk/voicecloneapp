import { ArrowLeft, Captions, Download } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { DeleteButton, Dropzone, JobProgress, LanguageSelect, Notice, useError } from '../components/ui'
import { api, clock, when, type Job, type Lang, type Segment, type Transcript, type TranscriptRow } from '../lib/api'
import { go, useJobs, useSaved, useStore } from '../lib/store'

export default function Transcribe({ arg }: { arg: string | null }) {
  return arg ? <Reader key={arg} id={arg} /> : <Start />
}

function Start() {
  const { info, track } = useStore()
  const { error, setError, attempt } = useError()
  const [language, setLanguage] = useSaved<Lang>('transcribe.language', 'en')
  const [uploading, setUploading] = useState<string | null>(null)
  const [rows, setRows] = useState<TranscriptRow[]>([])
  const load = () => { api.get<TranscriptRow[]>('/transcripts').then(setRows).catch((e) => setError(e.message)) }
  useEffect(load, [])
  const jobs = useJobs(['transcript'], (j) => {
    if (j.error) setError(j.error)
    if (j.result) go(`/transcribe/${j.result.transcript_id}`)
  })
  const upload = (file: File) => attempt(async () => {
    setUploading(`Reading ${file.name}`)
    try { track(await api.upload<Job>('/transcripts', file, { language })) } finally { setUploading(null) }
  })
  return (
    <>
      <header className="page-head"><div><h1>Transcribe</h1><p>Get the text out of an audio or video file.</p></div></header>
      <div className="fields"><LanguageSelect value={language} onChange={setLanguage} label="Language spoken" /></div>
      <Dropzone onFile={upload} busy={uploading} accept="audio/*,video/*,.mkv,.m4a"
        title="Choose audio or video, or drop it here" hint="MP3, WAV, M4A, MP4, MOV, MKV, WebM and most other formats." />
      {error && <Notice>{error}</Notice>}
      {jobs.map((j) => <JobProgress key={j.id} job={j} label={j.params.filename} />)}
      <section>
        <h2>Transcripts</h2>
        {!rows.length && <p className="empty">No transcripts yet.</p>}
        <ul className="rows">
          {rows.map((r) => (
            <li key={r.id}>
              <a className="row" href={`#/transcribe/${r.id}`}>
                <Captions size={20} /><span className="row-title">{r.filename}</span><span>{info.languages[r.language]}</span>
                <span className="num">{clock(r.duration)}</span><time>{when(r.created_at)}</time>
              </a>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}

function Reader({ id }: { id: string }) {
  const { error, attempt } = useError()
  const [t, setT] = useState<Transcript | null>(null)
  const [lines, setLines] = useState<Segment[]>([])
  const [now, setNow] = useState(0)
  const [copied, setCopied] = useState(false)
  const [saved, setSaved] = useState(true)
  const media = useRef<HTMLVideoElement>(null)
  const pending = useRef<Promise<unknown>>(Promise.resolve())

  useEffect(() => { attempt(async () => { const r = await api.get<Transcript>(`/transcripts/${id}`); setT(r); setLines(r.segments) }) }, [id])
  const save = () => {
    if (saved) return
    setSaved(true)
    pending.current = attempt(() => api.put(`/transcripts/${id}`, { segments: lines }))
  }
  const exportAs = async (format: string) => {
    save()
    await pending.current
    const a = document.createElement('a')
    a.href = `/api/transcripts/${id}/export?format=${format}`
    a.download = ''
    a.click()
  }
  if (!t) return error ? <Notice>{error}</Notice> : null
  const Player = t.kind === 'video' ? 'video' : 'audio'
  return (
    <>
      <header className="page-head">
        <div><a className="back" href="#/transcribe"><ArrowLeft size={16} /> Transcribe</a><h1 className="file-title">{t.filename}</h1></div>
        <DeleteButton what="this transcript" onDelete={() => attempt(async () => { await api.del(`/transcripts/${id}`); go('/transcribe') })} />
      </header>
      {error && <Notice>{error}</Notice>}
      <div className="reader">
        <div className="reader-side">
          <Player ref={media as never} controls src={`/api/transcripts/${id}/media`} onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} />
          <div className="actions">
            <button onClick={async () => { await navigator.clipboard.writeText(lines.map((l) => l.text).join('\n')); setCopied(true); setTimeout(() => setCopied(false), 1500) }}>{copied ? 'Copied' : 'Copy text'}</button>
            {[['txt', 'Text'], ['srt', 'SRT subtitles'], ['vtt', 'VTT subtitles']].map(([f, label]) => (
              <button key={f} className="secondary" onClick={() => exportAs(f)}><Download size={16} /> {label}</button>
            ))}
          </div>
          <p className="hint">Select a time to jump there. Edit any line; changes save when you leave it.</p>
        </div>
        <Lines lines={lines} lang={t.language} now={now} onBlur={save}
          onChange={(l) => { setLines(l); setSaved(false) }}
          onSeek={(s) => { if (media.current) { media.current.currentTime = s; media.current.play() } }} />
      </div>
    </>
  )
}

/** An editable list of timed lines, shared with the dubbing script. */
export function Lines({ lines, lang, now, onChange, onBlur, onSeek, extra }: {
  lines: Segment[]; lang: Lang; now: number; onChange: (l: Segment[]) => void; onBlur?: () => void
  onSeek: (s: number) => void; extra?: (i: number) => React.ReactNode
}) {
  return (
    <ol className="lines">
      {lines.map((l, i) => (
        <li key={i} className={now >= l.start && now < l.end ? 'current' : ''}>
          <button type="button" className="quiet num" onClick={() => onSeek(l.start)} aria-label={`Play from ${clock(l.start)}`}>{clock(l.start)}</button>
          <textarea rows={1} lang={lang} aria-label={`Line at ${clock(l.start)}`} value={l.text} onBlur={onBlur}
            onChange={(e) => onChange(lines.map((x, k) => (k === i ? { ...x, text: e.target.value } : x)))} />
          {extra?.(i)}
        </li>
      ))}
    </ol>
  )
}
