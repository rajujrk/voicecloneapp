import { Download, Sparkles, Undo2 } from 'lucide-react'
import { Fragment, useEffect, useRef, useState } from 'react'
import { DeleteButton, JobProgress, LanguageSelect, Notice, useError, VoicePicker } from '../components/ui'
import { api, clock, TAG, when, withoutTags, type Job, type Lang, type Speech } from '../lib/api'
import { useJobs, useSaved, useStore } from '../lib/store'

const EXAMPLE = 'Good morning! I finally finished the project last night. You should have seen their faces.'

export default function Speak({ arg }: { arg: string | null }) {
  const { voices, info, track } = useStore()
  const { error, setError, attempt } = useError()
  const [savedVoice, setVoice] = useSaved<string | null>('speak.voice', null)
  const voice = voices.find((v) => v.id === savedVoice)?.id ?? voices[0]?.id ?? null
  const [text, setText] = useSaved('speak.text', '')
  const [language, setLanguage] = useSaved<Lang>('speak.language', 'en')
  const [quality, setQuality] = useState(info.settings.english_quality)
  const [speed, setSpeed] = useSaved('speak.speed', 1)
  const [auto, setAuto] = useSaved('speak.auto', false)
  const [amount, setAmount] = useSaved('speak.amount', 0.5)
  const [undo, setUndo] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [warnings, setWarnings] = useState<string[]>([])
  const [items, setItems] = useState<Speech[]>([])
  const [newest, setNewest] = useState<string | null>(null)
  const area = useRef<HTMLTextAreaElement>(null)
  const mirror = useRef<HTMLDivElement>(null)
  const tags = info.tags[language]

  useEffect(() => { if (arg && voices.some((v) => v.id === arg)) setVoice(arg) }, [arg])
  const load = () => api.get<Speech[]>('/speech').then(setItems).catch((e) => setError(e.message))
  useEffect(() => { load() }, [])
  const jobs = useJobs(['speech'], (j) => {
    if (j.error) setError(j.error)
    if (j.result) setNewest(j.result.generation_id)
    load()
  })

  const insert = (tag: string) => {
    const el = area.current!
    const { selectionStart: a, selectionEnd: b } = el
    const piece = `${a && !/\s$/.test(text.slice(0, a)) ? ' ' : ''}[${tag}]${/^\s/.test(text.slice(b)) ? '' : ' '}`
    setText(text.slice(0, a) + piece + text.slice(b))
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(a + piece.length, a + piece.length) })
  }

  const suggest = () => attempt(async () => {
    setBusy('Reading your text')
    try {
      const r = await api.post<{ text: string }>('/tags/suggest', { text, language, amount })
      setUndo(text)
      setText(r.text)
      if (r.text === text) setWarnings(['No sentence had a clear emotion, so no tags were added. Try “Many”, or add tags yourself.'])
      else setWarnings([])
    } finally { setBusy(null) }
  })

  const generate = () => attempt(async () => {
    setWarnings([])
    setBusy(auto && tags.suggest ? 'Adding tags' : 'Starting')
    try {
      const r = await api.post<{ job: Job; text: string; warnings: string[] }>('/speech', {
        voice_id: voice, text, language, quality, speed, auto_tags: auto && tags.suggest, tag_amount: amount,
      })
      if (r.text !== text) { setUndo(text); setText(r.text) }
      setWarnings(r.warnings)
      track(r.job)
    } finally { setBusy(null) }
  })

  if (!voices.length) return (
    <>
      <header className="page-head"><div><h1>Speak</h1></div></header>
      <p className="empty">You need a cloned voice first. <a href="#/voices/new">Add your voice</a>, then come back to write what it should say.</p>
    </>
  )

  return (
    <>
      <header className="page-head"><div><h1>Speak</h1><p>Write something and hear it in a cloned voice.</p></div></header>
      <VoicePicker value={voice} onChange={setVoice} />

      <div className="editor">
        <div className="editor-field">
          <div ref={mirror} className="mirror" aria-hidden="true">{highlight(text)}</div>
          <textarea ref={area} aria-label="Text to speak" lang={language} value={text} placeholder={EXAMPLE} spellCheck={false}
            onChange={(e) => { setText(e.target.value); setUndo(null) }}
            onScroll={(e) => { mirror.current!.scrollTop = e.currentTarget.scrollTop }} />
        </div>
        <div className="tagbar">
          {tags.moods.length > 0 && <TagGroup name="Mood" tags={tags.moods} onPick={insert} hint="Colours everything after it, up to the next mood or the end of the paragraph" />}
          {tags.sounds.length > 0 && <TagGroup name="Sound" tags={tags.sounds} onPick={insert} hint="Played once, right here" />}
          <TagGroup name="Pause" tags={['pause 0.5', 'pause 1', 'pause 2']} onPick={insert} hint="Silence, in seconds. Any number up to 10 works" />
        </div>
        <div className="ai-tags">
          {tags.suggest ? (
            <>
              <button type="button" className="secondary" disabled={!text.trim() || !!busy} onClick={suggest}><Sparkles size={16} /> Suggest tags with AI</button>
              <label>How many <select value={amount} onChange={(e) => setAmount(+e.target.value)}>
                <option value={0.15}>Few</option><option value={0.5}>Some</option><option value={0.9}>Many</option>
              </select></label>
              <label className="check"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /><span>Always do this when I generate</span></label>
            </>
          ) : <p className="hint">Tamil speech uses a simpler model that follows pauses, but not moods or sounds.</p>}
          {undo !== null && <button type="button" className="quiet" onClick={() => { setText(undo); setUndo(null) }}><Undo2 size={16} /> Undo tags</button>}
          {text !== withoutTags(text) && <button type="button" className="quiet" onClick={() => { setUndo(text); setText(text.replace(TAG, '').replace(/ {2,}/g, ' ').replace(/^ /gm, '')) }}>Remove all tags</button>}
        </div>
      </div>

      <div className="fields">
        <LanguageSelect value={language} onChange={setLanguage} />
        {language === 'en' && (
          <label className="field"><span>Quality</span>
            <select value={quality} onChange={(e) => setQuality(e.target.value as typeof quality)}>
              <option value="auto">Automatic ({info.chosen.english === 'best' ? 'best' : 'fast'})</option>
              <option value="best">Best</option><option value="fast">Fast</option>
            </select>
          </label>
        )}
        <label className="field"><span>Speed <span className="num">{speed.toFixed(2)}×</span></span>
          <input type="range" min={0.7} max={1.4} step={0.05} value={speed} onChange={(e) => setSpeed(+e.target.value)} />
        </label>
        <button className="push" disabled={!withoutTags(text) || !voice || !!busy} onClick={generate}>{busy ?? 'Generate speech'}</button>
      </div>
      {error && <Notice>{error}</Notice>}
      {warnings.map((w) => <Notice key={w} tone="warn">{w}</Notice>)}
      {jobs.map((j) => <JobProgress key={j.id} job={j} />)}

      <section>
        <h2>Generated speech</h2>
        {!items.length && <p className="empty">Nothing generated yet. Every version is kept here, so you can compare and export the best one.</p>}
        <ul className="takes">
          {items.map((g) => (
            <li key={g.id} className={g.id === newest ? 'new' : ''}>
              <p lang={g.language}>{withoutTags(g.text)}</p>
              <audio controls preload="none" autoPlay={g.id === newest} src={`/api/speech/${g.id}/audio`} />
              <div className="actions">
                <a className="button small" href={`/api/speech/${g.id}/audio?download=true`} download><Download size={16} /> Export MP3</a>
                <button type="button" className="quiet" onClick={() => { setText(g.text); setLanguage(g.language); area.current?.scrollIntoView({ block: 'center' }) }}>Use this text again</button>
                <DeleteButton what="this speech" onDelete={() => attempt(async () => { await api.del(`/speech/${g.id}`); await load() })} />
                <span className="meta">{g.voice_name}, <span className="num">{clock(g.duration)}</span>, {when(g.created_at)}{g.settings.agent && `, made by ${g.settings.agent}`}</span>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}

function TagGroup({ name, tags, onPick, hint }: { name: string; tags: string[]; onPick: (t: string) => void; hint: string }) {
  return (
    <div className="tag-group" role="group" aria-label={name}>
      <span title={hint}>{name}</span>
      <div>{tags.map((t) => <button type="button" key={t} title={hint} onClick={() => onPick(t)}>{t}</button>)}</div>
    </div>
  )
}

function highlight(text: string) {
  const parts = text.split(TAG), found = text.match(TAG) ?? []
  return <>{parts.map((p, i) => <Fragment key={i}>{p}{found[i] && <mark>{found[i]}</mark>}</Fragment>)}{'\n'}</>
}
