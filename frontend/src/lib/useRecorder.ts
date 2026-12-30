import { useCallback, useEffect, useRef, useState } from 'react'
import { useSaved } from './store'

export type Mic = { id: string; label: string }
type Session = {
  stream: MediaStream; ctx: AudioContext; frame: number
  recorder: MediaRecorder | null; began: number; keep: boolean
}

const DEFAULT: Mic = { id: 'default', label: '' }
const QUIET = Array<number>(12).fill(0)

function explain(e: unknown): string {
  const name = (e as Error).name
  if (name === 'NotFoundError') return 'No microphone was found. Connect one, then press the refresh button next to the microphone list.'
  if (name === 'NotReadableError') return 'This microphone is busy or not responding. Close other apps that use it, or choose another one.'
  return 'Kural cannot use the microphone. Allow it in your system privacy settings, then restart Kural.'
}

// The browser's voice processing is off, because it would change how you sound
const openMic = (id: string) => navigator.mediaDevices.getUserMedia({
  audio: {
    deviceId: id === 'default' ? undefined : { exact: id },
    echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1,
  },
})

async function listMics(): Promise<Mic[]> {
  const found = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'audioinput' && d.deviceId)
  const real = found.filter((d) => d.deviceId !== 'default' && d.deviceId !== 'communications')
  const system = found.find((d) => d.deviceId === 'default')?.label.replace(/^[^-]*- /, '')
  return [
    { id: 'default', label: system ? `System default (${system})` : 'System default' },
    ...real.map((d, i) => ({ id: d.deviceId, label: d.label || `Microphone ${i + 1}` })),
  ]
}

/**
 * Listens to the chosen microphone while `active`, so its level can be checked before recording,
 * and records from that same microphone.
 */
export function useRecorder(active: boolean, max: number, onDone: (file: File) => void) {
  const [mics, setMics] = useState<Mic[]>([])
  const [chosen, setChosen] = useSaved<Mic>('voice.mic', DEFAULT)
  const [listening, setListening] = useState(false)
  const [searching, setSearching] = useState(false)
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [bands, setBands] = useState(QUIET)
  const [level, setLevel] = useState(0)
  const [silent, setSilent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const live = useRef<Session | null>(null)
  const done = useRef(onDone)
  done.current = onDone

  const close = useCallback(() => {
    const s = live.current
    if (!s) return
    live.current = null
    cancelAnimationFrame(s.frame)
    if (s.recorder && s.recorder.state !== 'inactive') s.recorder.stop()
    s.stream.getTracks().forEach((t) => { t.onended = null; t.stop() })
    s.ctx.close()
    setListening(false)
    setRecording(false)
  }, [])

  const stop = useCallback(() => {
    if (live.current) live.current.keep = true
    close()
  }, [close])

  // Open the chosen microphone, and open it again whenever the choice changes
  useEffect(() => {
    if (!active) return
    let stale = false
    ;(async () => {
      setError(null)
      setSearching(true)
      setSilent(false)
      setBands(QUIET)
      setLevel(0)
      let stream: MediaStream
      try {
        try {
          stream = await openMic(chosen.id)
        } catch (e) {
          if (chosen.id === 'default' || !['OverconstrainedError', 'NotFoundError'].includes((e as Error).name)) throw e
          // Unplugged, or known under a new id: look for the same name, then fall back to the default
          const same = (await listMics()).find((m) => m.id !== 'default' && m.label === chosen.label)
          if (!stale) setChosen(same ?? DEFAULT)
          return
        }
      } catch (e) {
        if (!stale) { setError(explain(e)); setSearching(false); listMics().then(setMics) }
        return
      }
      if (stale) return stream.getTracks().forEach((t) => t.stop())

      const ctx = new AudioContext()
      ctx.resume()
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 1024
      analyser.smoothingTimeConstant = 0.85
      ctx.createMediaStreamSource(stream).connect(analyser)
      const spectrum = new Uint8Array(analyser.frequencyBinCount)
      const wave = new Float32Array(analyser.fftSize)
      const s: Session = { stream, ctx, frame: 0, recorder: null, began: 0, keep: false }
      live.current = s
      setListening(true)
      setSearching(false)
      listMics().then((m) => { if (!stale) setMics(m) }) // names are only visible once access is granted
      stream.getAudioTracks()[0].onended = () => {
        close()
        setError('The microphone was disconnected. Choose another one, or connect it again.')
      }

      let last = 0, lastSound = performance.now(), shown = 0
      const tick = (now: number) => {
        if (live.current !== s) return
        s.frame = requestAnimationFrame(tick)
        if (now - last < 50) return
        last = now
        analyser.getFloatTimeDomainData(wave)
        const peak = wave.reduce((m, v) => Math.max(m, Math.abs(v)), 0)
        // Decibels from -55 (nothing) to -5 (loud), falling back slowly so the bar is readable
        const loud = Math.min(1, Math.max(0, (20 * Math.log10(peak + 1e-6) + 55) / 50))
        shown = Math.max(loud, shown - 0.04)
        setLevel(shown)
        if (loud > 0.25) lastSound = now
        setSilent(now - lastSound > 4000)
        analyser.getByteFrequencyData(spectrum)
        setBands(QUIET.map((_, i) => {
          const from = Math.floor(2 * 1.38 ** i), to = Math.max(from + 1, Math.floor(2 * 1.38 ** (i + 1)))
          let sum = 0
          for (let k = from; k < to; k++) sum += spectrum[k] ?? 0
          return sum / (to - from) / 255
        }))
        if (s.recorder) {
          const t = (now - s.began) / 1000
          setSeconds(t)
          if (t >= max) stop()
        }
      }
      s.frame = requestAnimationFrame(tick)
    })()
    return () => { stale = true; setSearching(false); close() }
  }, [active, chosen.id, attempt, max, close, stop])

  // Keep the list right when something is plugged in or out, and start listening if there was nothing to listen to
  useEffect(() => {
    if (!active) return
    const refresh = () => {
      listMics().then(setMics)
      if (!live.current) setAttempt((n) => n + 1)
    }
    navigator.mediaDevices.addEventListener('devicechange', refresh)
    return () => navigator.mediaDevices.removeEventListener('devicechange', refresh)
  }, [active])

  const start = () => {
    const s = live.current
    if (!s) return
    const type = ['audio/webm;codecs=opus', 'audio/mp4'].find((t) => MediaRecorder.isTypeSupported(t))
    const recorder = new MediaRecorder(s.stream, { mimeType: type, audioBitsPerSecond: 256_000 })
    const chunks: Blob[] = []
    recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data) }
    recorder.onstop = () => {
      if (s.keep) done.current(new File(chunks, type?.includes('mp4') ? 'recording.m4a' : 'recording.webm', { type }))
    }
    recorder.start(1000)
    s.recorder = recorder
    s.began = performance.now()
    setSeconds(0)
    setRecording(true)
  }

  /** Throw the recording away but keep listening. */
  const cancel = () => {
    const s = live.current
    if (!s?.recorder) return
    s.recorder.stop()
    s.recorder = null
    setSeconds(0)
    setRecording(false)
  }

  return {
    mics, mic: chosen.id, listening, searching, recording, seconds, bands, level, silent, error, start, stop, cancel,
    chooseMic: (id: string) => { setChosen(mics.find((m) => m.id === id) ?? DEFAULT); setAttempt((n) => n + 1) },
    retry: () => setAttempt((n) => n + 1),
  }
}

export type Recorder = ReturnType<typeof useRecorder>
