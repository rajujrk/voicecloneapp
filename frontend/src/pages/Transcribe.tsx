import { ArrowLeft, Captions, Copy, Download } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import MicBooth from '../components/MicBooth'
import { DeleteButton, Dropzone, JobProgress, LanguageSelect, Notice, useError, VoicePicker } from '../components/ui'
import { api, clock, flow, when, withoutTags, type Job, type Lang, type Segment, type Transcript, type TranscriptRow } from '../lib/api'
import { go, useJobs, useSaved, useStore } from '../lib/store'
import { useRecorder } from '../lib/useRecorder'

const LONGEST = 30 * 60 // seconds one recording may last

export default function Transcribe({ arg }: { arg: string | null }) {
  return arg ? <Reader key={arg} id={arg} /> : <Start />
}

function Start() {
  const { info, track } = useStore()
  const { error, setError, attempt } = useError()
  const [language, setLanguage] = useSaved<Lang>('transcribe.language', 'en')
  const [expressions, setExpressions] = useSaved('transcribe.expressions', true)
  const [source, setSource] = useState<'upload' | 'speak'>('upload')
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
    try { track(await api.upload<Job>('/transcripts', file, { language, expressions: String(expressions) })) } finally { setUploading(null) }
  })
  const busy = !!uploading || jobs.length > 0
  const rec = useRecorder(source === 'speak' && !busy, LONGEST, (file) => {
    const name = `Recording ${new Date().toLocaleString([], { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }).replace(/[:/\\]/g, '.')}`
    upload(new File([file], `${name}${file.name.slice(file.name.lastIndexOf('.'))}`, { type: file.type }))
  })
  return (
    <>
      <header className="page-head"><div><h1>Speech to text</h1><p>Speak, or use an audio or video file, and get the text with its expressions marked.</p></div></header>
      {!rec.recording && (
        <>
          <div className="fields"><LanguageSelect value={language} onChange={setLanguage} label="Language spoken" /></div>
          <label className="check">
            <input type="checkbox" checked={expressions} onChange={(e) => setExpressions(e.target.checked)} />
            <span>Mark expressions with tags<small>{info.tags[language].sounds.length
              ? 'Adds sounds such as [laugh] and [sigh], moods such as [happy], and pauses, which your cloned voices can follow.'
              : info.tags[language].moods.length ? 'Adds moods such as [happy] and pauses such as [pause 1], which your cloned voices can follow.'
              : `Adds pauses such as [pause 1]. ${info.languages[language]} voices do not follow moods.`}</small></span>
          </label>
          <div className="tabs" role="tablist">
            <button role="tab" aria-selected={source === 'upload'} onClick={() => setSource('upload')}>Upload a file</button>
            <button role="tab" aria-selected={source === 'speak'} onClick={() => setSource('speak')}>Speak</button>
          </div>
        </>
      )}
      {(error || rec.error) && <Notice>{error ?? rec.error}</Notice>}
      {jobs.map((j) => <JobProgress key={j.id} job={j} label={j.params.filename} />)}
      {source === 'upload'
        ? <Dropzone onFile={upload} busy={uploading} accept="audio/*,video/*,.mkv,.m4a"
            title="Choose audio or video, or drop it here" hint="MP3, WAV, M4A, MP4, MOV, MKV, WebM and most other formats." />
        : !busy && <div className="booth solo"><MicBooth rec={rec} min={1} max={LONGEST} advice="Speak for up to 30 minutes. The text appears when you finish." /></div>}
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
  const [copied, setCopied] = useState<string | null>(null)
  const [saved, setSaved] = useState(true)
  const media = useRef<HTMLVideoElement>(null)
  const pending = useRef<Promise<unknown>>(Promise.resolve())

  useEffect(() => { attempt(async () => { const r = await api.get<Transcript>(`/transcripts/${id}`); setT(r); setLines(r.segments) }) }, [id])
  const save = () => {
    if (saved) return
    setSaved(true)
    pending.current = attempt(() => api.put(`/transcripts/${id}`, { segments: lines }))
  }
  const exportAs = async (query: string) => {
    save()
    await pending.current
    const a = document.createElement('a')
    a.href = `/api/transcripts/${id}/export?${query}`
    a.download = ''
    a.click()
  }
  const copy = async (what: string, text: string) => {
    await navigator.clipboard.writeText(text)
    setCopied(what)
    setTimeout(() => setCopied(null), 1500)
  }
  if (!t) return error ? <Notice>{error}</Notice> : null
  const Player = t.kind === 'video' ? 'video' : 'audio'
  const plain = lines.map((l) => withoutTags(l.text)).join('\n')
  const tagged = lines.some((l) => l.text !== withoutTags(l.text))
  return (
    <>
      <header className="page-head">
        <div><a className="back" href="#/transcribe"><ArrowLeft size={16} /> Speech to text</a><h1 className="file-title">{t.filename}</h1></div>
        <DeleteButton what="this transcript" onDelete={() => attempt(async () => { await api.del(`/transcripts/${id}`); go('/transcribe') })} />
      </header>
      {error && <Notice>{error}</Notice>}
      <div className="reader">
        <div className="reader-side">
          <Player ref={media as never} controls src={`/api/transcripts/${id}/media`} onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} />
          <div className="actions">
            {tagged && <button onClick={() => copy('tags', flow(lines))}><Copy size={16} /> {copied === 'tags' ? 'Copied' : 'Copy with tags'}</button>}
            <button className={tagged ? 'secondary' : ''} onClick={() => copy('text', plain)}><Copy size={16} /> {copied === 'text' ? 'Copied' : tagged ? 'Copy text only' : 'Copy text'}</button>
          </div>
          <div className="actions">
            {[...(tagged ? [['format=txt&with_tags=true', 'Text with tags']] : []), ['format=txt', 'Text'], ['format=srt', 'SRT subtitles'], ['format=vtt', 'VTT subtitles']].map(([q, label]) => (
              <button key={q} className="secondary small" onClick={() => exportAs(q)}><Download size={16} /> {label}</button>
            ))}
          </div>
          <p className="hint">Select a time to jump there. Edit any line, tags included; changes save when you leave it.{t.expressions && !tagged && ' No clear expressions were found in this recording.'}</p>
        </div>
        <Lines lines={lines} lang={t.language} now={now} onBlur={save}
          onChange={(l) => { setLines(l); setSaved(false) }}
          onSeek={(s) => { if (media.current) { media.current.currentTime = s; media.current.play() } }} />
      </div>
      <TryVoice text={flow(lines)} language={t.language} />
    </>
  )
}

