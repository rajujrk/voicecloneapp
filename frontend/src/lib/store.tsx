import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, type Info, type Job, type JobKind, type Voice } from './api'

type Store = {
  info: Info
  setInfo: (i: Info) => void
  voices: Voice[]
  reloadVoices: () => Promise<void>
  jobs: Job[]
  /** Follow a job that was just submitted. */
  track: (job: Job) => void
  onFinish: (fn: (job: Job) => void) => () => void
}
const Ctx = createContext<Store | null>(null)
export const useStore = () => useContext(Ctx)!
export const isActive = (j: Job) => j.status === 'queued' || j.status === 'running'

export function StoreProvider({ children, fallback }: { children: ReactNode; fallback: (error: string | null) => ReactNode }) {
  const [info, setInfo] = useState<Info | null>(null)
  const [voices, setVoices] = useState<Voice[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [error, setError] = useState<string | null>(null)
  const listeners = useRef(new Set<(j: Job) => void>())
  const watching = useRef(new Set<string>())
  const timer = useRef(0)

  const reloadVoices = useCallback(async () => setVoices(await api.get<Voice[]>('/voices')), [])

  const poll = useCallback(async () => {
    window.clearTimeout(timer.current)
    try {
      const all = await api.get<Job[]>('/jobs')
      setJobs(all.filter(isActive))
      for (const j of all) {
        if (isActive(j)) watching.current.add(j.id)
        else if (watching.current.delete(j.id)) {
          if (j.kind === 'voice') reloadVoices()
          listeners.current.forEach((fn) => fn(j))
        }
      }
    } catch { /* the next round tries again */ }
    window.clearTimeout(timer.current)
    if (watching.current.size) timer.current = window.setTimeout(poll, 700)
  }, [reloadVoices])

  const track = useCallback((job: Job) => {
    watching.current.add(job.id)
    setJobs((old) => [...old.filter((j) => j.id !== job.id), job])
    timer.current = window.setTimeout(poll, 300)
  }, [poll])

  const onFinish = useCallback((fn: (j: Job) => void) => {
    listeners.current.add(fn)
    return () => { listeners.current.delete(fn) }
  }, [])

  useEffect(() => {
    Promise.all([api.get<Info>('/info').then(setInfo), reloadVoices(), poll()]).catch((e) => setError(e.message))
    return () => window.clearTimeout(timer.current)
  }, [poll, reloadVoices])

  if (!info) return fallback(error)
  return <Ctx value={{ info, setInfo, voices, reloadVoices, jobs, track, onFinish }}>{children}</Ctx>
}

/** Active jobs of some kinds, plus a callback when one of them ends. */
export function useJobs(kinds: JobKind[], onEnd: (job: Job) => void): Job[] {
  const { jobs, onFinish } = useStore()
  const latest = useRef(onEnd)
  latest.current = onEnd
  const key = kinds.join()
  useEffect(() => onFinish((j) => { if (key.split(',').includes(j.kind)) latest.current(j) }), [key, onFinish])
  return jobs.filter((j) => kinds.includes(j.kind))
}

/** State that survives leaving the page and restarting the app. */
export function useSaved<T>(key: string, initial: T): [T, (v: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try { return JSON.parse(localStorage.getItem(key) ?? 'null') ?? initial } catch { return initial }
  })
  return [value, (v: T) => {
    setValue(v)
    try { localStorage.setItem(key, JSON.stringify(v)) } catch { /* storage is optional */ }
  }]
}

export function go(path: string) { window.location.hash = path }
