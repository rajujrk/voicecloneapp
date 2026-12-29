// Installs whatever is missing, then opens Kural. Started by Kural.command, Kural.bat and kural.sh.
//   --setup-only   install and download, but do not open the window
//   --all-models   also download the models for French, German, Italian, Korean and Chinese speech
//   --no-models    do not download models now; each one is then downloaded when it is first used
import { spawn } from 'node:child_process'
import { existsSync, globSync, statSync } from 'node:fs'
import { createRequire } from 'node:module'
import { totalmem } from 'node:os'
import path from 'node:path'
import { BACKEND, fingerprint, FRONTEND, npm, PYTHON, readStamp, run, works, writeStamp } from './lib.mjs'
import { setup } from './setup.mjs'

const own = ['--setup-only', '--all-models', '--no-models']
const asked = new Set(process.argv.slice(2).filter((a) => own.includes(a)))
const passOn = process.argv.slice(2).filter((a) => !own.includes(a))
const page = path.join(FRONTEND, 'dist', 'index.html')

const installed = readStamp().fingerprint === fingerprint() && existsSync(page)
  && existsSync(path.join(FRONTEND, 'node_modules', 'electron')) && works(PYTHON, ['--version'])
if (!installed) {
  console.log('Getting Kural ready. This happens once, and the window opens by itself when it is done.')
  await setup()
} else if (globSync(['src/**/*.*', 'index.html', 'public/*'], { cwd: FRONTEND })
  .some((f) => statSync(path.join(FRONTEND, f)).mtimeMs > statSync(page).mtimeMs)) {
  npm(['run', 'build', '--silent'])  // the window's code changed since the last build
}
await models()
if (asked.has('--setup-only')) process.exit(0)

const electron = createRequire(path.join(FRONTEND, 'package.json'))('electron')
const env = { ...process.env }
delete env.ELECTRON_RUN_AS_NODE
console.log('\nOpening Kural. Keep this window open while you use it.')
spawn(electron, [FRONTEND, ...passOn], { stdio: 'inherit', env }).on('exit', (code) => process.exit(code ?? 0))

async function models() {
  // The models depend on this computer's memory, so look again if that changes (or if this list does)
  const plan = (which) => `${which}, ${Math.round(totalmem() / 2 ** 30)} GB, list 3`
  const have = readStamp().models
  if (asked.has('--no-models')) return writeStamp({ models: have ?? 'when used' })
  const want = asked.has('--all-models') || have?.startsWith('all') ? 'all' : 'main'
  if (have === plan(want) || (have === 'when used' && want === 'main')) return
  console.log('\n== 4 of 4: Speech models')
  const online = await fetch('https://huggingface.co/robots.txt', { signal: AbortSignal.timeout(8000) }).then((r) => r.ok, () => false)
  if (online && run(PYTHON, ['-W', 'ignore', '-m', 'kural.download', ...(want === 'all' ? ['all'] : [])], { cwd: BACKEND, optional: true, tries: 2 })) {
    writeStamp({ models: plan(want) })
  } else {
    console.log('The models could not all be downloaded now. Kural opens anyway, and gets each one when it is first used.')
  }
}
