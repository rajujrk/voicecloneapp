// For changing the code: backend on 8765, UI with live reload on http://127.0.0.1:5173
import { spawn } from 'node:child_process'
import path from 'node:path'
import { PYTHON as python, ROOT } from './lib.mjs'


const backend = spawn(python, ['-m', 'kural', '--port', '8765', '--parent-pipe'], { cwd: path.join(ROOT, 'backend'), stdio: ['pipe', 'inherit', 'inherit'] })
const vite = spawn(process.execPath, [path.join(ROOT, 'frontend', 'node_modules', 'vite', 'bin', 'vite.js')], { cwd: path.join(ROOT, 'frontend'), stdio: ['ignore', 'inherit', 'inherit'] })
const stop = () => { vite.kill(); backend.stdin.end() }
process.on('SIGINT', stop)
process.on('SIGTERM', stop)
backend.on('exit', () => { vite.kill(); process.exit() })