/** Hear the transcript, tags and all, in a cloned voice. */
function TryVoice({ text, language }: { text: string; language: Lang }) {
  const { voices, info, track } = useStore()
  const { error, setError, attempt } = useError()
  const [savedVoice, setVoice] = useSaved<string | null>('speak.voice', null)
  const voice = voices.find((v) => v.id === savedVoice)?.id ?? voices[0]?.id ?? null
  const [withTags, setWithTags] = useState(true)
  const [mine, setMine] = useState<string | null>(null)
  const [made, setMade] = useState<{ id: string; name: string } | null>(null)
  const jobs = useJobs(['speech'], (j) => {
    if (j.id !== mine) return
    if (j.error) setError(j.error)
    if (j.result) setMade({ id: j.result.generation_id, name: voices.find((v) => v.id === j.params.voice_id)?.name ?? 'the voice' })
  }).filter((j) => j.id === mine)
  if (!voices.length) return <p className="empty">Want to hear this in your own voice? <a href="#/voices/new">Add your voice</a> first.</p>
  const speak = () => attempt(async () => {
    const r = await api.post<{ job: Job }>('/speech', {
      voice_id: voice, text: withTags ? text : withoutTags(text), language, quality: info.settings.english_quality,
    })
    setMine(r.job.id)
    track(r.job)
  })
  return (
    <section className="try-voice">
      <h2>Hear it in a cloned voice</h2>
      <VoicePicker value={voice} onChange={setVoice} />
      <div className="actions">
        <button disabled={!withoutTags(text) || jobs.length > 0} onClick={speak}>Speak this text</button>
        {text !== withoutTags(text) && <label className="check"><input type="checkbox" checked={withTags} onChange={(e) => setWithTags(e.target.checked)} /><span>Follow the expression tags</span></label>}
      </div>
      {error && <Notice>{error}</Notice>}
      {jobs.map((j) => <JobProgress key={j.id} job={j} />)}
      {made && (
        <div className="result">
          <label className="player">In the voice of {made.name}<audio key={made.id} controls autoPlay src={`/api/speech/${made.id}/audio`} /></label>
          <a className="button small secondary" href={`/api/speech/${made.id}/audio?download=true`} download><Download size={16} /> Export MP3</a>
        </div>
      )}
    </section>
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
