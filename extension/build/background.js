let offscreenCreated = false

async function ensureOffscreen() {
  if (offscreenCreated) return
  const contexts = await chrome.runtime.getContexts({
    contextTypes: ['OFFSCREEN_DOCUMENT'],
  })
  if (contexts.length === 0) {
    await chrome.offscreen.createDocument({
      url: 'offscreen/offscreen.html',
      reasons: ['USER_MEDIA'],
      justification: 'Capture authorized microphone or tab audio for local DeepGuardAI analysis.',
    })
  }
  offscreenCreated = true
}

async function startCapture(source) {
  await ensureOffscreen()
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true })
  const tabId = tabs[0]?.id
  chrome.runtime.sendMessage({
    type: 'OFFSCREEN_START',
    source,
    tabId,
  })
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === 'EXTENSION_START') {
    chrome.storage.local.set({ monitoring: true, consent: true, startedAt: Date.now() })
    startCapture(message.source || 'microphone').catch(error => {
      chrome.storage.local.set({ monitoring: false, status: 'Capture failed', error: String(error) })
    })
    sendResponse({ accepted: true })
  }
  if (message.type === 'EXTENSION_STOP') {
    chrome.runtime.sendMessage({ type: 'OFFSCREEN_STOP' })
    chrome.storage.local.set({ monitoring: false, status: 'Stopped', stoppedAt: Date.now() })
    sendResponse({ accepted: true })
  }
  if (message.type === 'SESSION_STATUS') {
    chrome.storage.local.set({
      monitoring: message.active,
      status: message.status,
      latestResult: message.result || null,
      sessionId: message.sessionId || null,
      inferenceLatencyMs: message.inferenceLatencyMs ?? null,
    })
  }
  if (message.type === 'DEEPGUARD_RESULT') {
    const assessment = message.result?.assessment
    if (assessment === 'SUSPICIOUS_SYNTHETIC') {
      chrome.notifications.create({
        type: 'basic',
        iconUrl: 'icons/icon128.png',
        title: 'DeepGuardAI warning',
        message: 'Suspicious synthetic audio indicators detected. Verify through a trusted channel.',
      })
    }
  }
  return true
})
