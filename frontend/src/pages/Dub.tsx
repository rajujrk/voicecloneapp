import { ArrowLeft, Clapperboard, Download, RotateCcw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Choice, DeleteButton, Dropzone, JobProgress, LanguageSelect, Notice, useError, VoicePicker } from '../components/ui'
import { api, clock, when, type Dub as Project, type DubRow, type Job, type Lang, type Segment } from '../lib/api'
import { go, useJobs, useSaved, useStore } from '../lib/store'
import { Lines } from './Transcribe'

export default function Dub({ arg }: { arg: string | null }) {
  return arg ? <Studio key={arg} id={arg} /> : <Start />
}

function Start() {
  const { error, setError, attempt } = useError()
  const [uploading, setUploading] = useState<string | null>(null)
  const [rows, setRows] = useState<DubRow[]>([])
  useEffect(() => { api.get<DubRow[]>('/dubs').then(setRows).catch((e) => setError(e.message)) }, [])
  const upload = (file: File) => attempt(async () => {
    setUploading(`Reading ${file.name}`)
    try { go(`/dub/${(await api.upload<Project>('/dubs', file)).id}`) } finally { setUploading(null) }
  })
  return (
    <>
      <header className="page-head"><div><h1>Dub</h1><p>Replace the voice in a video or audio file with one of your cloned voices.</p></div></header>
      <Dropzone onFile={upload} busy={uploading} accept="audio/*,video/*,.mkv,.m4a"
        title="Choose the video or audio to dub, or drop it here" hint="The original file is never changed." />
      {error && <Notice>{error}</Notice>}
      <section>
        <h2>Dubbing projects</h2>
        {!rows.length && <p className="empty">No projects yet.</p>}
        <ul className="rows">
          {rows.map((r) => (
            <li key={r.id}><a className="row" href={`#/dub/${r.id}`}>
              <Clapperboard size={20} /><span className="row-title">{r.filename}</span>
              <span>{r.takes === 0 ? 'Not dubbed yet' : r.takes === 1 ? '1 take' : `${r.takes} takes`}</span>
              <span className="num">{clock(r.duration)}</span><time>{when(r.created_at)}</time>
            </a></li>
          ))}
        </ul>
      </section>
    </>
  )
}

