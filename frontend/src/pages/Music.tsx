import { ArrowLeft, Download, Music as Note, Pause, Play } from 'lucide-react'
import { useEffect, useState } from 'react'
import { DeleteButton, Dropzone, JobProgress, Notice, useError, VoicePicker } from '../components/ui'
import { api, clock, when, type Job, type Song, type SongRow } from '../lib/api'
import { go, useJobs, useSaved, useStore } from '../lib/store'
import { useStems } from '../lib/useStems'

export default function Music({ arg }: { arg: string | null }) {
  return arg ? <Studio key={arg} id={arg} /> : <Start />
}

function Start() {
  const { track } = useStore()
  const { error, setError, attempt } = useError()
  const [uploading, setUploading] = useState<string | null>(null)
  const [rows, setRows] = useState<SongRow[]>([])
  const load = () => { api.get<SongRow[]>('/songs').then(setRows).catch((e) => setError(e.message)) }
  useEffect(load, [])
  useJobs(['split'], load)
  const upload = (file: File) => attempt(async () => {
    setUploading(`Reading ${file.name}`)
    try {
      const r = await api.upload<{ id: string; job: Job }>('/songs', file)
      track(r.job)
      go(`/music/${r.id}`)
    } finally { setUploading(null) }
  })
  return (
    <>
      <header className="page-head"><div><h1>Music</h1><p>Split a song into vocal and music, sing the vocal in a cloned voice, and put them back together.</p></div></header>
      <Dropzone onFile={upload} busy={uploading} accept="audio/*,video/*,.mkv,.m4a,.flac,.opus,.wma,.aiff"
        title="Choose a song, or drop it here" hint="MP3, WAV, FLAC, M4A, OGG, WMA, AIFF, or the sound of a video. Up to 20 minutes." />
      {error && <Notice>{error}</Notice>}
      <section>
        <h2>Songs</h2>
        {!rows.length && <p className="empty">No songs yet.</p>}
        <ul className="rows">
          {rows.map((r) => (
            <li key={r.id}><a className="row" href={`#/music/${r.id}`}>
              <Note size={20} /><span className="row-title">{r.filename}</span>
              <span>{!r.ready ? 'Not split yet' : r.takes === 0 ? 'Split' : r.takes === 1 ? '1 take' : `${r.takes} takes`}</span>
              <span className="num">{clock(r.duration)}</span><time>{when(r.created_at)}</time>
            </a></li>
          ))}
        </ul>
      </section>
    </>
  )
}

const SHIFTS = [['auto', 'Automatic'], ['-2', 'Two octaves lower'], ['-1', 'One octave lower'], ['0', 'As in the song'], ['1', 'One octave higher'], ['2', 'Two octaves higher']]
const moved = (n: number) => SHIFTS.find(([v]) => v === String(n))![1].toLowerCase()

