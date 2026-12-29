import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Plays a vocal and its music as one song, exactly in step, with a level for each.
 * Both are decoded into memory, because two <audio> elements drift apart.
 */
export function useStems(vocalUrl: string | null, musicUrl: string | null, levels: { vocal: number; music: number }) {
  const ctx = useRef<AudioContext | null>(null)
  const cache = useRef(new Map<string, AudioBuffer>())
  const live = useRef<{ sources: AudioBufferSourceNode[]; gains: GainNode[]; began: number } | null>(null)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [length, setLength] = useState(0)
  const at = useRef(0)
  const level = useRef(levels)
  level.current = levels

  const halt = useCallback(() => {
    live.current?.sources.forEach((s) => { s.onended = null; s.stop() })
    live.current = null
  }, [])

  const begin = useCallback((from: number) => {
    const c = ctx.current!, v = cache.current.get(vocalUrl!), m = cache.current.get(musicUrl!)
    if (!v || !m) return
    halt()
    c.resume()
    const start = c.currentTime + 0.03
    const gains = [level.current.vocal, level.current.music].map((g) => { const n = new GainNode(c, { gain: g }); n.connect(c.destination); return n })
    const sources = [v, m].map((buffer, i) => {
      const s = new AudioBufferSourceNode(c, { buffer })
      s.connect(gains[i])
      s.start(start, Math.min(from, buffer.duration))
      return s
    })
    live.current = { sources, gains, began: start - from }
    setPlaying(true)
  }, [vocalUrl, musicUrl, halt])

  // Load the parts. Changing the vocal while playing carries on from the same moment
  useEffect(() => {
    let stale = false
    setReady(false)
    setError(null)
    if (!vocalUrl || !musicUrl) return
    ctx.current ??= new AudioContext()
    const load = async (url: string) => {
      const known = cache.current.get(url)
      if (known) return known
      const r = await fetch(url)
      if (!r.ok) throw new Error()
      const b = await ctx.current!.decodeAudioData(await r.arrayBuffer())
      cache.current.set(url, b)
      return b
    }
    Promise.all([load(vocalUrl), load(musicUrl)]).then(([, m]) => {
      if (stale) return
      for (const k of cache.current.keys()) if (cache.current.size > 4 && k !== vocalUrl && k !== musicUrl) cache.current.delete(k)
      setLength(m.duration)
      setReady(true)
      if (live.current) begin(ctx.current!.currentTime - live.current.began)
    }).catch(() => { if (!stale) setError('The parts of this song could not be loaded.') })
    return () => { stale = true }
  }, [vocalUrl, musicUrl, begin])

  useEffect(() => {
    live.current?.gains.forEach((g, i) => g.gain.setTargetAtTime(i ? levels.music : levels.vocal, ctx.current!.currentTime, 0.02))
  }, [levels.vocal, levels.music])

  useEffect(() => {
    if (!playing) return
    let frame = 0
    const tick = () => {
      const l = live.current
      if (!l) return
      at.current = Math.max(0, ctx.current!.currentTime - l.began)
      if (at.current >= length) { halt(); at.current = 0; setTime(0); setPlaying(false); return }
      setTime(at.current)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing, length, halt])

  useEffect(() => () => { halt(); ctx.current?.close(); ctx.current = null; cache.current.clear() }, [halt])

  return {
    ready, error, playing, time, length,
    toggle: () => { if (playing) { halt(); setPlaying(false) } else begin(at.current) },
    seek: (t: number) => { at.current = t; setTime(t); if (playing) begin(t) },
  }
}