function Studio({ id }: { id: string }) {
  const { voices, info, track } = useStore()
  const { error, setError, attempt } = useError()
  const [d, setD] = useState<Project | null>(null)
  const [savedVoice, setVoice] = useSaved<string | null>('dub.voice', null)
  const voice = voices.find((v) => v.id === savedVoice)?.id ?? voices[0]?.id ?? null
  const [mode, setMode] = useState<'performance' | 'script'>('performance')
  const [background, setBackground] = useState(true)
  const [heard, setHeard] = useState<Lang>('en')
  const [spoken, setSpoken] = useState<Lang>('en')
  const [lines, setLines] = useState<Segment[]>([])
  const [takeId, setTakeId] = useState<string | null>(null)
  const [now, setNow] = useState(0)
  const original = useRef<HTMLVideoElement>(null)
  const dubbed = useRef<HTMLVideoElement>(null)

  const load = async () => {
    const p = await api.get<Project>(`/dubs/${id}`)
    setD(p)
    setLines(p.segments ?? [])
    return p
  }
  useEffect(() => {
    attempt(async () => {
      const p = await load()
      setHeard(p.language)
      setSpoken(p.takes[0]?.settings.mode === 'script' ? p.takes[0].settings.language : p.language)
      setTakeId(p.takes[0]?.id ?? null)
      if (p.takes[0]) { setMode(p.takes[0].settings.mode); setBackground(p.takes[0].settings.keep_background) }
    })
  }, [id])
  const jobs = useJobs(['dub', 'dub_script'], (j) => {
    if (j.params.dub_id !== id) return
    if (j.error) setError(j.error)
    else load().then(() => { if (j.result?.take_id) setTakeId(j.result.take_id) })
  }).filter((j) => j.params.dub_id === id)

  if (!d) return error ? <Notice>{error}</Notice> : null
  const take = d.takes.find((t) => t.id === takeId) ?? d.takes[0]
  const busy = jobs.length > 0
  const Player = d.kind === 'video' ? 'video' : 'audio'

  const makeTake = (redo?: number[]) => attempt(async () => {
    track(await api.post<Job>(`/dubs/${id}/takes`, {
      voice_id: voice, mode, keep_background: background, language: spoken,
      quality: info.settings.english_quality, segments: mode === 'script' ? lines : null,
      ...(redo && take ? { base_take_id: take.id, redo } : {}),
    }))
  })
  const canRedoLine = take?.settings.mode === 'script' && take.voice_id === voice && take.settings.language === spoken

  return (
    <>
      <header className="page-head">
        <div><a className="back" href="#/dub"><ArrowLeft size={16} /> Dub</a><h1 className="file-title">{d.filename}</h1></div>
        <DeleteButton what="this project" onDelete={() => attempt(async () => { await api.del(`/dubs/${id}`); go('/dub') })} />
      </header>

      <div className="screens">
        <figure>
          <figcaption>Original</figcaption>
          <Player ref={original as never} controls src={`/api/dubs/${id}/media`} onPlay={() => dubbed.current?.pause()}
            onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} />
        </figure>
        <figure className={take ? 'has-take' : ''}>
          <figcaption>{take ? `Take ${take.number}, ${take.voice_name}` : 'Your dub'}</figcaption>
          {take ? <Player key={take.id} ref={dubbed as never} controls src={`/api/takes/${take.id}/media`} onPlay={() => original.current?.pause()}
            onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} />
            : <div className="screen-empty">Choose a voice below and make the first take.</div>}
          {take && (
            <div className="actions">
              {d.kind === 'video' && <a className="button small" href={`/api/takes/${take.id}/media?download=true`} download><Download size={16} /> Export video</a>}
              <a className={`button small ${d.kind === 'video' ? 'secondary' : ''}`} href={`/api/takes/${take.id}/mp3?download=true`} download><Download size={16} /> Export MP3</a>
            </div>
          )}
        </figure>
      </div>

      {d.takes.length > 0 && (
        <div className="take-strip" role="group" aria-label="Takes">
          {d.takes.map((t) => (
            <button key={t.id} aria-pressed={t.id === take?.id} onClick={() => setTakeId(t.id)}>
              <strong>Take {t.number}</strong><span>{t.voice_name}, {when(t.created_at)}{t.settings.agent && `, made by ${t.settings.agent}`}</span>
            </button>
          ))}
          {take && <DeleteButton key={take.id} what={`take ${take.number}`} onDelete={() => attempt(async () => { await api.del(`/takes/${take.id}`); await load() })} />}
        </div>
      )}

      {error && <Notice>{error}</Notice>}
      {jobs.map((j) => <JobProgress key={j.id} job={j} />)}

      {voices.length ? <VoicePicker value={voice} onChange={setVoice} />
        : <p className="empty">You need a cloned voice first. <a href="#/voices/new">Add your voice</a>, then come back.</p>}

      <div className="dub-settings">
        <Choice legend="How to dub" value={mode} onChange={setMode} options={[
          { value: 'performance', label: 'Keep the performance', note: 'Same words, timing and emotion. Only the voice changes. Works in any language.' },
          { value: 'script', label: 'Speak from a script', note: 'Edit the words, or paste a translation, and the voice reads each line in its place.' },
        ]} />
        <label className="check">
          <input type="checkbox" checked={background} onChange={(e) => setBackground(e.target.checked)} />
          <span>Keep music and background sound<small>Turn this off if there is only speech. It is quicker.</small></span>
        </label>
      </div>

      {mode === 'script' && (
        <section className="script-editor">
          <div className="fields">
            <LanguageSelect value={heard} onChange={setHeard} label="Language in the file" />
            <button className="secondary push" disabled={busy} onClick={() => attempt(async () => track(await api.post<Job>(`/dubs/${id}/script`, { language: heard })))}>
              {lines.length ? 'Write the script again' : 'Write the script'}
            </button>
            {lines.length > 0 && <LanguageSelect value={spoken} onChange={setSpoken} label="Language to speak" />}
          </div>
          {spoken !== heard && lines.length > 0 && <Notice tone="warn">Kural does not translate. Replace each line with its {info.languages[spoken]} translation before dubbing.</Notice>}
          {!lines.length && <p className="empty">Kural listens to the file and writes down each line with its time, ready to edit.</p>}
          <Lines lines={lines} lang={spoken} now={now} onChange={setLines}
            onBlur={() => attempt(() => api.put(`/dubs/${id}/script`, { segments: lines }))}
            onSeek={(s) => { if (original.current) { original.current.currentTime = s; original.current.play() } }}
            extra={(i) => canRedoLine && (
              <button type="button" className="quiet" disabled={busy} title="Speak only this line again and keep the rest"
                onClick={() => makeTake([i])}><RotateCcw size={16} /> Retake line</button>
            )} />
        </section>
      )}

      <div className="actions">
        <button className="large" disabled={busy || !voice || (mode === 'script' && !lines.some((l) => l.text.trim()))} onClick={() => makeTake()}>
          {d.takes.length ? 'Make another take' : 'Make the first take'}
        </button>
      </div>
    </>
  )
}
