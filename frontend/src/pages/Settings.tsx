import { useState } from 'react'
import { Choice, Notice, useError } from '../components/ui'
import { api, type Settings as Values } from '../lib/api'
import { useStore } from '../lib/store'

const DEVICE: Record<string, string> = { cpu: 'the processor (CPU)', mps: 'the Apple graphics chip', cuda: 'the NVIDIA graphics card' }

export default function Settings() {
  const { info, setInfo } = useStore()
  const { error, attempt } = useError()
  const [saved, setSaved] = useState(false)
  const s = info.settings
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
          { value: 'best', label: 'Best', note: 'More natural. Needs a graphics chip or some patience.' },
          { value: 'fast', label: 'Fast', note: 'A smaller model for computers without a graphics chip.' },
        ]} />
        <Choice legend="Transcription" value={s.stt_model} onChange={(stt_model) => change({ stt_model })} options={[
          { value: 'large-v3-turbo', label: 'Most accurate', note: '1.6 GB. Recommended, especially for Tamil and Korean.' },
          { value: 'medium', label: 'Medium', note: '1.5 GB. Slower and less accurate. Try it only if the first one fails.' },
          { value: 'small', label: 'Small', note: '0.5 GB. For computers with little memory. Good enough for clear English.' },
        ]} />
        <Choice legend="Run the models on" value={s.device} onChange={(device) => change({ device })} options={[
          { value: 'auto', label: 'The fastest available', note: `Kural is using ${DEVICE[info.device]}.` },
          { value: 'cpu', label: 'The processor only', note: 'Slower, but the most compatible. Choose this if speech comes out garbled.' },
        ]} />
      </div>
      <section>
        <h2>Where your data is</h2>
        <p>Recordings, voices and exports never leave this computer. Kural only uses the internet to download each model once.</p>
        <dl><dt>Files</dt><dd>{info.data_dir}</dd><dt>Database</dt><dd>{info.database}</dd></dl>
      </section>
    </>
  )
}
