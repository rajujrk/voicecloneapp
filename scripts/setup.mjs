// Installs everything Kural needs inside this folder: Python, the speech engine, PostgreSQL, Electron.
// start.mjs calls this when something is missing or has changed. It is safe to run again.
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, statfsSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { BACKEND, fingerprint, FRONTEND, npm, PYTHON, ROOT, run, stop, TOOLS, VENV, WIN, works, writeStamp } from './lib.mjs'

const UV_VERSION = '0.14.0'
const UV_BUILDS = {
  'darwin-arm64': ['uv-aarch64-apple-darwin.tar.gz', '9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1'],
  'win32-x64': ['uv-x86_64-pc-windows-msvc.zip', '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f'],
  'linux-x64': ['uv-x86_64-unknown-linux-gnu.tar.gz', '5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9'],
  'linux-arm64': ['uv-aarch64-unknown-linux-gnu.tar.gz', '8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef'],
}
const step = (text) => console.log(`\n== ${text}`)

export async function setup() {
  const build = UV_BUILDS[`${process.platform}-${process.arch}`]
  if (!build) {
    stop(process.platform === 'darwin' ? 'Kural needs a Mac with Apple silicon (M1 or newer). The speech engine is no longer built for Intel Macs.'
      : `Kural does not support this system: ${process.platform} ${process.arch}`)
  }
  mkdirSync(TOOLS, { recursive: true })
  const { bavail, bsize } = statfsSync(ROOT)
  const free = (bavail * bsize) / 1e9
  if (!existsSync(PYTHON) && free < 8) stop(`Kural needs about 8 GB of free space here to install, and there is ${free.toFixed(1)} GB. Free some space and try again.`)

  step('1 of 4: Python')
  const uv = await getUv(build)
  // Kural's own Python, so it never depends on, or changes, one that is already on this computer
  const env = { ...process.env, UV_PYTHON_INSTALL_DIR: path.join(TOOLS, 'python'), UV_PYTHON_PREFERENCE: 'only-managed', UV_HTTP_TIMEOUT: '300' }
  if (!works(PYTHON, ['--version'])) run(uv, ['venv', '--clear', '--python', '3.11', VENV], { env, tries: 2 })

  step('2 of 4: Speech engine and database (2 to 6 GB, this takes a while)')
  const pip = (args, options) => run(uv, ['pip', 'install', '--python', PYTHON, ...args], { env, ...options })
  const has = works(PYTHON, ['-c', 'import torch, torchaudio; assert torch.__version__.startswith("2.6.0")'])
  if (process.platform !== 'darwin' && !has) {
    // The default PyTorch build is CPU-only on Windows and NVIDIA-only on Linux. Pick the one that fits this machine.
    const nvidia = works('nvidia-smi', [])
    console.log(nvidia ? 'NVIDIA graphics card found.' : 'No NVIDIA graphics card found; using the processor.')
    const index = `https://download.pytorch.org/whl/${nvidia ? 'cu124' : 'cpu'}`
    if (!pip(['torch==2.6.0', 'torchaudio==2.6.0', '--index-url', index], { optional: true })) console.log('Using the standard PyTorch build instead.')
  }
  pip(['-r', path.join(BACKEND, 'requirements.txt'), '-c', path.join(BACKEND, 'requirements.lock')], { tries: 2 })
  pip(['--no-deps', '-r', path.join(BACKEND, 'requirements-engine.txt')], { tries: 2 })
  run(PYTHON, ['-W', 'ignore', '-c', 'import kural.config, chatterbox.tts_turbo, faster_whisper, demucs, pixeltable_pgserver'], { cwd: BACKEND })

  step('3 of 4: Window')
  npm(['ci', '--no-fund', '--no-audit', '--loglevel=error'], { tries: 2 })
  run(process.execPath, [path.join(FRONTEND, 'node_modules', 'electron', 'install.js')], { cwd: FRONTEND, tries: 2 })
  npm(['run', 'build', '--silent'])
  if (process.platform === 'linux') linuxDesktop()

  writeStamp({ fingerprint: fingerprint() })
}

