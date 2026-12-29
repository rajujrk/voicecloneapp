import { ArrowLeft } from 'lucide-react'
import { useRef, useState } from 'react'
import Kolam from '../components/Kolam'
import MicBooth from '../components/MicBooth'
import { DeleteButton, Dropzone, JobProgress, LanguageSelect, Notice, useError } from '../components/ui'
import { api, type Check, type Lang, type Voice } from '../lib/api'
import { go, useJobs, useStore } from '../lib/store'
import { useRecorder } from '../lib/useRecorder'

const MIN_SECONDS = 30
const MAX_SECONDS = 60

export default function Voices({ arg }: { arg: string | null }) {
  return arg === 'new' ? <NewVoice /> : <VoiceList />
}

function VoiceList() {
  const { voices } = useStore()
  const { error, setError } = useError()
  const jobs = useJobs(['voice'], (j) => { if (j.error) setError(j.error) })
  return (
    <>
      <header className="page-head">
        <div><h1>Voices</h1><p>Voices you have cloned. Only these can be used for speech and dubbing.</p></div>
        <a className="button" href="#/voices/new">Add a voice</a>
      </header>
      {error && <Notice>{error}</Notice>}
      {!voices.length && <p className="empty">No voices yet. Record yourself for 30 seconds to make the first one.</p>}
      <div className="voice-cards">
        {voices.map((v) => <VoiceCard key={v.id} voice={v} job={jobs.find((j) => j.params.voice_id === v.id)} />)}
      </div>
    </>
  )
}

function matchText(m: number) {
  if (m >= 0.85) return 'Very close to the recording'
  if (m >= 0.75) return 'Close to the recording'
  return 'Only partly like the recording. A cleaner or longer recording may help.'
}

function VoiceCard({ voice: v, job }: { voice: Voice; job?: Parameters<typeof JobProgress>[0]['job'] }) {
  const { info, reloadVoices } = useStore()
  const { error, attempt } = useError()
  const [name, setName] = useState<string | null>(null)
  const rename = (e: React.FormEvent) => {
    e.preventDefault()
    attempt(async () => { await api.patch(`/voices/${v.id}`, { name }); await reloadVoices(); setName(null) })
  }
  return (
    <article className="voice-card">
      <div className="tile"><Kolam signature={v.signature} size={148} /></div>
      <div className="voice-body">
        {name === null ? <h2>{v.name}</h2> : (
          <form className="inline" onSubmit={rename}>
            <input autoFocus aria-label="Voice name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
            <button>Save name</button><button type="button" className="quiet" onClick={() => setName(null)}>Cancel</button>
          </form>
        )}
        <p>{info.languages[v.language]}, {Math.round(v.duration)} seconds of speech {v.source}.
          {v.quality.match !== undefined && <> {matchText(v.quality.match)} <span className="num">({Math.round(v.quality.match * 100)}%)</span></>}</p>
        {job && <JobProgress job={job} />}
        {v.has_sample && <label className="player">Cloned sample<audio controls preload="none" src={`/api/voices/${v.id}/sample?m=${v.quality.match}`} /></label>}
        <label className="player">Your recording<audio controls preload="none" src={`/api/voices/${v.id}/original`} /></label>
        {error && <Notice>{error}</Notice>}
        <div className="actions">
          <a className="button" href={`#/speak/${v.id}`}>Speak with this voice</a>
          <button type="button" className="quiet" onClick={() => setName(v.name)}>Rename</button>
          <DeleteButton what={v.name} onDelete={() => attempt(async () => { await api.del(`/voices/${v.id}`); await reloadVoices() })} />
        </div>
      </div>
    </article>
  )
}

