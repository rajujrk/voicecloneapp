import { AudioLines, Captions, Clapperboard, Music } from 'lucide-react'
import { useEffect, useState } from 'react'
import Kolam, { KolamDots } from '../components/Kolam'
import { api, clock, when, type Recent } from '../lib/api'
import { useJobs, useStore } from '../lib/store'

const KIND = {
  speech: { icon: AudioLines, label: 'Speech', path: 'speak' },
  transcript: { icon: Captions, label: 'Transcript', path: 'transcribe' },
  dub: { icon: Clapperboard, label: 'Dub', path: 'dub' },
  song: { icon: Music, label: 'Song', path: 'music' },
}

export default function Home() {
  const { voices, info } = useStore()
  const [recent, setRecent] = useState<Recent[] | null>(null)
  const load = () => { api.get<Recent[]>('/recent').then(setRecent).catch(() => setRecent([])) }
  useEffect(load, [])
  useJobs(['speech', 'transcript', 'dub', 'split', 'sing'], load)

  return (
    <>
      <section className="threshold">
        <h1>{voices.length ? 'Your voices' : 'Start with your own voice'}</h1>
        <p>{voices.length
          ? 'Each voice draws its own kolam. Choose one to make it speak.'
          : 'Read a short text aloud for 30 to 60 seconds. Kural copies how you sound, and draws your voice as a kolam.'}</p>
        <div className="voice-row">
          {voices.map((v) => (
            <a key={v.id} href={`#/speak/${v.id}`}><Kolam signature={v.signature} size={132} /><span>{v.name}</span></a>
          ))}
          <a className="new" href="#/voices/new"><KolamDots size={132} /><span>New voice</span></a>
        </div>
      </section>

      <section className="doors">
        <a href="#/speak"><AudioLines /><strong>Turn text into speech</strong><span>Write it, add expression, save it as MP3.</span></a>
        <a href="#/transcribe"><Captions /><strong>Turn speech into text</strong><span>Speak, or use a recording or video. Seven languages.</span></a>
        <a href="#/dub"><Clapperboard /><strong>Dub a recording</strong><span>Replace the voice in a video or audio file with yours.</span></a>
        <a href="#/music"><Music /><strong>Split and sing a song</strong><span>Take the vocal out, sing it in your voice, put it back.</span></a>
      </section>

      <section>
        <h2>Recent work</h2>
        {recent?.length === 0 && <p className="empty">Nothing yet. What you make will be listed here.</p>}
        <ul className="rows">
          {recent?.map((r) => {
            const k = KIND[r.kind]
            return (
              <li key={r.id}>
                <a className="row" href={`#/${k.path}/${r.kind === 'speech' ? '' : r.id}`}>
                  <k.icon size={20} aria-label={k.label} />
                  <span className="row-title">{r.title}</span>
                  <span>{r.voice_name ?? (r.language ? info.languages[r.language] : 'Split')}</span>
                  <span className="num">{clock(r.duration)}</span>
                  <time>{when(r.created_at)}</time>
                </a>
              </li>
            )
          })}
        </ul>
      </section>
    </>
  )
}