function Studio({ id }: { id: string }) {
  const { voices, track } = useStore()
  const { error, setError, attempt } = useError()
  const [song, setSong] = useState<Song | null>(null)
  const [takeId, setTakeId] = useState<string | null>(null) // null is the original singer
  const [vocal, setVocal] = useState(1)
  const [music, setMusic] = useState(1)
  const [format, setFormat] = useSaved('music.format', 'mp3')
  const [shift, setShift] = useState('auto')
  const [savedVoice, setVoice] = useSaved<string | null>('music.voice', null)
  const voice = voices.find((v) => v.id === savedVoice)?.id ?? voices[0]?.id ?? null

  const load = async () => { const s = await api.get<Song>(`/songs/${id}`); setSong(s); return s }
  useEffect(() => { attempt(async () => { setTakeId((await load()).takes[0]?.id ?? null) }) }, [id])
  const jobs = useJobs(['split', 'sing'], (j) => {
    if (j.params.song_id !== id) return
    if (j.error) setError(j.error)
    load().then(() => { if (j.result?.take_id) setTakeId(j.result.take_id) }).catch(() => {})
  }).filter((j) => j.params.song_id === id)

  const query = takeId ? `take=${takeId}` : ''
  const part = (p: string) => `/api/songs/${id}/part/${p}${p === 'vocals' && query ? `?${query}` : ''}`
  const player = useStems(song?.ready ? part('vocals') : null, song?.ready ? part('music') : null, { vocal, music })
  if (!song) return error ? <Notice>{error}</Notice> : null
  const take = song.takes.find((t) => t.id === takeId)
  const who = take ? `${take.voice_name}, take ${take.number}` : 'the original singer'
  const file = (p: string) => `/api/songs/${id}/export?part=${p}&format=${format}&vocal_level=${vocal}&music_level=${music}${query && `&${query}`}`

  return (
    <>
      <header className="page-head">
        <div><a className="back" href="#/music"><ArrowLeft size={16} /> Music</a><h1 className="file-title">{song.filename}</h1></div>
        <DeleteButton what="this song" onDelete={() => attempt(async () => { await api.del(`/songs/${id}`); go('/music') })} />
      </header>
      {error && <Notice>{error}</Notice>}
      {jobs.map((j) => <JobProgress key={j.id} job={j} />)}
      {!song.ready && !jobs.length && (
        <div className="stack"><p className="empty">This song has not been split yet.</p>
          <div className="actions"><button onClick={() => attempt(async () => track(await api.post<Job>(`/songs/${id}/split`)))}>Split it now</button></div></div>
      )}

      {song.ready && (
        <>
          <section className="desk">
            <div className="transport">
              <button className="play" disabled={!player.ready} onClick={player.toggle} aria-label={player.playing ? 'Pause' : 'Play'}>{player.playing ? <Pause /> : <Play />}</button>
              <span className="num">{clock(player.time)}</span>
              <input type="range" aria-label="Position" min={0} max={player.length || 1} step={0.1} value={player.time} disabled={!player.ready} onChange={(e) => player.seek(+e.target.value)} />
              <span className="num">{clock(player.length || song.duration)}</span>
            </div>
            <Level label="Vocal" note={who} value={vocal} onChange={setVocal} />
            <Level label="Music" note="everything else" value={music} onChange={setMusic} />
            {player.error && <Notice>{player.error}</Notice>}
          </section>

          <div className="take-strip" role="group" aria-label="Who sings">
            <button aria-pressed={!take} onClick={() => setTakeId(null)}><strong>Original</strong><span>The singer in the song</span></button>
            {song.takes.map((t) => (
              <button key={t.id} aria-pressed={t.id === take?.id} onClick={() => setTakeId(t.id)}>
                <strong>Take {t.number}</strong><span>{t.voice_name}{t.settings.shift ? `, ${moved(t.settings.shift)}` : ''}, {when(t.created_at)}</span>
              </button>
            ))}
            {take && <DeleteButton key={take.id} what={`take ${take.number}`} onDelete={() => attempt(async () => { await api.del(`/song-takes/${take.id}`); setTakeId(null); await load() })} />}
          </div>

          <section>
            <h2>Export</h2>
            <div className="actions">
              <a className="button" href={file('song')} download><Download size={16} /> Whole song, sung by {who}</a>
              <a className="button secondary" href={file('vocals')} download><Download size={16} /> Vocal only</a>
              <a className="button secondary" href={file('music')} download><Download size={16} /> Music only</a>
              <label className="inline-field">as <select value={format} onChange={(e) => setFormat(e.target.value)}><option value="mp3">MP3</option><option value="wav">WAV</option></select></label>
            </div>
            <p className="hint">The whole song uses the levels you set above. With both at 100% and the original singer, it is the song you uploaded.</p>
          </section>

          <section>
            <h2>Sing it in a cloned voice</h2>
            {voices.length ? <VoicePicker value={voice} onChange={setVoice} />
              : <p className="empty">You need a cloned voice first. <a href="#/voices/new">Add your voice</a>, then come back.</p>}
            <div className="fields">
              <label className="field"><span>Pitch</span>
                <select value={shift} onChange={(e) => setShift(e.target.value)}>{SHIFTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
              </label>
              <button disabled={!voice || jobs.length > 0} onClick={() => attempt(async () => {
                track(await api.post<Job>(`/songs/${id}/takes`, { voice_id: voice, shift: shift === 'auto' ? null : +shift }))
              })}>{song.takes.length ? 'Sing another take' : 'Sing the vocal'}</button>
            </div>
            <p className="hint">This takes several minutes for a whole song. The words, timing and melody stay the same. Automatic pitch moves the melody into the range of your voice, because far above it a voice stops sounding like itself. One clear lead singer works best.</p>
          </section>
        </>
      )}
    </>
  )
}

function Level({ label, note, value, onChange }: { label: string; note: string; value: number; onChange: (v: number) => void }) {
  return (
    <label className="fader">
      <span><strong>{label}</strong> <small>{note}</small></span>
      <input type="range" min={0} max={1.5} step={0.05} value={value} onChange={(e) => onChange(+e.target.value)} />
      <span className="num">{Math.round(value * 100)}%</span>
    </label>
  )
}
