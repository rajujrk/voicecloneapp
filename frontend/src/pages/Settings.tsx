import { useState } from 'react'
import { Choice, Notice, useError } from '../components/ui'
import { api, type Settings as Values } from '../lib/api'
import { useStore } from '../lib/store'

const DEVICE: Record<string, string> = { cpu: 'the processor (CPU)', mps: 'the Apple graphics chip', cuda: 'the NVIDIA graphics card' }

const STT: Record<string, string> = { 'large-v3': 'Most accurate', 'large-v3-turbo': 'Fast and accurate', medium: 'Medium', small: 'Small' }

export default function Settings() {
  const { info, setInfo } = useStore()
  const { error, attempt } = useError()
  const [saved, setSaved] = useState(false)
  const s = info.settings
  const chosen = info.chosen
  const change = (v: Partial<Values>) => attempt(async () => {
    await api.put('/settings', v)
    setInfo(await api.get('/info'))
    setSaved(true)
    setTimeout(() => setSaved(false), 1500)
  })
  return (
    <>
      <header className="page-head"><div><h1>Settings</h1><p role="status">{saved ? 'Saved' : 'Changes are saved as you make them.'}</p></div></header>
      {error && <Notice>{error}</Notice>}
      <div className="settings">
        <Choice legend="English voice" value={s.english_quality} onChange={(english_quality) => change({ english_quality })} options={[
          { value: 'auto', label: 'Automatic', note: `This computer has ${chosen.ram_gb} GB of memory, so Kural uses “${chosen.english === 'best' ? 'Best' : 'Fast'}”.` },
          { value: 'best', label: 'Best', note: 'More natural. Suits computers with 10 GB of memory or more.' },
          { value: 'fast', label: 'Fast', note: 'A smaller model that is quicker and needs less memory.' },
        ]} />
        <Choice legend="Transcription" value={s.stt_model} onChange={(stt_model) => change({ stt_model })} options={[
          { value: 'auto', label: 'Automatic', note: chosen.transcribe_english === chosen.transcribe_other
            ? `For ${chosen.ram_gb} GB of memory, Kural uses “${STT[chosen.transcribe_english]}”.`
            : `For ${chosen.ram_gb} GB of memory, Kural uses “${STT[chosen.transcribe_english]}” for English and “${STT[chosen.transcribe_other]}” for other languages.` },
          { value: 'large-v3', label: STT['large-v3'], note: 'Best for Tamil, Korean and other languages. Slower. Suits 10 GB of memory or more.' },
          { value: 'large-v3-turbo', label: STT['large-v3-turbo'], note: 'Quick, and as good for English. Suits 6 GB of memory or more.' },
          { value: 'medium', label: STT.medium, note: 'An older model. Suits 6 GB of memory or more.' },
          { value: 'small', label: STT.small, note: 'For computers with very little memory.' },
        ]} />
        <Choice legend="Run the models on" value={s.device} onChange={(device) => change({ device })} options={[
          { value: 'auto', label: 'The fastest available', note: `Kural is using ${DEVICE[info.device]}.` },
          { value: 'cpu', label: 'The processor only', note: 'Slower, but the most compatible. Choose this if speech comes out garbled.' },
        ]} />
      </div>
      <section>
        <h2>Where your data is</h2>
        <p>Recordings, voices and exports never leave this computer, unless you let an agent use them on the Agents page. Kural only uses the internet to download each model once.</p>
        <dl><dt>Files</dt><dd>{info.data_dir}</dd><dt>Database</dt><dd>{info.database}</dd></dl>
      </section>
    </>
  )
}
