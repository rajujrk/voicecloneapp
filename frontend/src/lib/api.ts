export type Lang = 'en' | 'fr' | 'de' | 'it' | 'ko' | 'ta' | 'zh'
export type Signature = { pitch: number; bands: number[] }
export type Voice = {
  id: string; name: string; source: 'recorded' | 'uploaded'; language: Lang; duration: number
  quality: { rating: string; issues: string[]; speech: number; match?: number }
  signature: Signature; has_sample: boolean; created_at: string
}
export type Check = {
  draft_id: string; ok: boolean; duration: number; speech: number; rating: 'poor' | 'fair' | 'good'
  issues: string[]; signature: Signature
}
export type Segment = { start: number; end: number; text: string }
export type Speech = { id: string; settings: { agent?: string | null }; voice_name: string; text: string; language: Lang; duration: number; created_at: string }
export type TranscriptRow = { id: string; filename: string; kind: 'audio' | 'video'; language: Lang; duration: number; created_at: string }
export type Transcript = TranscriptRow & { segments: Segment[]; model: string; expressions: boolean }
export type SongRow = { id: string; filename: string; duration: number; ready: boolean; takes: number; created_at: string }
export type SongTake = { id: string; number: number; voice_id: string | null; voice_name: string; settings: { shift: number }; created_at: string }
export type Song = Omit<SongRow, 'takes'> & { takes: SongTake[] }
export type Take = {
  id: string; number: number; voice_id: string | null; voice_name: string; segments: Segment[] | null; created_at: string
  settings: { agent?: string | null; mode: 'performance' | 'script'; keep_background: boolean; language: Lang }
}
export type DubRow = { id: string; filename: string; kind: 'audio' | 'video'; duration: number; takes: number; created_at: string }
export type Dub = Omit<DubRow, 'takes'> & { language: Lang; segments: Segment[] | null; takes: Take[] }
export type JobKind = 'voice' | 'speech' | 'transcript' | 'dub_script' | 'dub' | 'split' | 'sing'
export type Job = {
  id: string; kind: JobKind; status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  progress: number; stage: string; params: Record<string, any>; result: Record<string, string> | null; error: string | null
}
export type Settings = { device: string; stt_model: string; english_quality: 'auto' | 'best' | 'fast' }
export type TagSet = { sounds: string[]; moods: string[]; pause: boolean; suggest: boolean }
export type Info = {
  languages: Record<Lang, string>; tags: Record<Lang, TagSet>
  scripts: { id: string; language: Lang; title: string; text: string }[]
  chosen: { ram_gb: number; english: 'best' | 'fast'; transcribe_english: string; transcribe_other: string }
  settings: Settings; device: string; data_dir: string; database: string
}
export type Recent = {
  kind: 'speech' | 'transcript' | 'dub' | 'song'; id: string; title: string; voice_name: string | null
  language: Lang | null; duration: number; created_at: string
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body && !form ? { 'content-type': 'application/json' } : undefined,
      body: form ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error('Kural is not responding. Close it and start it again.')
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail
    throw new Error(typeof detail === 'string' ? detail : 'That did not work. Check what you entered and try again.')
  }
  return res.json()
}

export const api = {
  get: <T,>(path: string) => call<T>('GET', path),
  post: <T,>(path: string, body?: unknown) => call<T>('POST', path, body),
  put: <T,>(path: string, body: unknown) => call<T>('PUT', path, body),
  patch: <T,>(path: string, body: unknown) => call<T>('PATCH', path, body),
  del: (path: string) => call<unknown>('DELETE', path),
  upload<T>(path: string, file: File, fields: Record<string, string> = {}) {
    const form = new FormData()
    form.set('file', file)
    for (const [k, v] of Object.entries(fields)) form.set(k, v)
    return call<T>('POST', path, form)
  },
}

export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  const mm = String(Math.floor(s / 60) % 60).padStart(s >= 3600 ? 2 : 1, '0')
  return `${s >= 3600 ? `${Math.floor(s / 3600)}:` : ''}${mm}:${String(s % 60).padStart(2, '0')}`
}

export function when(iso: string): string {
  const d = new Date(iso)
  const time = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
  if (d.toDateString() === new Date().toDateString()) return time
  return `${d.toLocaleDateString([], { day: 'numeric', month: 'short' })}, ${time}`
}

export const TAG = /\[\s*(?:[a-z]+(?: throat)?|pause\s+\d+(?:\.\d+)?\s*s?)\s*\]/gi
const MOOD = /^\[(happy|surprised|angry|fear|crying|whispering|sarcastic|dramatic|narration|advertisement)\]/i
/** Join transcript lines into flowing text: a new paragraph after each sentence end, so moods stop where they should. */
export function flow(lines: Segment[]): string {
  let out = ''
  lines.forEach((l, i) => {
    const text = l.text.trim()
    const before = lines[i - 1]?.text.trim()
    if (!before) out += text
    else if (/[.?!。？！…](\s*\[pause[^\]]*\])?$/.test(before)) out += `\n${text}`
    else out += ` ${out.split('\n').at(-1)!.match(MOOD) && !MOOD.test(text) ? '[neutral] ' : ''}${text}`
  })
  return out
}
export const withoutTags = (t: string) => t.replace(TAG, '').replace(/ {2,}/g, ' ').trim()
