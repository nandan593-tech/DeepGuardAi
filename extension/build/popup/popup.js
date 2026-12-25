const consent = document.querySelector('#consent')
const start = document.querySelector('#start')
const stop = document.querySelector('#stop')
const assessment = document.querySelector('#assessment')
const latency = document.querySelector('#latency')
const connectionText = document.querySelector('#connectionText')
const modelText = document.querySelector('#modelText')
const connectionDot = document.querySelector('#connectionDot')
const themeToggle = document.querySelector('#themeToggle')

function applyTheme(theme) {
  const dark = theme === 'dark'
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  themeToggle.setAttribute('aria-pressed', String(dark))
  themeToggle.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme')
}

async function refresh() {
  try {
    const health = await fetch('http://127.0.0.1:8080/health').then(r => r.json())
    connectionText.textContent = health.status === 'ok' ? 'Backend connected' : 'Backend unavailable'
    connectionDot.style.background = health.status === 'ok' ? '#22c55e' : '#ef4444'
  } catch {
    connectionText.textContent = 'Backend offline'
    connectionDot.style.background = '#ef4444'
  }
  try {
    const readiness = await fetch('http://127.0.0.1:8080/model/readiness').then(r => r.json())
    modelText.textContent = readiness.status === 'READY' ? 'Wav2Vec2 audio ready' : 'Audio model unavailable'
  } catch {
    modelText.textContent = 'Model status unavailable'
  }
  chrome.storage.local.get(['monitoring', 'status', 'latestResult', 'inferenceLatencyMs'], state => {
    stop.disabled = !state.monitoring
    start.disabled = !consent.checked || !!state.monitoring
    if (state.status) connectionText.textContent = state.status
    if (state.latestResult?.assessment) assessment.textContent = state.latestResult.assessment
    if (state.inferenceLatencyMs !== undefined && state.inferenceLatencyMs !== null) {
      latency.textContent = `${Number(state.inferenceLatencyMs).toFixed(1)} ms`
    }
  })
}

consent.addEventListener('change', () => {
  chrome.storage.local.set({ consent: consent.checked })
  chrome.storage.local.get(['monitoring'], state => {
    start.disabled = !consent.checked || !!state.monitoring
    if (!consent.checked && state.monitoring) chrome.runtime.sendMessage({ type: 'EXTENSION_STOP' })
  })
})

start.addEventListener('click', () => {
  chrome.runtime.sendMessage({
    type: 'EXTENSION_START',
    source: document.querySelector('#source').value,
  }, refresh)
})

stop.addEventListener('click', () => {
  chrome.runtime.sendMessage({ type: 'EXTENSION_STOP' }, refresh)
})

document.querySelector('#openDashboard').addEventListener('click', () => {
  chrome.tabs.create({ url: 'http://127.0.0.1:5173/monitor' })
})

document.querySelector('#openSettings').addEventListener('click', () => {
  chrome.runtime.openOptionsPage()
})

themeToggle.addEventListener('click', () => {
  const nextTheme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'
  chrome.storage.local.set({ theme: nextTheme }, () => applyTheme(nextTheme))
})

chrome.storage.local.get(['consent', 'theme'], state => {
  applyTheme(state.theme)
  consent.checked = !!state.consent
  refresh()
})
