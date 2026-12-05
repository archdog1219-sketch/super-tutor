// Super Tutor desktop shell. It starts the local server, waits for it, and shows the app in a locked-down window.
const { app, BrowserWindow, Menu, session, shell, dialog } = require('electron')
const { spawn } = require('node:child_process')
const fs = require('node:fs')
const net = require('node:net')
const path = require('node:path')

const WINDOWS = process.platform === 'win32'
let backend = null
let origin = null
let quitting = false

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer()
    probe.unref()
    probe.on('error', reject)
    probe.listen(0, '127.0.0.1', () => {
      const { port } = probe.address()
      probe.close(() => resolve(port))
    })
  })
}

function backendCommand(port) {
  if (app.isPackaged) {
    const dir = path.join(process.resourcesPath, 'backend', 'super-tutor-server')
    return { cmd: path.join(dir, WINDOWS ? 'super-tutor-server.exe' : 'super-tutor-server'), args: ['--port', String(port)] }
  }
  // Development: run from the repository (expects `pip install -e .` and `npm run build` in ../web).
  // The repository's own virtual environment if there is one (README), else SUPERTUTOR_PYTHON or the system Python.
  const venv = path.join(__dirname, '..', '.venv', WINDOWS ? 'Scripts/python.exe' : 'bin/python')
  const python = process.env.SUPERTUTOR_PYTHON || (fs.existsSync(venv) ? venv : WINDOWS ? 'python' : 'python3')
  return { cmd: python, args: ['-m', 'supertutor', '--port', String(port)], cwd: path.join(__dirname, '..') }
}

function startBackend(port) {
  const { cmd, args, cwd } = backendCommand(port)
  const env = { ...process.env }
  if (app.isPackaged) {
    env.SUPERTUTOR_WEBUI = path.join(process.resourcesPath, 'webui')
    const seed = path.join(process.resourcesPath, 'seed')
    if (fs.existsSync(path.join(seed, 'questions.jsonl'))) env.SUPERTUTOR_SEED_DIR = seed
  } else {
    env.SUPERTUTOR_WEBUI = path.join(__dirname, '..', 'web', 'out')
  }
  fs.mkdirSync(app.getPath('logs'), { recursive: true })
  const log = fs.openSync(path.join(app.getPath('logs'), 'server.log'), 'a')
  backend = spawn(cmd, args, { cwd, env, stdio: ['ignore', log, log], windowsHide: true })
  backend.on('exit', code => {
    if (!quitting) {
      dialog.showErrorBox('Super Tutor stopped', `The app's server stopped unexpectedly (code ${code}). Look in the log folder:\n${app.getPath('logs')}`)
      app.quit()
    }
  })
}

async function waitForServer(port, seconds = 90) {
  const deadline = Date.now() + seconds * 1000
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/health`)
      if (res.ok) return
    } catch {
      /* not up yet */
    }
    await new Promise(r => setTimeout(r, 250))
  }
  throw new Error('The server did not start in time.')
}

const isOurs = url => {
  try {
    return new URL(url).origin === origin
  } catch {
    return false
  }
}
const isHttps = url => {
  try {
    return new URL(url).protocol === 'https:'
  } catch {
    return false
  }
}

function lockDown(win) {
  // Anything that is not our own page opens in the normal browser (https only) or is refused.
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (isHttps(url)) void shell.openExternal(url)
    return { action: 'deny' }
  })
  const stayHome = (event, url) => {
    if (!isOurs(url)) {
      event.preventDefault()
      if (isHttps(url)) void shell.openExternal(url)
    }
  }
  win.webContents.on('will-navigate', stayHome)
  win.webContents.on('will-redirect', stayHome)
  win.webContents.on('will-attach-webview', event => event.preventDefault())
  session.defaultSession.setPermissionRequestHandler((_wc, _permission, callback) => callback(false))
  session.defaultSession.setPermissionCheckHandler(() => false)
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    // The Desmos calculator needs to compile code on the fly, so it runs on one page of its own, in a sandboxed frame, with its own policy.
    // That page may reach Desmos and nothing else. Every other page, the app itself included, stays fully locked down.
    const isCalculatorPage = isOurs(details.url) && new URL(details.url).pathname === '/desmos-frame.html'
    const policy = isCalculatorPage
      ? "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' https://www.desmos.com; style-src 'unsafe-inline' https://www.desmos.com; " +
        "img-src data: blob: https://www.desmos.com https://*.desmos.com; font-src data: https://www.desmos.com https://*.desmos.com; " +
        "connect-src https://www.desmos.com https://*.desmos.com; worker-src blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
      : "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; " +
        "font-src 'self' data:; connect-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    callback({ responseHeaders: { ...details.responseHeaders, 'Content-Security-Policy': [policy] } })
  })
}

async function createWindow() {
  const port = await freePort()
  origin = `http://127.0.0.1:${port}`
  startBackend(port)
  const win = new BrowserWindow({
    width: 1280, height: 860, minWidth: 900, minHeight: 600, show: false, backgroundColor: '#0c121d', title: 'Super Tutor',
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true, devTools: !app.isPackaged },
  })
  lockDown(win)
  win.once('ready-to-show', () => win.show())
  win.loadURL(`data:text/html,${encodeURIComponent('<body style="font:16px system-ui;background:#0c121d;color:#eaeef8;display:grid;place-items:center;height:100vh;margin:0">Starting Super Tutor…</body>')}`)
  try {
    await waitForServer(port)
    await win.loadURL(`${origin}/`)
  } catch (error) {
    dialog.showErrorBox('Super Tutor could not start', `${error.message}\nLog folder: ${app.getPath('logs')}`)
    app.quit()
  }
}

if (!app.requestSingleInstanceLock()) {
  app.quit()
} else {
  app.on('second-instance', () => {
    const [win] = BrowserWindow.getAllWindows()
    if (win) {
      if (win.isMinimized()) win.restore()
      win.focus()
    }
  })
  app.whenReady().then(() => {
    Menu.setApplicationMenu(Menu.buildFromTemplate([
      ...(process.platform === 'darwin' ? [{ role: 'appMenu' }] : []),
      { role: 'editMenu' },
      // No developer tools in the installed app: only reload and zoom.
      { label: 'View', submenu: [{ role: 'reload' }, { type: 'separator' }, { role: 'resetZoom' }, { role: 'zoomIn' }, { role: 'zoomOut' }, { type: 'separator' }, { role: 'togglefullscreen' }] },
      { role: 'windowMenu' },
    ]))
    void createWindow()
  })
  app.on('window-all-closed', () => app.quit())
  app.on('before-quit', () => {
    quitting = true
    if (backend && !backend.killed) backend.kill()
  })
}
