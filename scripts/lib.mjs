// Paths and helpers shared by the scripts in this folder.
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const WIN = process.platform === 'win32'
export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
export const FRONTEND = path.join(ROOT, 'frontend')
export const BACKEND = path.join(ROOT, 'backend')
export const TOOLS = path.join(ROOT, '.tools')
export const VENV = path.join(BACKEND, '.venv')
export const PYTHON = path.join(VENV, ...(WIN ? ['Scripts', 'python.exe'] : ['bin', 'python']))

export const works = (cmd, args) => spawnSync(cmd, args, { stdio: 'ignore' }).status === 0

export function stop(message) {
  console.error(`\n${message}\n`)
  process.exit(1)
}

export function run(cmd, args, { optional = false, tries = 1, ...options } = {}) {
  for (let i = 1; i <= tries; i++) {
    if (spawnSync(cmd, args, { stdio: 'inherit', ...options }).status === 0) return true
    if (i < tries) console.log('That did not work. Trying again.')
  }
  if (!optional) stop(`This step failed: ${path.basename(cmd)} ${args.join(' ')}\nCheck the internet connection and start Kural again; it continues where it stopped.\nSee docs/TROUBLESHOOTING.md if it keeps happening.`)
  return false
}

export function npm(args, options) {
  const own = path.join(TOOLS, 'npm', 'bin', 'npm-cli.js')
  return existsSync(own)
    ? run(process.execPath, [own, ...args], { cwd: FRONTEND, ...options })
    : run(WIN ? 'npm.cmd' : 'npm', args, { cwd: FRONTEND, shell: WIN, ...options })
}

// What was installed last time. The fingerprint changes when a dependency list changes (after a git pull,
// say) or the folder moves, and then setup runs again.
const STAMP = path.join(TOOLS, 'installed.json')
export function fingerprint() {
  const hash = createHash('sha256').update(ROOT)
  for (const f of ['backend/requirements.txt', 'backend/requirements.lock', 'backend/requirements-engine.txt', 'frontend/package-lock.json', 'scripts/setup.mjs']) {
    hash.update(readFileSync(path.join(ROOT, f), 'utf8').replaceAll('\r\n', '\n'))
  }
  return hash.digest('hex')
}
export function readStamp() {
  try { return JSON.parse(readFileSync(STAMP, 'utf8')) } catch { return {} }
}
export const writeStamp = (values) => writeFileSync(STAMP, JSON.stringify({ ...readStamp(), ...values }, null, 2))
