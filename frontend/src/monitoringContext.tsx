import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, WS_BASE } from './api'

type MonitorEvent = {
  time: string
  timestamp: string
  elapsed_seconds: number
  risk: number | null
  smoothedRisk: number | null
  confidence: number | null
  assessment: string
  quality: number | null
  latency: number | null
}

type MonitoringState = {
  consent: boolean
  active: boolean
  status: string
  sessionId: string
  startedAt: number | null
  elapsedSeconds: number
  source: string
  result: Record<string, any> | null
  wave: number[]
  history: MonitorEvent[]
  timeline: Array<{ time: string; timestamp: string; elapsed_seconds: number; label: string; risk: number | null; smoothedRisk: number | null }>
  summary: Record<string, any> | null
  error: string | null
  setConsent: (value: boolean) => void
  start: () => Promise<void>
  stop: () => Promise<void>
}

const MonitoringContext = createContext<MonitoringState | null>(null)

export function MonitoringProvider({ children }: { children: ReactNode }) {
  const [consent, setConsentState] = useState(
    () => localStorage.getItem('deepguard-consent') === 'true',
  )
  const [active, setActive] = useState(false)
  const [status, setStatus] = useState('Disconnected')
  const [sessionId, setSessionId] = useState('')
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [source, setSource] = useState('Microphone')
  const [result, setResult] = useState<Record<string, any> | null>(null)
  const [wave, setWave] = useState<number[]>([])
  const [history, setHistory] = useState<MonitorEvent[]>([])
  const [timeline, setTimeline] = useState<Array<{
    time: string
    timestamp: string
    elapsed_seconds: number
    label: string
    risk: number | null
    smoothedRisk: number | null
  }>>([])
  const [summary, setSummary] = useState<Record<string, any> | null>(null)
  const [error, setError] = useState<string | null>(null)

  const streamRef = useRef<MediaStream | null>(null)
  const contextRef = useRef<AudioContext | null>(null)
  const processorRef = useRef<ScriptProcessorNode | null>(null)
  const socketRef = useRef<WebSocket | null>(null)
  const sessionRef = useRef('')
  const sequenceRef = useRef(0)
  const stoppedRef = useRef(false)
  const heartbeatTimerRef = useRef<number | null>(null)
  const sessionStartRef = useRef<number | null>(null)
  const waveformRef = useRef<Array<{time_seconds:number,min:number,max:number,rms:number}>>([])
  const waveformBucketRef = useRef({ started_at: 0, min: 1, max: -1, sum_squares: 0, count: 0 })
  const recorderRef = useRef<MediaRecorder | null>(null)
  const recordedChunksRef = useRef<Blob[]>([])

  useEffect(() => {
    if (!active || !startedAt) return
    const timer = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startedAt) / 1000))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [active, startedAt])

  function setConsent(value: boolean) {
    setConsentState(value)
    localStorage.setItem('deepguard-consent', String(value))
    if (!value) void stop()
  }

  useEffect(() => {
    if (!consent && active) void stop()
  }, [consent])

  useEffect(() => {
    return () => {
      stoppedRef.current = true
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.stop()
      }
      processorRef.current?.disconnect()
      contextRef.current?.close()
      streamRef.current?.getTracks().forEach(track => track.stop())
      socketRef.current?.close()
    }
  }, [])

  async function start() {
    if (!consent || active) return
    stoppedRef.current = false
    setStatus('Starting')
    setError(null)
    try {
      const session = await api.post(
        '/monitoring/sessions',
        JSON.stringify({ source: 'microphone', consent: true }),
        { 'Content-Type': 'application/json' },
      )
      sessionRef.current = session.session_id
      setSessionId(session.session_id)
      const sessionStartedAt = Date.now()
      sessionStartRef.current = sessionStartedAt
      setStartedAt(sessionStartedAt)
      setElapsedSeconds(0)
      setSummary(null)
      setHistory([])
      setTimeline([])
      setResult(null)
      waveformRef.current = []
      waveformBucketRef.current = {
        started_at: 0,
        min: 1,
        max: -1,
        sum_squares: 0,
        count: 0,
      }
      sequenceRef.current = 0

      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (stoppedRef.current) {
        stream.getTracks().forEach(track => track.stop())
        return
      }
      streamRef.current = stream
      setSource('Microphone')
      recordedChunksRef.current = []
      const retainConsent =
        localStorage.getItem('deepguard-retain-live-media') === 'true'
      if (retainConsent && typeof MediaRecorder !== 'undefined') {
        try {
          const recorder = new MediaRecorder(stream)
          recorderRef.current = recorder
          recorder.ondataavailable = event => {
            if (event.data.size > 0) recordedChunksRef.current.push(event.data)
          }
          recorder.start(1000)
        } catch {
          recorderRef.current = null
        }
      }

      const socket = new WebSocket(`${WS_BASE}/ws/analyze`)
      socketRef.current = socket
      socket.onopen = () => {
        setStatus('Monitoring')
        setActive(true)
        if (heartbeatTimerRef.current) window.clearInterval(heartbeatTimerRef.current)
        heartbeatTimerRef.current = window.setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send(JSON.stringify({ type: 'ping' }))
          }
        }, 10000)

        const context = new AudioContext()
        contextRef.current = context
        const sourceNode = context.createMediaStreamSource(stream)
        const analyser = context.createAnalyser()
        analyser.fftSize = 256
        sourceNode.connect(analyser)
        const processor = context.createScriptProcessor(4096, 1, 1)
        processorRef.current = processor
        sourceNode.connect(processor)
        processor.connect(context.destination)

        const sourceRate = context.sampleRate
        let pcmBuffer = new Float32Array(0)
        processor.onaudioprocess = event => {
          if (!streamRef.current || socket.readyState !== WebSocket.OPEN) return
          const input = event.inputBuffer.getChannelData(0)
          const combined = new Float32Array(pcmBuffer.length + input.length)
          combined.set(pcmBuffer)
          combined.set(input, pcmBuffer.length)
          pcmBuffer = combined
          if (pcmBuffer.length >= sourceRate * 3) {
            const frame = pcmBuffer.slice(0, sourceRate * 3)
            pcmBuffer = pcmBuffer.slice(sourceRate * 1.5)
            const int16 = new Int16Array(frame.length)
            for (let i = 0; i < frame.length; i++) {
              int16[i] = Math.max(-32768, Math.min(32767, frame[i] * 32768))
            }
            let binary = ''
            const bytes = new Uint8Array(int16.buffer)
            for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i])
            sequenceRef.current += 1
            socket.send(JSON.stringify({
              type: 'pcm',
              sequence: sequenceRef.current,
              sampleRate: sourceRate,
              data: btoa(binary),
            }))
          }
        }

        const values = new Uint8Array(analyser.fftSize)
        const draw = () => {
          if (!streamRef.current) return
          analyser.getByteTimeDomainData(values)
          const frame = Array.from(values, value => (value - 128) / 128)
          setWave(frame.slice(0, 48))
          const elapsed = sessionStartRef.current === null
            ? 0
            : (Date.now() - sessionStartRef.current) / 1000
          const bucket = waveformBucketRef.current
          for (const value of frame) {
            bucket.min = Math.min(bucket.min, value)
            bucket.max = Math.max(bucket.max, value)
            bucket.sum_squares += value * value
            bucket.count += 1
          }
          if (elapsed - bucket.started_at >= 0.25 && bucket.count > 0) {
            waveformRef.current.push({
              time_seconds: elapsed,
              min: bucket.min,
              max: bucket.max,
              rms: Math.sqrt(bucket.sum_squares / bucket.count),
            })
            waveformBucketRef.current = {
              started_at: elapsed,
              min: 1,
              max: -1,
              sum_squares: 0,
              count: 0,
            }
          }
          requestAnimationFrame(draw)
        }
        draw()
      }

      socket.onmessage = event => {
        const parsed = JSON.parse(event.data)
        if (parsed.type === 'pong') return
        if (parsed.type === 'duplicate') return
        if (parsed.error) {
          setResult(null)
          setError(parsed.message ?? parsed.error)
          return
        }
        setResult(parsed)
        const now = new Date()
        const hasScore = typeof parsed.actual_model_score === 'number' &&
          Number.isFinite(parsed.actual_model_score) &&
          parsed.actual_model_score >= 0 &&
          parsed.actual_model_score <= 1
        const risk = hasScore ? parsed.actual_model_score * 100 : null
        const smoothedScore = typeof parsed.smoothed_model_score === 'number' &&
          Number.isFinite(parsed.smoothed_model_score) &&
          parsed.smoothed_model_score >= 0 &&
          parsed.smoothed_model_score <= 1
          ? parsed.smoothed_model_score * 100
          : null
        const hasConfidence = typeof parsed.model_confidence === 'number' &&
          Number.isFinite(parsed.model_confidence) &&
          parsed.model_confidence >= 0 &&
          parsed.model_confidence <= 1
        const confidence = hasConfidence ? parsed.model_confidence * 100 : null
        const assessment = parsed.assessment ?? 'INCONCLUSIVE'
        const sequence = Number.isInteger(parsed.stream_sequence)
          ? parsed.stream_sequence as number
          : null
        const elapsed = sequence === null
          ? (sessionStartRef.current === null ? 0 : (now.getTime() - sessionStartRef.current) / 1000)
          : (sequence + 1) * 1.5
        const timestamp = now.toISOString()
        setHistory(items => [...items, {
          time: `${elapsed.toFixed(1)} s`,
          timestamp,
          elapsed_seconds: elapsed,
          risk,
          smoothedRisk: smoothedScore,
          confidence,
          assessment,
          quality: typeof parsed.audio_quality?.score === 'number'
            ? parsed.audio_quality.score
            : null,
          latency: parsed.inference_latency_ms ?? null,
        }])
        setTimeline(items => [...items, {
          time: `${elapsed.toFixed(1)} s`,
          timestamp,
          elapsed_seconds: elapsed,
          label: assessment,
          risk,
          smoothedRisk: smoothedScore,
        }])
        void api.post(
          `/monitoring/sessions/${sessionRef.current}/events`,
          JSON.stringify({
            assessment,
            risk_score: risk,
            synthetic_voice_score: parsed.actual_model_score ?? null,
            smoothed_model_score: parsed.smoothed_model_score ?? null,
            confidence,
            audio_quality: parsed.audio_quality?.score ?? null,
            quality_usable: parsed.audio_quality?.usable_for_inference ?? false,
            inference_latency_ms: parsed.inference_latency_ms ?? null,
            score_semantics: parsed.score_semantics,
            timestamp,
            elapsed_seconds: elapsed,
          }),
          { 'Content-Type': 'application/json' },
        ).catch(eventError => {
          setError(eventError instanceof Error
            ? `Could not persist a monitoring event: ${eventError.message}`
            : 'Could not persist a monitoring event.')
        })
      }
      socket.onerror = () => {
        setStatus('Connection error')
        setError('The analysis WebSocket connection failed.')
      }
      socket.onclose = () => {
        if (streamRef.current && !stoppedRef.current) setStatus('Reconnecting')
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Capture unavailable'
      setStatus(message)
      setError(message)
      setActive(false)
    }
  }

  async function stop() {
    stoppedRef.current = true
    processorRef.current?.disconnect()
    processorRef.current = null
    await contextRef.current?.close()
    contextRef.current = null
    if (heartbeatTimerRef.current !== null) {
      window.clearInterval(heartbeatTimerRef.current)
      heartbeatTimerRef.current = null
    }
    socketRef.current?.close()
    socketRef.current = null
    streamRef.current?.getTracks().forEach(track => track.stop())
    streamRef.current = null

    if (sessionRef.current) {
      const lastBucket = waveformBucketRef.current
      if (lastBucket.count > 0) {
        waveformRef.current.push({
          time_seconds: sessionStartRef.current === null
            ? 0
            : (Date.now() - sessionStartRef.current) / 1000,
          min: lastBucket.min,
          max: lastBucket.max,
          rms: Math.sqrt(lastBucket.sum_squares / lastBucket.count),
        })
        waveformBucketRef.current = {
          started_at: 0,
          min: 1,
          max: -1,
          sum_squares: 0,
          count: 0,
        }
      }
      const risks = history
        .map(item => item.risk)
        .filter((value): value is number => typeof value === 'number' && Number.isFinite(value))
      const suspicious = timeline.filter(item => item.label === 'SUSPICIOUS_SYNTHETIC').length
      const completed = {
        status: 'COMPLETED',
        assessment: result?.assessment ?? 'INCONCLUSIVE',
        duration_seconds: sessionStartRef.current === null
          ? 0
          : Math.max(0, (Date.now() - sessionStartRef.current) / 1000),
        average_risk: risks.length ? risks.reduce((sum, value) => sum + value, 0) / risks.length : null,
        maximum_risk: risks.length ? Math.max(...risks) : null,
        average_synthetic_voice_score: risks.length ? risks.reduce((sum, value) => sum + value, 0) / risks.length / 100 : null,
        maximum_synthetic_voice_score: risks.length ? Math.max(...risks) / 100 : null,
        total_segments: history.length,
        suspicious_segments: suspicious,
        suspicious_timestamps: timeline
          .filter(item => item.label === 'SUSPICIOUS_SYNTHETIC')
          .map(item => ({ timestamp: item.timestamp, elapsed_seconds: item.elapsed_seconds })),
        suspicious_intervals: timeline
          .filter(item => item.label === 'SUSPICIOUS_SYNTHETIC')
          .map(item => ({
            start_seconds: Math.max(0, item.elapsed_seconds - 3),
            end_seconds: item.elapsed_seconds,
            detected_at: item.timestamp,
          })),
        detection_timestamps: timeline.map(item => ({
          timestamp: item.timestamp,
          elapsed_seconds: item.elapsed_seconds,
          assessment: item.label,
        })),
        waveform: waveformRef.current,
        waveform_timestamps: waveformRef.current.map(point => point.time_seconds),
        risk_timeline: history.map(item => ({
          time: item.time,
          timestamp: item.timestamp,
          elapsed_seconds: item.elapsed_seconds,
          risk: item.risk,
          synthetic_voice_score: item.risk === null ? null : item.risk / 100,
          smoothed_model_score: item.smoothedRisk === null ? null : item.smoothedRisk / 100,
          assessment: item.assessment,
        })),
        confidence_timeline: history.map(item => ({
          time: item.time,
          timestamp: item.timestamp,
          elapsed_seconds: item.elapsed_seconds,
          confidence: item.confidence,
          confidence_semantics: "Maximum uncalibrated softmax class score",
        })),
        classification_timeline: history.map(item => ({
          time: item.time,
          timestamp: item.timestamp,
          elapsed_seconds: item.elapsed_seconds,
          label: item.assessment,
        })),
        confidence_semantics: 'Maximum uncalibrated softmax class score; not calibrated model confidence.',
        risk_semantics: 'Uncalibrated AIVoice-class softmax score shown on a 0-100 display scale; not a risk probability or scam risk.',
      }
      try {
        await new Promise(resolve => window.setTimeout(resolve, recorderRef.current ? 250 : 0))
        if (
          localStorage.getItem('deepguard-retain-live-media') === 'true'
          && recordedChunksRef.current.length > 0
        ) {
          const recording = new Blob(recordedChunksRef.current, { type: 'audio/webm' })
          const form = new FormData()
          form.append('summary', JSON.stringify(completed))
          form.append('media', recording, `${sessionRef.current}-recording.webm`)
          const saved = await api.post(
            `/monitoring/sessions/${sessionRef.current}/stop`,
            form,
          )
          setSummary(saved.summary ?? completed)
        } else {
          const saved = await api.post(
            `/monitoring/sessions/${sessionRef.current}/stop`,
            JSON.stringify(completed),
            { 'Content-Type': 'application/json' },
          )
          setSummary(saved.summary ?? completed)
        }
        setError(null)
      } catch (saveError) {
        const message = saveError instanceof Error ? saveError.message : 'Could not save the completed monitoring session.'
        setError(`Session stopped, but persistence failed: ${message}`)
        setStatus('Save failed')
      }
    }
    setActive(false)
    setStatus('Stopped')
  }

  useEffect(() => {
    return () => {
      if (active) void stop()
    }
  }, [])

  const value: MonitoringState = {
    consent,
    active,
    status,
    sessionId,
    startedAt,
    elapsedSeconds,
    source,
    result,
    wave,
    history,
    timeline,
    summary,
    error,
    setConsent,
    start,
    stop,
  }

  return (
    <MonitoringContext.Provider value={value}>
      {children}
    </MonitoringContext.Provider>
  )
}

export function useMonitoring() {
  const context = useContext(MonitoringContext)
  if (!context) throw new Error('useMonitoring must be used inside MonitoringProvider')
  return context
}
