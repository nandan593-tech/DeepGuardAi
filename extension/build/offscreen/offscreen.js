let stream = null
let context = null
let processor = null
let socket = null
let sessionId = null

async function syncEvent(event) {
  if (!sessionId) return
  try {
    await fetch(`http://127.0.0.1:8080/sessions/${sessionId}/event`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(event),
    })
  } catch {
    // The website remains usable while the local backend is unavailable.
  }
}

function pcmEnvelope(floatArray) {
  const int16 = new Int16Array(floatArray.length)
  for (let i = 0; i < floatArray.length; i++) {
    int16[i] = Math.max(-32768, Math.min(32767, floatArray[i] * 32768))
  }
  let binary = ''
  const bytes = new Uint8Array(int16.buffer)
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i])
  return btoa(binary)
}

async function start(source, tabId) {
  stop()
  sessionId = crypto.randomUUID()
  if (source === 'tab' && tabId) {
    const streamId = await chrome.tabCapture.getMediaStreamId({ consumerTabId: tabId, targetSurface: 'tab' })
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        mandatory: {
          chromeMediaSource: 'tab',
          chromeMediaSourceId: streamId,
        },
      },
      video: false,
    })
  } else {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, sampleRate: 48000 },
      video: false,
    })
  }
  socket = new WebSocket('ws://127.0.0.1:8080/ws/analyze')
  socket.onopen = () => {
    syncEvent({ type: 'monitoring_status', status: 'Connected', active: true })
    chrome.runtime.sendMessage({
      type: 'SESSION_STATUS',
      active: true,
      status: 'Connected',
      sessionId,
    })
  }
  socket.onmessage = event => {
    let result
    try { result = JSON.parse(event.data) } catch { return }
    syncEvent({
      type: 'analysis_result',
      result,
      inferenceLatencyMs: result.inference_latency_ms,
      status: 'Monitoring',
      active: true,
    })
    chrome.runtime.sendMessage({
      type: 'SESSION_STATUS',
      active: true,
      status: 'Monitoring',
      result,
      sessionId,
      inferenceLatencyMs: result.inference_latency_ms,
    })
    chrome.runtime.sendMessage({ type: 'DEEPGUARD_RESULT', result })
  }
  socket.onerror = () => {
    chrome.runtime.sendMessage({ type: 'SESSION_STATUS', active: false, status: 'Connection error', sessionId })
  }

  context = new AudioContext()
  const sourceNode = context.createMediaStreamSource(stream)
  const analyser = context.createAnalyser()
  analyser.fftSize = 256
  sourceNode.connect(analyser)
  processor = context.createScriptProcessor(4096, 1, 1)
  sourceNode.connect(processor)
  processor.connect(context.destination)
  const targetRate = 16000
  let pcmBuffer = new Float32Array(0)

  processor.onaudioprocess = event => {
    if (!socket || socket.readyState !== WebSocket.OPEN) return
    const input = event.inputBuffer.getChannelData(0)
    const ratio = context.sampleRate / targetRate
    const outputLength = Math.floor(input.length / ratio)
    const resampled = new Float32Array(outputLength)
    for (let i = 0; i < outputLength; i++) {
      const position = i * ratio
      const base = Math.floor(position)
      const fraction = position - base
      resampled[i] = (input[base] || 0) * (1 - fraction) + (input[base + 1] || input[base] || 0) * fraction
    }
    const combined = new Float32Array(pcmBuffer.length + resampled.length)
    combined.set(pcmBuffer)
    combined.set(resampled, pcmBuffer.length)
    pcmBuffer = combined
    if (pcmBuffer.length >= targetRate * 3) {
      const frame = pcmBuffer.slice(0, targetRate * 3)
      pcmBuffer = pcmBuffer.slice(targetRate * 1.5)
      socket.send(JSON.stringify({
        type: 'pcm',
        sampleRate: targetRate,
        data: pcmEnvelope(frame),
      }))
    }
  }
}

function stop() {
  processor?.disconnect()
  processor = null
  context?.close()
  context = null
  stream?.getTracks().forEach(track => track.stop())
  stream = null
  socket?.close()
  socket = null
  chrome.runtime.sendMessage({
    type: 'SESSION_STATUS',
    active: false,
    status: 'Stopped',
    sessionId,
  })
}

chrome.runtime.onMessage.addListener(message => {
  if (message.type === 'OFFSCREEN_START') {
    start(message.source, message.tabId).catch(error => {
      chrome.runtime.sendMessage({
        type: 'SESSION_STATUS',
        active: false,
        status: 'Capture failed',
        sessionId,
        error: String(error),
      })
    })
  }
  if (message.type === 'OFFSCREEN_STOP') stop()
})