function NewVoice() {
  const { info, reloadVoices, track } = useStore()
  const { error, setError, attempt } = useError()
  const [source, setSource] = useState<'recorded' | 'uploaded'>('recorded')
  const [language, setLanguage] = useState<Lang>('en')
  const scripts = info.scripts.filter((s) => s.language === language)
  const [scriptId, setScriptId] = useState('en-market')
  const script = scripts.find((s) => s.id === scriptId) ?? scripts[0]
  const [checking, setChecking] = useState(false)
  const [check, setCheck] = useState<Check | null>(null)
  const [name, setName] = useState('')
  const [consent, setConsent] = useState(false)
  const [saving, setSaving] = useState(false)
  const attemptNo = useRef(0)

  const inspect = (file: File) => attempt(async () => {
    const mine = ++attemptNo.current
    setChecking(true)
    try {
      const result = await api.upload<Check>('/voices/check', file)
      if (attemptNo.current === mine) setCheck(result)
    } finally { setChecking(false) }
  })
  const rec = useRecorder(source === 'recorded' && !check && !checking, MAX_SECONDS, inspect)
  const again = () => { attemptNo.current++; setCheck(null); setError(null) }

  const save = (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    attempt(async () => {
      await api.post('/voices', { draft_id: check!.draft_id, name, language, source, consent })
      const active = await api.get<Parameters<typeof track>[0][]>('/jobs')
      active.filter((j) => j.kind === 'voice').slice(-1).forEach(track)
      await reloadVoices()
      go('/voices')
    }).finally(() => setSaving(false))
  }

  return (
    <>
      <header className="page-head">
        <div><a className="back" href="#/voices"><ArrowLeft size={16} /> Voices</a><h1>Add a voice</h1></div>
      </header>
      {(error || rec.error) && <Notice>{error ?? rec.error}</Notice>}

      {!check && !checking && !rec.recording && (
        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={source === 'recorded'} onClick={() => setSource('recorded')}>Read aloud</button>
          <button role="tab" aria-selected={source === 'uploaded'} onClick={() => setSource('uploaded')}>Upload a recording</button>
        </div>
      )}

      {checking && <p className="empty" role="status">Checking the recording for noise and length</p>}

      {!check && !checking && source === 'recorded' && (
        <div className="booth">
          <MicBooth rec={rec} min={MIN_SECONDS} max={MAX_SECONDS} advice="Read for 30 to 60 seconds, in a quiet room, the way you normally talk." />
          <div className="booth-text">
            {!rec.recording && (
              <div className="fields">
                <LanguageSelect value={language} onChange={setLanguage} />
                {scripts.length > 1 && (
                  <label className="field"><span>Text to read</span>
                    <select value={script.id} onChange={(e) => setScriptId(e.target.value)}>
                      {scripts.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
                    </select>
                  </label>
                )}
              </div>
            )}
            <div className="script" lang={language}>{script.text.split('\n\n').map((p, i) => <p key={i}>{p}</p>)}</div>
          </div>
        </div>
      )}

      {!check && !checking && source === 'uploaded' && (
        <>
          <div className="fields"><LanguageSelect value={language} onChange={setLanguage} label="Language spoken" /></div>
          <Dropzone onFile={inspect} accept="audio/*,video/*" title="Choose a recording, or drop it here"
            hint="Only one person speaking, no music. 30 to 60 seconds is best, 10 is the minimum." />
        </>
      )}

      {check && (
        <div className="review">
          <div className="tile"><Kolam signature={check.signature} size={200} /></div>
          <div>
            <h2>{{ good: 'This recording sounds good', fair: 'This recording will work', poor: 'This recording cannot be used' }[check.rating]}</h2>
            <p>{Math.round(check.speech)} seconds of speech.</p>
            {check.issues.map((i) => <Notice key={i} tone={check.ok ? 'warn' : 'bad'}>{i}</Notice>)}
            <label className="player">Listen before you save it<audio controls src={`/api/drafts/${check.draft_id}/audio`} /></label>
            {check.ok && (
              <form onSubmit={save} className="stack">
                <label className="field"><span>Name for this voice</span>
                  <input autoFocus required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
                </label>
                <label className="check">
                  <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                  <span>This is my own voice, or the speaker has agreed to it being cloned.</span>
                </label>
                <div className="actions">
                  <button disabled={saving || !name.trim() || !consent}>{saving ? 'Saving' : 'Save voice'}</button>
                  <button type="button" className="secondary" onClick={again}>{source === 'recorded' ? 'Retake' : 'Choose another file'}</button>
                </div>
              </form>
            )}
            {!check.ok && <button onClick={again}>{source === 'recorded' ? 'Retake' : 'Choose another file'}</button>}
          </div>
        </div>
      )}
    </>
  )
}