async function getUv([asset, sha]) {
  const folder = path.join(TOOLS, `uv-${UV_VERSION}`)
  const exe = path.join(folder, WIN ? 'uv.exe' : 'uv')
  if (existsSync(exe)) return exe
  console.log(`Downloading uv ${UV_VERSION}`)
  const work = path.join(TOOLS, `download-uv-${process.pid}`)
  mkdirSync(work, { recursive: true })
  try {
    let data
    for (let i = 1; !data; i++) {
      try {
        const res = await fetch(`https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/${asset}`)
        if (!res.ok) throw new Error(`status ${res.status}`)
        data = Buffer.from(await res.arrayBuffer())
      } catch (e) {
        if (i === 3) stop(`Could not download uv from github.com (${e.cause?.code ?? e.message}). Check the internet connection and try again.`)
      }
    }
    if (createHash('sha256').update(data).digest('hex') !== sha) stop('The download of uv is damaged. Try again.')
    writeFileSync(path.join(work, asset), data)
    // The Windows archive has no top folder. Running inside `work` avoids drive letters, which some tar versions misread
    run('tar', ['-xf', asset, ...(WIN ? [] : ['--strip-components', '1'])], { cwd: work })
    rmSync(path.join(work, asset))
    renameSync(work, folder)
  } finally { rmSync(work, { recursive: true, force: true }) }
  return exe
}

/** Electron uses a few libraries that belong to the Linux system, so they need the administrator password. */
function linuxDesktop() {
  const dist = path.join(FRONTEND, 'node_modules', 'electron', 'dist')
  const missing = () => (spawnSync('ldd', [path.join(dist, 'electron')], { encoding: 'utf8' }).stdout ?? '').split('\n').filter((l) => l.includes('not found')).map((l) => l.trim().split(' ')[0])
  const root = process.getuid() === 0
  const admin = (args, options = {}) => run(root ? args[0] : 'sudo', root ? args.slice(1) : args, { optional: true, ...options })

  const libs = missing()
  if (libs.length) {
    console.log(`\nThe window needs these system libraries: ${libs.join(', ')}\nInstalling them. You may be asked for your password.`)
    if (works('apt-get', ['--version'])) {
      admin(['apt-get', 'update', '-qq'])
      const common = ['libnss3', 'libgbm1', 'libxss1', 'libxkbcommon0', 'libdrm2', 'libnotify4', 'xdg-utils']
      admin(['apt-get', 'install', '-y', ...common, 'libgtk-3-0t64', 'libasound2t64', 'libatspi2.0-0t64'])
        || admin(['apt-get', 'install', '-y', ...common, 'libgtk-3-0', 'libasound2', 'libatspi2.0-0'])
    } else if (works('dnf', ['--version'])) admin(['dnf', 'install', '-y', 'nss', 'gtk3', 'alsa-lib', 'mesa-libgbm', 'libXScrnSaver', 'at-spi2-core'])
    else if (works('pacman', ['--version'])) admin(['pacman', '-S', '--needed', '--noconfirm', 'nss', 'gtk3', 'alsa-lib', 'mesa', 'libxss', 'at-spi2-core'])
    const left = missing()
    if (left.length) stop(`These system libraries are still missing: ${left.join(', ')}\nInstall them with your package manager, then start Kural again.`)
  }

  // Ubuntu 23.10 and newer only let Chromium's sandbox start through this helper, owned by root
  const helper = path.join(dist, 'chrome-sandbox')
  let restricted = false
  try { restricted = readFileSync('/proc/sys/kernel/apparmor_restrict_unprivileged_userns', 'utf8').trim() === '1' } catch { /* not Ubuntu */ }
  const s = statSync(helper)
  if (restricted && !root && !(s.uid === 0 && s.mode & 0o4000)) {
    console.log('\nThis version of Linux needs permission for the window\'s security sandbox. You may be asked for your password.')
    if (!(admin(['chown', 'root:root', helper]) && admin(['chmod', '4755', helper]))) stop('Without that permission the window cannot open. Start Kural again to retry.')
  }
}
