import { memo } from 'react'
import type { Signature } from '../lib/api'

/**
 * A kolam drawn from a voice. The pitch sets the number of petals; the balance of low, middle and
 * high frequencies sets how far each line swings and loops. The same voice always gives the same kolam.
 */
export const petals = (s: Signature) => Math.min(9, Math.max(4, Math.round(s.pitch / 32)))

function line(n: number, base: number, swing: number, ripple: number, loop: number, turn: number): string {
  const steps = 60 * n
  let d = ''
  for (let i = 0; i <= steps; i++) {
    const t = (i / steps) * 2 * Math.PI
    const r = base + swing * Math.cos(n * t) + ripple * Math.cos(2 * n * t)
    const a = t + (loop / n) * Math.sin(n * t) + turn - Math.PI / 2
    d += `${i ? 'L' : 'M'}${(r * Math.cos(a)).toFixed(2)} ${(r * Math.sin(a)).toFixed(2)}`
  }
  return d + 'Z'
}

const mean = (a: number[]) => a.reduce((x, y) => x + y, 0) / (a.length || 1)

function Kolam({ signature: s, size = 72, still = true }: { signature: Signature; size?: number; still?: boolean }) {
  const n = petals(s)
  const low = mean(s.bands.slice(0, 4)), mid = mean(s.bands.slice(4, 8)), high = mean(s.bands.slice(8))
  const half = Math.PI / n
  const dots = Array.from({ length: n }, (_, i) => i * 2 * half - Math.PI / 2)
  return (
    <svg className="kolam" width={size} height={size} viewBox="-50 -50 100 100" aria-hidden="true" data-still={still}>
      <path d={line(n, 30, 9 + 7 * low, 2 * high, -(1.5 + 0.9 * mid), 0)} />
      <path d={line(n, 19, 5 + 7 * mid, 3 * low - 1.5, -(1.3 + high), half)} />
      <path d={line(n, 8, 2 + 4 * high, 0, -0.8, 0)} />
      {dots.map((a, i) => (
        <g key={i}>
          <circle cx={35 * Math.cos(a)} cy={35 * Math.sin(a)} r={1.5} />
          <circle cx={24 * Math.cos(a + half)} cy={24 * Math.sin(a + half)} r={1.2} />
        </g>
      ))}
      <circle r={1.6} />
    </svg>
  )
}
export default memo(Kolam)

/** The empty grid of dots a kolam starts from. */
export function KolamDots({ size = 72 }: { size?: number }) {
  const p = [-28, -14, 0, 14, 28]
  return (
    <svg className="kolam" width={size} height={size} viewBox="-50 -50 100 100" aria-hidden="true">
      {p.flatMap((x) => p.map((y) => Math.abs(x) + Math.abs(y) <= 42 && <circle key={`${x},${y}`} cx={x} cy={y} r={1.8} />))}
    </svg>
  )
}
