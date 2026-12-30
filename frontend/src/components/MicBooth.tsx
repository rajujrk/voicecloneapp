import { Mic, RefreshCw, Square } from 'lucide-react'
import { clock } from '../lib/api'
import type { Recorder } from '../lib/useRecorder'
import Kolam, { KolamDots } from './Kolam'

/** Choose a microphone, see that it hears you, and record. `min` and `max` are seconds. */
export default function MicBooth({ rec, min, max, advice }: { rec: Recorder; min: number; max: number; advice: string }) {
  const signature = { pitch: 192, bands: rec.bands.map((b) => Math.min(1, b * 1.5)) }
  return (
    <div className="booth-side">
      {rec.listening ? <Kolam signature={signature} size={200} still={false} /> : <KolamDots size={200} />}
      <div className="field mic">
        <label htmlFor="mic">Microphone</label>
        <div className="mic-row">
        <select id="mic" value={rec.mic} disabled={rec.recording || !rec.mics.length} onChange={(e) => rec.chooseMic(e.target.value)}>
          {rec.mics.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          {!rec.mics.some((m) => m.id === rec.mic) && <option value={rec.mic}>{rec.searching ? 'Looking for microphones' : 'No microphone found'}</option>}
        </select>
        <button className="refresh" disabled={rec.recording} onClick={rec.retry} aria-label="Look for microphones again" title="Look for microphones again">
          <RefreshCw size={18} className={rec.searching ? 'spin' : undefined} />
        </button>
        </div>
      </div>
      <div className="level" role="meter" aria-label="Microphone level" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(rec.level * 100)}>
        <i style={{ transform: `scaleX(${rec.level})` }} />
      </div>
      <p role="status">{rec.searching ? 'Looking for microphones.' : !rec.listening ? 'The microphone is off.'
        : rec.silent ? 'No sound is coming in. Choose another microphone, or check that it is not muted.'
        : rec.level > 0.97 ? 'Too loud. Move back a little.'
        : rec.recording ? 'Recording' : 'Say something. The bar should move with your voice.'}</p>
      {rec.recording ? (
        <>
          <div className="timer num">{clock(rec.seconds)}</div>
          <progress value={Math.min(rec.seconds, max)} max={max} aria-label="Recording length" />
          <button className="record on" disabled={rec.seconds < min} onClick={rec.stop}>
            {rec.seconds < min ? `Keep reading, ${Math.ceil(min - rec.seconds)} seconds more` : <><Square size={18} /> Finish recording</>}
          </button>
          <button className="quiet" onClick={rec.cancel}>Start over</button>
        </>
      ) : rec.listening ? (
        <>
          <button className="record" onClick={rec.start}><Mic size={18} /> Start recording</button>
          <p>{advice}</p>
        </>
      ) : <button className="record" onClick={rec.retry}><Mic size={18} /> Turn on the microphone</button>}
    </div>
  )
}
