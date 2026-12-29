// Starts the Python backend, waits for it, and shows the window.
const { app, BrowserWindow, Menu, dialog, session, shell, systemPreferences } = require('electron')
const { spawn } = require('node:child_process')
const crypto = require('node:crypto')
const fs = require('node:fs')
const net = require('node:net')
const path = require('node:path')

const ROOT = path.resolve(__dirname, '..', '..')
const BACKEND = path.join(ROOT, 'backend')
const PYTHON = path.join(BACKEND, '.venv', ...(process.platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python']))
const TOKEN = crypto.randomBytes(24).toString('hex') // only this window can talk to the backend

let backend = null
let window = null
let quitting = false
let lastOutput = ''

app.setName('Kural')
if (!app.requestSingleInstanceLock()) app.quit()
else app.whenReady().then(start)

app.on('second-instance', () => {
  if (!window) return
  if (window.isMinimized()) window.restore()
  window.focus()
})
app.on('window-all-closed', () => app.quit())

// Closing stdin tells the backend to stop its database and exit. It also happens by itself if we crash.
app.on('before-quit', (event) => {
  if (quitting || !backend) return
  event.preventDefault()
  quitting = true
  const finish = () => { backend = null; app.quit() }
  const giveUp = setTimeout(() => { backend?.kill(); finish() }, 10_000)
  backend.once('exit', () => { clearTimeout(giveUp); finish() })
  backend.stdin.end()
})

// The window's saved choices (microphone, last voice, draft text) belong to its address, so the port
// must stay the same between launches. Another one is used only if something else has taken it.
const PORT = 47615
function freePort(wanted = PORT) {
  return new Promise((resolve, reject) => {
    const s = net.createServer()
    s.once('error', (e) => (wanted ? resolve(freePort(0)) : reject(e)))
    s.listen(wanted, '127.0.0.1', () => {
      const { port } = s.address()
      s.close(() => resolve(port))
    })
  })
}

async function waitFor(url) {
  // The very first start also creates the database, so be patient
  for (let i = 0; i < 480; i++) {
    if (!backend) throw new Error('The backend stopped while starting.')
    try {
      if ((await fetch(url, { headers: { 'x-kural-token': TOKEN } })).ok) return
    } catch { /* not listening yet */ }
    await new Promise((r) => setTimeout(r, 250))
  }
  throw new Error('The backend took too long to start.')
}

async function start() {
  if (!fs.existsSync(PYTHON) || !fs.existsSync(path.join(ROOT, 'frontend', 'dist', 'index.html'))) {
    dialog.showErrorBox('Kural is not set up yet', 'Run "node scripts/setup.mjs" in the project folder first, then start Kural again.')
    app.quit()
    return
  }
  if (process.platform !== 'darwin') Menu.setApplicationMenu(null)

  window = new BrowserWindow({
    width: 1240, height: 840, minWidth: 420, minHeight: 600, backgroundColor: '#0a3540', title: 'Kural',
    webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false },
  })
  window.on('closed', () => { window = null })
  window.loadFile(path.join(__dirname, 'splash.html'))

  try {
    const port = await freePort()
    const origin = `http://127.0.0.1:${port}`
    lockDown(origin)

    backend = spawn(PYTHON, ['-m', 'kural', '--port', String(port), '--parent-pipe'], {
      cwd: BACKEND, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, KURAL_TOKEN: TOKEN, PYTHONUTF8: '1', PYTHONUNBUFFERED: '1' },
    })
    for (const stream of [backend.stdout, backend.stderr]) {
      stream.on('data', (d) => { process.stdout.write(d); lastOutput = (lastOutput + d).slice(-1500) })
    }
    backend.on('error', (e) => { lastOutput += e.message; backend = null })
    backend.on('exit', () => {
      const running = window && !quitting && window.webContents.getURL().startsWith(origin)
      if (!quitting) backend = null
      if (running) fail('The backend stopped unexpectedly.')
    })

    await waitFor(`${origin}/api/health`)
    if (window) await window.loadURL(origin)
  } catch (e) {
    fail(e.message)
  }
}

function fail(message) {
  if (quitting) return
  dialog.showErrorBox('Kural could not keep running', `${message}\n\n${lastOutput}\n\nSee docs/TROUBLESHOOTING.md for common causes.`)
  app.quit()
}

function lockDown(origin) {
  const s = session.defaultSession
  s.webRequest.onBeforeSendHeaders({ urls: [`${origin}/*`] }, (details, callback) => {
    callback({ requestHeaders: { ...details.requestHeaders, 'X-Kural-Token': TOKEN } })
  })
  const isMicrophone = (types) => (types ?? []).every((t) => t === 'audio')
  s.setPermissionCheckHandler((_, permission, from, details) =>
    from.startsWith(origin) && (permission === 'clipboard-sanitized-write' || (permission === 'media' && details.mediaType !== 'video')))
  s.setPermissionRequestHandler(async (contents, permission, callback, details) => {
    if (!contents.getURL().startsWith(origin)) return callback(false)
    if (permission === 'clipboard-sanitized-write') return callback(true)
    if (permission !== 'media' || !isMicrophone(details.mediaTypes)) return callback(false)
    callback(process.platform === 'darwin' ? await systemPreferences.askForMediaAccess('microphone') : true)
  })
  window.webContents.on('will-navigate', (event, url) => { if (!url.startsWith(origin)) event.preventDefault() })
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) shell.openExternal(url)
    return { action: 'deny' }
  })
}
