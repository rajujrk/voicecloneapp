import { AudioLines, Bot, Captions, Clapperboard, House, Mic, Music as Note, Settings as Cog } from 'lucide-react'
import { useEffect, useState } from 'react'
import Kolam from './components/Kolam'
import { isActive, StoreProvider, useStore } from './lib/store'
import Agents from './pages/Agents'
import Dub from './pages/Dub'
import Home from './pages/Home'
import Music from './pages/Music'
import Settings from './pages/Settings'
import Speak from './pages/Speak'
import Transcribe from './pages/Transcribe'
import Voices from './pages/Voices'

const PAGES = [
  { path: '', label: 'Home', icon: House, view: Home },
  { path: 'voices', label: 'Voices', icon: Mic, view: Voices },
  { path: 'speak', label: 'Speak', icon: AudioLines, view: Speak },
  { path: 'transcribe', label: 'Transcribe', icon: Captions, view: Transcribe },
  { path: 'dub', label: 'Dub', icon: Clapperboard, view: Dub },
  { path: 'music', label: 'Music', icon: Note, view: Music },
  { path: 'agents', label: 'Agents', icon: Bot, view: Agents },
  { path: 'settings', label: 'Settings', icon: Cog, view: Settings },
]
const LOGO = { pitch: 128, bands: [1, 0.9, 0.9, 0.8, 0.7, 0.7, 0.6, 0.6, 0.4, 0.4, 0.3, 0.3] }
const JOBS = { voice: 'Preparing a voice', speech: 'Speaking', transcript: 'Transcribing', dub_script: 'Writing the script', dub: 'Dubbing', split: 'Splitting a song', sing: 'Singing' }

const read = () => window.location.hash.replace(/^#\/?/, '').split('/')

function Shell() {
  const [[page, arg], setRoute] = useState(read)
  const { jobs } = useStore()
  useEffect(() => {
    const change = () => { setRoute(read()); document.querySelector('main')?.scrollTo(0, 0) }
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  const current = PAGES.find((p) => p.path === page) ?? PAGES[0]
  const running = jobs.find((j) => j.status === 'running') ?? jobs.find(isActive)
  return (
    <div className="shell">
      <nav aria-label="Main">
        <a className="brand" href="#/"><Kolam signature={LOGO} size={40} /><span>Kural</span></a>
        {PAGES.map((p) => (
          <a key={p.path} href={`#/${p.path}`} aria-current={p === current ? 'page' : undefined}>
            <p.icon size={20} /><span>{p.label}</span>
          </a>
        ))}
        {running && (
          <div className="nav-job">
            <span>{JOBS[running.kind]}{jobs.length > 1 ? `, ${jobs.length - 1} waiting` : ''}</span>
            <progress value={running.progress} max={1} aria-label={JOBS[running.kind]} />
          </div>
        )}
      </nav>
      <main key={current.path}>
        <current.view arg={arg || null} />
        <Footer />
      </main>
    </div>
  )
}

/** Links open in the normal web browser, see setWindowOpenHandler in electron/main.cjs. */
function Footer() {
  return (
    <footer>
      <p>Developed and crafted by <strong>Rajkumar Jeyakumar</strong></p>
      <p>Copyright © {new Date().getFullYear()} <a href="https://rajutechie.com" target="_blank" rel="noreferrer">rajutechie.com</a></p>
      <p>Learn more about AI and technology: <a href="https://www.youtube.com/@rajutechietalks" target="_blank" rel="noreferrer">@rajutechietalks on YouTube</a></p>
    </footer>
  )
}

export default function App() {
  return (
    <StoreProvider fallback={(error) => <div className="loading">{error ?? 'Opening Kural'}</div>}>
      <Shell />
    </StoreProvider>
  )
}
