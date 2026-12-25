import { useEffect, useMemo, useRef, useState } from 'react'
import { BrowserRouter, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import {
  Activity, AudioLines, AudioWaveform, BrainCircuit, ChartNoAxesCombined,
  ChevronLeft, ChevronRight, CircleHelp, FileArchive, FileText, Fingerprint,
  History, House, Layers, LayoutDashboard, LockKeyhole, Mic, Moon, Puzzle, Captions,
  Settings, Shield, ShieldAlert, ShieldCheck, Sun, TriangleAlert, Upload,
  Video, WalletCards, X, FlaskConical, ClipboardCheck, Lightbulb,
} from 'lucide-react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { jsPDF } from 'jspdf'
import { api, API_BASE } from './api'
import { useMonitoring } from './monitoringContext'
import { useWorkspace } from './workspaceContext'
import { LocalizationProvider, translateNode, useLocalization, type Locale } from './i18n'

type AnyResult = Record<string, any>

function triggerDownload(anchor: HTMLAnchorElement) {
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
}

function downloadBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  triggerDownload(anchor)
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const navGroups = [
  { title: 'Overview', items: [
    { to: '/overview', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/monitor', label: 'Live Monitoring', icon: Activity },
  ]},
  { title: 'AI Detection', items: [
    { to: '/audio', label: 'Audio Detection', icon: AudioWaveform },
    { to: '/video', label: 'Video Detection', icon: Video },
    { to: '/speaker', label: 'Speaker Consistency', icon: Fingerprint },
    { to: '/lipsync', label: 'Lip-Sync Analysis', icon: AudioLines },
    { to: '/multimodal', label: 'Multimodal Analysis', icon: Layers },
    { to: '/transcription', label: 'Live Transcription', icon: Captions },
  ]},
  { title: 'Threat Intelligence', items: [
    { to: '/scam', label: 'Scam Intelligence', icon: ShieldAlert },
    { to: '/threats', label: 'Threat Center', icon: TriangleAlert },
  ]},
  { title: 'Analytics', items: [
    { to: '/history', label: 'Analysis History', icon: History },
    { to: '/benchmarks', label: 'Accuracy and Benchmarks', icon: ChartNoAxesCombined },
    { to: '/compression', label: 'Compression Resilience', icon: FileArchive },
    { to: '/testing', label: 'Testing and Evaluation', icon: FlaskConical },
    { to: '/evaluation-history', label: 'Evaluation History', icon: ClipboardCheck },
    { to: '/improvements', label: 'Future Improvements', icon: Lightbulb },
    { to: '/reports', label: 'Reports', icon: FileText },
  ]},
  { title: 'System', items: [
    { to: '/models', label: 'AI Model Status', icon: BrainCircuit },
    { to: '/extension', label: 'Chrome Extension', icon: Puzzle },
    { to: '/privacy', label: 'Privacy and Consent', icon: ShieldCheck },
    { to: '/settings', label: 'Settings', icon: Settings },
    { to: '/help', label: 'Help Center', icon: CircleHelp },
  ]},
]

function downloadJson(name: string, data: unknown) {
  downloadBlob(
    name,
    new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
  )
}

function downloadWaveformJson(name: string, session: AnyResult) {
  downloadJson(name, {
    session_id: session.id,
    waveform: session.waveform ?? session.summary?.waveform ?? [],
    timestamps: session.summary?.waveform_timestamps
      ?? session.waveform?.map((point: AnyResult) => point.time_seconds),
    risk_timeline: session.risk_timeline ?? [],
    confidence_timeline: session.confidence_timeline ?? [],
  })
}

function downloadWaveformPng(name: string, waveform: Array<number | AnyResult>) {
  const canvas = document.createElement('canvas')
  canvas.width = 1200
  canvas.height = 300
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--card') || '#111b2b'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.strokeStyle = '#0891b2'
  ctx.beginPath()
  waveform.forEach((point, index) => {
    const x = index / Math.max(1, waveform.length - 1) * canvas.width
    const minimum = typeof point === 'number' ? point : Number(point.min ?? point.rms ?? 0)
    const maximum = typeof point === 'number' ? point : Number(point.max ?? point.rms ?? 0)
    const upper = (1 - maximum) / 2 * canvas.height
    const lower = (1 - minimum) / 2 * canvas.height
    ctx.moveTo(x, upper)
    ctx.lineTo(x, lower)
  })
  ctx.stroke()
  const link = document.createElement('a')
  link.download = name
  link.href = canvas.toDataURL('image/png')
  triggerDownload(link)
}

function downloadDataUrl(name: string, dataUrl: string) {
  const link = document.createElement('a')
  link.download = name
  link.href = dataUrl
  triggerDownload(link)
}

function downloadPdf(
  name: string,
  item: AnyResult,
  translate: (text: string) => string = text => text,
) {
  const pdf = new jsPDF({ unit: 'pt', format: 'a4' })
  pdf.setProperties({ title: translate('DeepGuardAI Analysis Report') })
  pdf.setFont('helvetica', 'bold')
  pdf.setFontSize(18)
  pdf.text('DeepGuardAI', 40, 50)
  pdf.setFont('helvetica', 'normal')
  pdf.setFontSize(10)
  pdf.text(`${translate('Analysis')}: ${item.title ?? translate('Media analysis')}`, 40, 72)
  pdf.text(`${translate('Date')}: ${item.createdAt ? new Date(item.createdAt).toLocaleString() : new Date().toLocaleString()}`, 40, 88)
  pdf.text(`${translate('Media type')}: ${item.type ?? translate('unknown')}`, 40, 104)
  const result = item.result ?? item
  const analysisId = result.analysis_id ?? item.id
  if (analysisId) pdf.text(`${translate('Analysis ID')}: ${String(analysisId)}`, 40, 120)
  let y = 148
  const addPlot = (
    title: string,
    rawPoints: unknown[],
    valueKey: string,
    range?: [number, number],
    xKey?: string,
  ) => {
    const points = rawPoints.map((point, index) => {
      const object = typeof point === 'object' && point !== null
        ? point as AnyResult
        : { [valueKey]: point }
      const value = typeof object[valueKey] === 'number' ? object[valueKey] : Number.NaN
      const x = xKey && typeof object[xKey] === 'number' ? object[xKey] : index
      return { index, x, value }
    }).filter(point => Number.isFinite(point.value) && Number.isFinite(point.x))
    if (!points.length) return
    if (y + 130 > 770) { pdf.addPage(); y = 50 }
    y += 10
    pdf.setFont('helvetica', 'bold')
    pdf.text(translate(title), 40, y)
    const x = 46
    const top = y + 10
    const width = 500
    const height = 76
    const min = range?.[0] ?? Math.min(...points.map(point => point.value))
    const max = range?.[1] ?? Math.max(...points.map(point => point.value))
    const span = max === min ? 1 : max - min
    const minX = Math.min(...points.map(point => point.x))
    const maxX = Math.max(...points.map(point => point.x))
    const spanX = maxX === minX ? 1 : maxX - minX
    pdf.setDrawColor(148, 163, 184)
    pdf.rect(x, top, width, height)
    pdf.setDrawColor(37, 99, 235)
    pdf.setLineWidth(1.5)
    points.forEach((point, index) => {
      if (index === 0) return
      const previous = points[index - 1]
      const x1 = x + (previous.x - minX) / spanX * width
      const x2 = x + (point.x - minX) / spanX * width
      const y1 = top + height - (previous.value - min) / span * height
      const y2 = top + height - (point.value - min) / span * height
      pdf.line(x1, y1, x2, y2)
    })
    pdf.setFont('helvetica', 'normal')
    pdf.setFontSize(8)
    const xLabel = xKey ? ` · ${translate(xKey)}: ${minX.toFixed(2)}–${maxX.toFixed(2)}` : ''
    pdf.text(`${translate('Samples')}: ${points.length} · ${translate('range')}: ${min.toFixed(3)}–${max.toFixed(3)}${xLabel}`, x, top + height + 12)
    pdf.setFontSize(10)
    y = top + height + 30
  }
  const addWrappedLine = (text: string) => {
    const lines = pdf.splitTextToSize(text, 515)
    if (y + lines.length * 12 > 770) {
      pdf.addPage()
      y = 50
    }
    pdf.text(lines, 40, y)
    y += lines.length * 12 + 2
  }
  pdf.setFont('helvetica', 'bold')
  pdf.text(translate('Actual result'), 40, y)
  pdf.setFont('helvetica', 'normal')
  y += 18
  pdf.text(`${translate('Assessment')}: ${String(result.assessment ?? result.risk_category ?? result.status ?? translate('Not available'))}`, 40, y)
  y += 16
  const scoreValue = result.actual_model_score
  const hasModelScore = typeof scoreValue === 'number' && Number.isFinite(scoreValue)
    && scoreValue >= 0 && scoreValue <= 1
  if (hasModelScore) {
    pdf.text(`${translate('Uncalibrated model score')}: ${String(result.actual_model_score)}`, 40, y)
    y += 16
  }
  if (result.inference_latency_ms !== undefined) {
    pdf.text(`${translate('Inference latency')}: ${String(result.inference_latency_ms)} ms`, 40, y)
    y += 16
  }
  if (result.model_name || result.model_version) {
    pdf.text(`${translate('Model')}: ${String(result.model_name ?? translate('Not reported'))} · ${String(result.model_version ?? translate('Not reported'))}`, 40, y)
    y += 16
  }
  if (result.video_quality) {
    const video = result.video_quality
    const metadata = [
      `${translate('Video')}: ${video.resolution ?? translate('resolution unavailable')} · ${typeof video.fps === 'number' ? `${video.fps.toFixed(2)} fps` : translate('FPS unavailable')} · ${typeof video.duration_seconds === 'number' ? `${video.duration_seconds.toFixed(2)} s` : translate('duration unavailable')}`,
      `${translate('Frames')}: ${video.total_frame_count ?? translate('unknown')} total, ${video.sampled_frame_count ?? 0} sampled, ${video.usable_frame_count ?? 0} usable, ${video.rejected_frame_count ?? 0} rejected, ${video.inconclusive_frame_count ?? 0} inconclusive`,
      `${translate('Sampling')}: ${video.sampling_method ?? translate('not reported')} · ${translate('budget')} ${video.sampling_budget ?? translate('not reported')} · ${translate('codec')} ${video.codec_fourcc ?? translate('not reported')}`,
    ]
    for (const line of metadata) {
      const wrapped = pdf.splitTextToSize(line, 515)
      pdf.text(wrapped, 40, y)
      y += wrapped.length * 12 + 3
    }
  }
  if (result.assessment_reason) {
    const wrapped = pdf.splitTextToSize(String(result.assessment_reason), 515)
    pdf.text(wrapped, 40, y)
    y += wrapped.length * 12 + 3
  }
  if (result.analysis_duration_ms != null) {
    addWrappedLine(`${translate('Analysis duration')}: ${String(result.analysis_duration_ms)} ms`)
  }
  if (result.experimental_alignment_correlation != null) {
    addWrappedLine(
      `${translate('Experimental, unvalidated correlation')}: ${String(result.experimental_alignment_correlation)}`,
    )
  }
  if (result.evidence_quality && typeof result.evidence_quality === 'object') {
    const faceCoverage = typeof result.evidence_quality.face_coverage === 'number'
      ? `${(result.evidence_quality.face_coverage * 100).toFixed(1)}%`
      : translate('Not available')
    addWrappedLine(
      `${translate('Evidence quality')}: ${translate(String(result.evidence_quality.status ?? 'Not available'))} · ${translate('Face sample coverage')}: ${faceCoverage} · ${translate('Face samples')}: ${String(result.evidence_quality.face_sample_count ?? translate('Not available'))}`,
    )
  }
  if (result.experimental_audio_video_offset_ms != null) {
    pdf.text(
      `${translate('Experimental, unvalidated audio-video offset')}: ${String(result.experimental_audio_video_offset_ms)} ms`,
      40,
      y,
    )
    y += 16
  }
  const syncnet = result.syncnet_model
  const syncnetTracks = Array.isArray(syncnet?.tracks) ? syncnet.tracks : []
  if (syncnet && typeof syncnet === 'object') {
    addWrappedLine(
      `${translate('SyncNet V2')}: ${translate(String(syncnet.status ?? 'Not reported'))} · ${translate('raw alignment measurements only')}`,
    )
    if (syncnet.reason) {
      addWrappedLine(
        `${translate('SyncNet reason')}: ${translate(String(syncnet.reason))}${syncnet.reason_code ? ` (${String(syncnet.reason_code)})` : ''}`,
      )
    }
    if (syncnet.model_name || syncnet.model_version || syncnet.license) {
      addWrappedLine(
        `${translate('SyncNet model')}: ${String(syncnet.model_name ?? translate('Not reported'))} · ${String(syncnet.model_version ?? translate('Not reported'))} · ${translate('License')}: ${String(syncnet.license ?? translate('Not reported'))}`,
      )
    }
    if (syncnet.source) {
      addWrappedLine(`${translate('Source')}: ${String(syncnet.source)}`)
    }
    if (typeof syncnet.measured_duration_seconds === 'number') {
      const coverage = typeof syncnet.duration_coverage_ratio === 'number'
        ? ` (${(syncnet.duration_coverage_ratio * 100).toFixed(1)}% ${translate('of video duration')})`
        : ''
      addWrappedLine(
        `${translate('Measured video coverage')}: ${syncnet.measured_duration_seconds.toFixed(2)} s${coverage}`,
      )
    }
    if (
      typeof syncnet.audio_duration_seconds === 'number' &&
      typeof syncnet.measured_duration_seconds === 'number'
    ) {
      const coverage = typeof syncnet.audio_window_coverage_ratio === 'number'
        ? ` (${(syncnet.audio_window_coverage_ratio * 100).toFixed(1)}%)`
        : ''
      addWrappedLine(
        `${translate('Audio coverage of analyzed window')}: ${syncnet.audio_duration_seconds.toFixed(2)} / ${syncnet.measured_duration_seconds.toFixed(2)} s${coverage}`,
      )
    }
    const diagnostics = syncnet.face_tracking_diagnostics
    if (diagnostics && typeof diagnostics === 'object') {
      const coverage = typeof diagnostics.face_detection_coverage_ratio === 'number'
        ? `${(diagnostics.face_detection_coverage_ratio * 100).toFixed(1)}%`
        : translate('Not available')
      const attempts = diagnostics.face_track_attempt_count ?? translate('Not available')
      const modelLoad = typeof diagnostics.model_load_duration_ms === 'number'
        ? `${diagnostics.model_load_duration_ms.toFixed(1)} ms`
        : translate('Not available')
      const pipelineDuration = typeof diagnostics.pipeline_duration_ms === 'number'
        ? `${diagnostics.pipeline_duration_ms.toFixed(1)} ms`
        : translate('Not available')
      const sceneLengths = Array.isArray(diagnostics.scene_lengths_frames)
        ? diagnostics.scene_lengths_frames.join(', ') || '—'
        : translate('Not available')
      addWrappedLine(
        `${translate('S3FD face-detection coverage')}: ${coverage} · ${translate('detected frames')}: ${String(diagnostics.face_detection_frame_count ?? translate('Not available'))} · ${translate('accepted face tracks')}: ${String(diagnostics.face_track_lengths_frames?.length ?? 0)} · ${translate('Tracking attempts')}: ${String(attempts)} · ${translate('Detected scenes')}: ${String(diagnostics.scene_count ?? translate('Not available'))} · ${translate('Eligible scenes for tracking')}: ${String(diagnostics.tracking_eligible_scene_count ?? translate('Not available'))} · ${translate('Scene lengths (frames)')}: ${sceneLengths}`,
      )
      addWrappedLine(
        `${translate('Model load duration')}: ${modelLoad} · ${translate('SyncNet pipeline duration')}: ${pipelineDuration}`,
      )
    }
    syncnetTracks.forEach((track: AnyResult) => {
      addWrappedLine(
        `${translate('Track')} ${String(track.track_index)} · ${translate('Track duration (s)')}: ${String(track.duration_seconds ?? translate('Not available'))} · ${translate('offset')}: ${String(track.offset_ms)} ms · ${translate('Audio coverage')}: ${typeof track.audio_coverage_ratio === 'number' ? `${(track.audio_coverage_ratio * 100).toFixed(1)}%` : translate('Not available')} · LSE-C ${Number(track.lse_c).toFixed(3)} · LSE-D ${Number(track.lse_d).toFixed(3)}`,
      )
    })
  }
  if (hasModelScore) {
    const score = scoreValue * 100
    pdf.setFont('Helvetica', 'normal')
    pdf.text('Uncalibrated model score (display scale / 100)', 40, y)
    y += 10
    pdf.setFillColor(226, 232, 240)
    pdf.rect(40, y, 220, 8, 'F')
    pdf.setFillColor(99, 102, 241)
    pdf.rect(40, y, 220 * score / 100, 8, 'F')
    pdf.setFontSize(8)
    pdf.text(`${score.toFixed(1)} / 100`, 268, y + 7)
    pdf.setFontSize(10)
    y += 22
  }
  const frameSeries = Array.isArray(result.frame_scores)
    ? result.frame_scores.filter((point: AnyResult) =>
      typeof point.score === 'number' && Number.isFinite(point.score)
    )
    : []
  if (frameSeries.length) {
    addPlot(
      'Actual uncalibrated Fake-class score by video time (s)',
      frameSeries,
      'score',
      [0, 1],
      'time_seconds',
    )
    addPlot(
      'Measured frame blur (Laplacian variance)',
      frameSeries.map((point: AnyResult) => ({
        time_seconds: point.time_seconds,
        value: point.quality?.laplacian_variance,
      })),
      'value',
      undefined,
      'time_seconds',
    )
    addPlot(
      'Measured per-frame inference latency (ms)',
      frameSeries.map((point: AnyResult) => ({
        time_seconds: point.time_seconds,
        value: point.inference_latency_ms,
      })),
      'value',
      undefined,
      'time_seconds',
    )
  } else if (Array.isArray(result.evidence_summary?.window_scores)) {
    addPlot(
      'Actual uncalibrated audio score timeline',
      result.evidence_summary.window_scores,
      'score',
      [0, 1],
      'start_seconds',
    )
  }
  if (syncnetTracks.length) {
    addPlot(
      'Raw SyncNet audio-video offset by face track (ms; not calibrated)',
      syncnetTracks,
      'offset_ms',
      undefined,
      'track_index',
    )
    addPlot(
      'Raw SyncNet LSE-C by face track (higher is more aligned; not a probability)',
      syncnetTracks,
      'lse_c',
      undefined,
      'track_index',
    )
    addPlot(
      'Raw SyncNet LSE-D by face track (lower is more aligned; not a probability)',
      syncnetTracks,
      'lse_d',
      undefined,
      'track_index',
    )
  }
  if (Array.isArray(result.audio_waveform) && result.audio_waveform.length) {
    addPlot(
      'Measured audio RMS waveform by time (s)',
      result.audio_waveform,
      'rms',
      undefined,
      'time_seconds',
    )
  }
  if (Array.isArray(result.suspicious_intervals)) {
    const intervals = result.suspicious_intervals.length
      ? result.suspicious_intervals.map((interval: AnyResult) =>
        `${String(interval.start_seconds)}–${String(interval.end_seconds)} s`
      ).join(', ')
      : translate('No suspicious intervals are inferred: this prototype has no validated lip-sync detector.')
    addWrappedLine(`${translate('Suspicious intervals')}: ${intervals}`)
  }
  if (Array.isArray(result.synchronization_timeline) && result.synchronization_timeline.length) {
    addPlot(
      'Measured mouth-region change by time (s)',
      result.synchronization_timeline,
      'mouth_motion',
      [0, 1],
      'time_seconds',
    )
    addPlot(
      'Measured audio RMS by time (s)',
      result.synchronization_timeline,
      'audio_rms',
      undefined,
      'time_seconds',
    )
  }
  if (Array.isArray(item.waveform) && item.waveform.length) {
    const hasEnvelope = item.waveform.some((point: unknown) =>
      typeof point === 'object' && point !== null &&
      ('min' in point || 'max' in point)
    )
    if (hasEnvelope) {
      addPlot(
        'Saved session waveform upper envelope',
        item.waveform.map((point: AnyResult, index: number) => ({
          time_seconds: point.time_seconds ?? index,
          value: point.max ?? point.rms,
        })),
        'value',
        [-1, 1],
        'time_seconds',
      )
      addPlot(
        'Saved session waveform lower envelope',
        item.waveform.map((point: AnyResult, index: number) => ({
          time_seconds: point.time_seconds ?? index,
          value: point.min ?? point.rms,
        })),
        'value',
        [-1, 1],
        'time_seconds',
      )
    } else {
      addPlot('Saved session waveform summary', item.waveform, 'value', [-1, 1])
    }
  }
  if (Array.isArray(item.risk_timeline) && item.risk_timeline.length) {
    addPlot('Saved session AIVoice-class score (0–100)', item.risk_timeline, 'risk', [0, 100])
  }
  if (Array.isArray(item.confidence_timeline) && item.confidence_timeline.length) {
    addPlot('Saved session confidence timeline', item.confidence_timeline, 'confidence')
  }
  const notes = [
    translate('No raw private recordings are included.'),
    translate('Scores are uncalibrated unless future validation establishes calibration.'),
    ...(result.model_limitations ?? []).map((note: string) => translate(note)),
    ...(result.syncnet_model?.model_limitations ?? []).map((note: string) => translate(note)),
  ]
  y += 8
  pdf.setFont('helvetica', 'bold')
  pdf.text(translate('Limitations and verification'), 40, y)
  pdf.setFont('helvetica', 'normal')
  y += 18
  for (const note of notes) {
    const lines = pdf.splitTextToSize(String(note), 515)
    pdf.text(lines, 40, y)
    y += lines.length * 12 + 4
    if (y > 770) { pdf.addPage(); y = 50 }
  }
  downloadBlob(name, pdf.output('blob'))
}

function recordHistory(type: string, title: string, result: AnyResult) {
  const item = { id: crypto.randomUUID(), type, title, result, createdAt: new Date().toISOString() }
  const existing = JSON.parse(localStorage.getItem('deepguard-history') ?? '[]')
  localStorage.setItem('deepguard-history', JSON.stringify([item, ...existing].slice(0, 50)))
  return item
}

function Shell() {
  const monitoring = useMonitoring()
  const workspace = useWorkspace()
  const { locale, setLocale, t } = useLocalization()
  const navigate = useNavigate()
  const introFrame = useRef<HTMLIFrameElement>(null)
  const [introActive, setIntroActive] = useState(true)
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('deepguard-sidebar') === 'collapsed')
  const [mobileOpen, setMobileOpen] = useState(false)
  const [dark, setDark] = useState(() => localStorage.getItem('deepguard-theme') === 'dark')
  const [backend, setBackend] = useState<AnyResult>({})
  useEffect(() => {
    if (!introActive) return
    const handleIntroMessage = (event: MessageEvent<unknown>) => {
      if (event.origin !== window.location.origin || event.source !== introFrame.current?.contentWindow) return
      if (typeof event.data !== 'object' || event.data === null || !('type' in event.data)
        || event.data.type !== 'deepguard-intro-complete') return
      setIntroActive(false)
      navigate('/overview', { replace: true })
    }
    window.addEventListener('message', handleIntroMessage)
    return () => window.removeEventListener('message', handleIntroMessage)
  }, [introActive, navigate])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('deepguard-theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {
    localStorage.setItem('deepguard-sidebar', collapsed ? 'collapsed' : 'expanded')
  }, [collapsed])
  useEffect(() => {
    api.get('/health').then(setBackend).catch(() => setBackend({ status: 'unreachable' }))
  }, [])

  return (
    <div className="app-shell">
      {introActive && <div className="cinematic-intro-overlay">
        <iframe ref={introFrame} className="cinematic-intro-frame" src="/intro/cinematic.html"
          title="DeepGuardAI cinematic introduction" allow="autoplay" />
      </div>}
      {mobileOpen && <button className="mobile-backdrop" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
      <aside className={`${collapsed ? 'sidebar collapsed' : 'sidebar'} ${mobileOpen ? 'mobile-open' : ''}`}>
        <button className="brand" onClick={() => location.assign('/')} aria-label="DeepGuardAI landing page">
          <span className="brand-mark" aria-hidden="true"><Shield className="brand-shield" size={22} /><AudioWaveform className="brand-wave" size={12} /></span>
          {!collapsed && <span className="brand-copy"><strong>DeepGuardAI</strong><small>Sentinel Pro</small></span>}
        </button>
        <nav className="sidebar-scroll" aria-label="Primary navigation">
          {navGroups.map(group => (
            <div className="nav-group" key={group.title}>
              {!collapsed && <span className="nav-group-title">{t(group.title)}</span>}
              {group.items.map(({ to, label, icon: Icon }) => (
                <NavLink key={to} to={to} end={to === '/'} title={collapsed ? t(label) : undefined}
                  onClick={() => setMobileOpen(false)}
                  className={({ isActive }) => isActive ? 'nav-item active' : 'nav-item'}>
                  <Icon size={20} strokeWidth={1.8} /><span>{t(label)}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-footer">
          <span className={backend.status === 'ok' ? 'status-dot' : 'status-dot offline'} />
          {!collapsed && <div><strong>{t(backend.status === 'ok' ? 'Backend connected' : 'Backend offline')}</strong><small>{API_BASE.replace(/^https?:\/\//, '')}</small></div>}
        </div>
        <button className="collapse" onClick={() => setCollapsed(!collapsed)}>
          {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
        </button>
      </aside>
      <main>
        <header className="topbar">
          <button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMobileOpen(true)}> <House size={17} /> </button>
          <div className="status"><span className="status-dot" /> {t('Local processing')}</div>
          <div className="top-actions">
            <select className="language-select" aria-label={t('Language')} value={locale} onChange={e => setLocale(e.target.value as Locale)}>
              <option value="en">English</option><option value="hi">हिन्दी</option><option value="te">తెలుగు</option>
            </select>
            <button className="icon-button" aria-label="Toggle theme" onClick={() => setDark(!dark)}>
              {dark ? <Sun size={17} /> : <Moon size={17} />}
            </button>
            <div className="avatar">DG</div>
          </div>
        </header>
        {workspace.jobs.some(job=>job.status==='running'||job.status==='queued') && <div className="task-center-bar">
          <span><strong>{t('Analysis Task Center')}</strong></span>
          {workspace.jobs.filter(job=>job.status==='running'||job.status==='queued').slice(0,3).map(job=><div className="task-pill" key={job.id}><span>{t(job.type)}</span><strong>{t(job.status)}</strong><small>{job.filename}</small>{job.status==='running'&&<button className="task-action" onClick={()=>workspace.cancelJob(job.id)}>{t('Cancel')}</button>}</div>)}
          <button className="button" onClick={()=>location.assign('/testing')}>{t('View tasks')}</button>
        </div>}
        {monitoring.active && <div className="global-monitoring-bar">
          <span className="global-recording"><i/> {t('Monitoring active')}</span>
          <span>{monitoring.source}</span>
          <span>{monitoring.elapsedSeconds}s</span>
          <span>{monitoring.status}</span>
          <NavLink to="/monitor" className="button">{t('View Live Monitoring')}</NavLink>
          <button className="button danger" onClick={()=>void monitoring.stop()}>{t('Stop')}</button>
        </div>}
        <div className="content">
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/overview" element={<Overview />} />
            <Route path="/monitor" element={<LiveMonitoring />} />
            <Route path="/audio" element={<AudioPage />} />
            <Route path="/video" element={<VideoPage />} />
            <Route path="/speaker" element={<SpeakerPage />} />
            <Route path="/lipsync" element={<LipSyncPage />} />
            <Route path="/multimodal" element={<MultimodalPage />} />
            <Route path="/transcription" element={<TranscriptionPage />} />
            <Route path="/scam" element={<ScamPage />} />
            <Route path="/threats" element={<ThreatCenter />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/benchmarks" element={<Benchmarks />} />
            <Route path="/compression" element={<Compression />} />
            <Route path="/models" element={<Models />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/extension" element={<ExtensionSetup />} />
            <Route path="/testing" element={<TestingEvaluation />} />
            <Route path="/evaluation-history" element={<EvaluationHistory />} />
            <Route path="/improvements" element={<FutureImprovements />} />
            <Route path="/privacy" element={<Privacy />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/help" element={<Help />} />
          </Routes>
        </div>
      </main>
    </div>
  )
}

function Page({ title, subtitle, children, action }: { title: string; subtitle?: string; children: React.ReactNode; action?: React.ReactNode }) {
  const { t } = useLocalization()
  return <section className="page"><div className="page-heading"><div><h1>{t(title)}</h1>{subtitle && <p>{t(subtitle)}</p>}</div>{translateNode(action, t)}</div>{translateNode(children, t)}</section>
}

function Card({ title, subtitle, children, className = '' }: { title?: string; subtitle?: string; children: React.ReactNode; className?: string }) {
  const { t } = useLocalization()
  return <div className={`card ${className}`}>{title && <div className="card-heading"><div><h3>{t(title)}</h3>{subtitle && <p>{t(subtitle)}</p>}</div></div>} {translateNode(children, t)}</div>
}

function Metric({ label, value, trend }: { label: string; value: string; trend?: string }) {
  const { t } = useLocalization()
  return <div className="metric"><p>{t(label)}</p><strong>{t(value)}</strong>{trend && <span>{t(trend)}</span>}</div>
}

function gaugeArc(startScore: number, endScore: number) {
  const point = (score: number) => {
    const angle = (180 - score * 1.8) * Math.PI / 180
    return { x: 130 + 100 * Math.cos(angle), y: 130 - 100 * Math.sin(angle) }
  }
  const start = point(startScore)
  const end = point(endScore)
  return `M ${start.x} ${start.y} A 100 100 0 0 1 ${end.x} ${end.y}`
}

function RiskGauge({ score, label }: { score: number | null; label: string }) {
  const { t } = useLocalization()
  const safe = score === null ? null : Math.max(0, Math.min(100, score))
  const needle = safe === null ? null : 180 - safe * 1.8
  return translateNode(<div className="risk-gauge" aria-label={safe === null ? 'Model score unavailable' : `Uncalibrated model score ${safe} out of 100`}>
    <svg className="risk-gauge-svg" viewBox="0 0 260 150" role="img">
      <path d={gaugeArc(0, 100)} fill="none" stroke="var(--border)" strokeWidth="18"/>
      {needle !== null && <>
        <line x1="130" y1="130" x2={130 + 82 * Math.cos(needle * Math.PI / 180)} y2={130 - 82 * Math.sin(needle * Math.PI / 180)} stroke="var(--text)" strokeWidth="3" strokeLinecap="round"/>
        <circle cx="130" cy="130" r="7" fill="var(--text)"/>
      </>}
    </svg>
    <div className="risk-gauge-value"><strong>{safe === null ? '—' : safe.toFixed(2)}</strong><span>{safe === null ? t('Score unavailable') : `${t(label)} · ${t('provisional')}`}</span></div>
  </div>, t)
}

function RiskBreakdown({ items }: { items: Array<{label:string;value:number;valueText?:string}> }) {
  const { t } = useLocalization()
  if (!items.length) return null
  return <div className="evidence-breakdown">{items.map(item=><div className="breakdown-row" key={item.label}><label>{t(item.label)}</label><div className="breakdown-bar"><i style={{width:`${Math.max(0,Math.min(100,item.value))}%`}}/></div><strong>{item.valueText ?? item.value}</strong></div>)}</div>
}

function Overview() {
  const [health, setHealth] = useState<AnyResult>({})
  const [stats,setStats]=useState<AnyResult>({})
  const [evaluation,setEvaluation]=useState<AnyResult>({})
  const [historySessions,setHistorySessions]=useState<AnyResult[]>([])
  const navigate = useNavigate()
  useEffect(() => {
    api.get('/health').then(setHealth).catch(() => setHealth({ status: 'unreachable' }))
    api.get('/dashboard/stats').then(setStats).catch(()=>setStats({}))
    api.get('/monitoring/sessions?limit=100').then(d=>setHistorySessions(d.sessions??[])).catch(()=>setHistorySessions([]))
    api.get('/evaluation/metrics').then(setEvaluation).catch(()=>setEvaluation({status:'NOT_EVALUATED'}))
  }, [])
  const videoEvaluation = evaluation.modalities?.video
  const videoBalancedAccuracy = typeof videoEvaluation?.balanced_accuracy === 'number'
    ? `${(videoEvaluation.balanced_accuracy * 100).toFixed(1)}%`
    : 'Not evaluated'
  const videoEvaluationSummary = videoEvaluation
    ? `${videoEvaluation.sample_count} samples · ${(Number(videoEvaluation.false_positive_rate) * 100).toFixed(1)}% FPR`
    : 'No video evaluation data'
  const data = historySessions
    .filter(session => session.summary &&
      typeof session.summary.average_risk === 'number' &&
      Number.isFinite(session.summary.average_risk) &&
      session.summary.average_risk >= 0 &&
      session.summary.average_risk <= 100)
    .slice(0,12)
    .reverse()
    .map((session,index)=>({
      time: session.started_at ? new Date(session.started_at).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}) : `Session ${index+1}`,
      score: session.summary.average_risk,
    }))
  return <Page title="Security overview" subtitle="Authorized media analysis and local model health" action={<button className="button primary" onClick={() => navigate('/monitor')}><Mic size={16}/> Start monitoring</button>}>
    <div className="metric-grid">
      <Card><Metric label="Backend status" value={health.status === 'ok' ? 'Operational' : 'Offline'} trend={health.local_only ? 'Local-only' : undefined} /></Card>
      <Card><Metric label="Analyses stored" value={String(stats.total_analyses??0)} trend="Database" /></Card>
      <Card><Metric label="Model status" value={health.model_available ? 'Available' : 'Unavailable'} trend="Audio checkpoint" /></Card>
      <Card><Metric label="Video balanced accuracy" value={videoBalancedAccuracy} trend={videoEvaluationSummary} /></Card>
    </div>
    <div className="dashboard-grid">
      <Card title="Synthetic-voice score activity" subtitle="Saved AIVoice-class model outputs × 100; not scam risk">
        <div className="chart">{data.length?<ResponsiveContainer width="100%" height="100%"><AreaChart data={data}><defs><linearGradient id="risk" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="var(--primary)" stopOpacity={0.2}/><stop offset="95%" stopColor="var(--primary)" stopOpacity={0}/></linearGradient></defs><CartesianGrid strokeDasharray="3 3" stroke="var(--border)" /><XAxis dataKey="time" stroke="var(--muted)" /><YAxis domain={[0,100]} stroke="var(--muted)" /><Tooltip formatter={value => [Number(value).toFixed(1), 'Uncalibrated AIVoice score / 100']}/><Area type="monotone" dataKey="score" name="AIVoice score" stroke="var(--primary)" fill="url(#risk)" /></AreaChart></ResponsiveContainer>:<div className="empty-state"><Shield size={24}/><p>No completed monitoring sessions with model scores.</p></div>}</div>
      </Card>
      <Card title="Model readiness" subtitle="Checked against local assets">
        <ModelList compact />
      </Card>
    </div>
  </Page>
}

function ModelList({ compact = false }: { compact?: boolean }) {
  const { t } = useLocalization()
  const [items, setItems] = useState<AnyResult[]>([])
  useEffect(() => {
    Promise.all([
      api.get('/model/readiness'),
      api.get('/model/readiness/video'),
      api.get('/speaker/readiness'),
    ]).then(([audio, video, speaker]) => setItems([
      { name: 'Wav2Vec2 audio', status: audio.status, detail: audio.model_name },
      { name: 'ViT video', status: video.status, detail: video.model_name },
      { name: 'ECAPA-TDNN speaker', status: speaker.status, detail: speaker.model_name },
    ])).catch(() => setItems([]))
  }, [])
  return <div className={compact ? 'model-list compact' : 'model-list'}>{items.map(item => <div className="model-row" key={item.name}><div><strong>{item.name}</strong>{!compact && <p>{item.detail}</p>}</div><span className={item.status === 'READY' ? 'badge good' : 'badge warn'}>{t(item.status)}</span></div>)}</div>
}

function UploadCard({ accept, kind, onFile, file }: { accept: string; kind: string; onFile: (file: File) => void; file: File | null }) {
  const { t } = useLocalization()
  const dropLabel = kind === 'reference audio' ? t('Drop reference audio here')
    : kind === 'comparison audio' ? t('Drop comparison audio here')
      : t(`Drop ${kind} here`)
  const [drag, setDrag] = useState(false)
  return <label className={drag ? 'dropzone dragging' : 'dropzone'} onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={e => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) onFile(f) }}>
    <input type="file" accept={accept} onChange={e => e.target.files?.[0] && onFile(e.target.files[0])} />
    <div className="drop-icon"><Upload size={20} /></div>
    {file ? <><strong>{file.name}</strong><p>{(file.size / 1024 / 1024).toFixed(2)} MB · {t('Ready to analyze')}</p></> : <><strong>{dropLabel}</strong><p>{t('or choose a file from your device')}</p></>}
  </label>
}

function ResultPanel({ result, title = 'Analysis result' }: { result: AnyResult | null; title?: string }) {
  const { t } = useLocalization()
  if (!result) return null
  const reportedAssessment = result.assessment ?? result.risk_category ?? result.status ?? 'Result'
  const rawScore = result.actual_model_score
  const hasScore = typeof rawScore === 'number' && Number.isFinite(rawScore) &&
    rawScore >= 0 && rawScore <= 1
  const score = hasScore ? rawScore * 100 : null
  const assessment = score === null &&
    ['GENUINE', 'SUSPICIOUS_SYNTHETIC'].includes(String(reportedAssessment).toUpperCase())
    ? 'INCONCLUSIVE'
    : reportedAssessment
  const riskLabel = t(score === null ? 'Insufficient evidence'
    : result.video_quality ? 'Uncalibrated model score'
    : 'Uncalibrated synthetic-voice score')
  const humanTitle = t(assessment === 'GENUINE'
    ? 'Likely Genuine'
    : assessment === 'SUSPICIOUS_SYNTHETIC'
      ? 'Suspicious Synthetic Indicators'
      : assessment === 'INCONCLUSIVE'
        ? 'Inconclusive'
        : assessment === 'MODEL_UNAVAILABLE'
          ? 'Model Unavailable'
          : assessment === 'ANALYSIS_FAILED'
            ? 'Analysis Failed'
            : String(assessment).replaceAll('_', ' '))
  const evidenceItems: Array<{label:string;value:number;valueText?:string}> = []
  if (score !== null) evidenceItems.push({
    label: result.video_quality
      ? 'Uncalibrated model signal'
      : 'Synthetic-voice score (uncalibrated, not scam risk)',
    value: score,
    valueText: `${score.toFixed(2)}/100`,
  })
  if (typeof result.smoothed_model_score === 'number' &&
      Number.isFinite(result.smoothed_model_score) &&
      result.smoothed_model_score >= 0 && result.smoothed_model_score <= 1) {
    evidenceItems.push({
      label: 'Three-window median used for live assessment (uncalibrated)',
      value: result.smoothed_model_score * 100,
      valueText: `${(result.smoothed_model_score * 100).toFixed(2)}/100`,
    })
  }
  if (typeof result.model_confidence === 'number' && Number.isFinite(result.model_confidence)) {
    evidenceItems.push({
      label: 'Model confidence (uncalibrated maximum class score)',
      value: result.model_confidence * 100,
      valueText: `${(result.model_confidence * 100).toFixed(1)}%`,
    })
  }
  if (typeof result.similarity_score === 'number' && Number.isFinite(result.similarity_score) &&
      result.similarity_score >= -1 && result.similarity_score <= 1) {
    const normalized = (result.similarity_score + 1) * 50
    evidenceItems.push({ label: 'Normalized speaker similarity', value: normalized, valueText: result.similarity_score.toFixed(3) })
  }
  if (typeof result.consistency_score === 'number' && Number.isFinite(result.consistency_score) &&
      result.consistency_score >= 0 && result.consistency_score <= 1) {
    evidenceItems.push({ label: 'Activity consistency', value: result.consistency_score * 100, valueText: `${Math.round(result.consistency_score * 100)}%` })
  }
  if (typeof result.audio_quality?.score === 'number' && Number.isFinite(result.audio_quality.score)) {
    evidenceItems.push({ label: 'Audio quality (not a synthetic indicator)', value: result.audio_quality.score * 100, valueText: `${Math.round(result.audio_quality.score * 100)}%` })
  }
  const series = Array.isArray(result.evidence_summary?.window_scores)
    ? result.evidence_summary.window_scores.map((point: AnyResult) => ({
      time: point.start_seconds,
      score: point.score,
    }))
    : Array.isArray(result.frame_scores)
      ? result.frame_scores.filter((point: AnyResult) => typeof point.time_seconds === 'number' && typeof point.score === 'number')
        .map((point: AnyResult) => ({ time: point.time_seconds, score: point.score }))
      : []
  const modelName = result.model_name ?? 'Not reported'
  const modelVersion = result.model_version ?? 'Not reported'
  const durationMs = result.analysis_duration_ms
  const scoreChartTitle = result.frame_scores
    ? 'Actual uncalibrated scores by video time (s)'
    : 'Actual uncalibrated scores by audio window start (s)'
  return translateNode(<Card className="analysis-result-card" title={title} subtitle="Actual backend response">
    <div className="risk-gauge-card">
      <RiskGauge score={score} label={riskLabel}/>
      <div className="detection-result">
        <div className="shield"><Shield size={22}/></div>
        <div className="detection-summary"><span className={`badge ${assessment === 'GENUINE' ? 'good' : assessment === 'INCONCLUSIVE' ? 'warn' : ''}`}>{t(score === null ? 'Evidence unavailable or inconclusive' : 'Uncalibrated model result')}</span><h2>{humanTitle}</h2><p>{result.assessment_reason ?? t(assessment==='INCONCLUSIVE'?'Insufficient or mixed evidence; no authenticity conclusion is supported. Verify through a trusted out-of-band channel.':'This result is not a definitive identity or authenticity determination.')}</p></div>
      </div>
    </div>
    <p className="risk-threshold-note">{t(result.video_quality
      ? 'This scale displays an uncalibrated image-model score, not validated video risk or a probability. The overall assessment remains inconclusive.'
      : 'The gauge displays the raw, uncalibrated AIVoice-class score on a 0–100 scale. It is not a risk or scam probability; the assessment follows the backend evidence decision.')}</p>
    <div className="result-meta">
      <span><strong>{t('Model')}</strong>{String(modelName)} · {String(modelVersion)}</span>
      {durationMs !== undefined && Number.isFinite(Number(durationMs)) && <span><strong>{t('Analysis duration')}</strong>{Number(durationMs).toFixed(1)} ms</span>}
      {result.inference_latency_ms !== undefined && Number.isFinite(Number(result.inference_latency_ms)) && <span><strong>{t('Inference latency')}</strong>{Number(result.inference_latency_ms).toFixed(1)} ms</span>}
      {result.video_quality && <span><strong>{t('Video evidence')}</strong>{result.video_quality.usable_frame_count ?? 0}/{result.video_quality.analyzed_frame_count ?? 0} {t('usable sampled frames')}</span>}
      {result.face_detection && <span><strong>{t('Face coverage')}</strong>{typeof result.face_detection.face_detection_coverage === 'number' ? `${Math.round(result.face_detection.face_detection_coverage * 100)}%` : t('Not reported')}</span>}
      {result.evidence_summary?.window_count !== undefined && <span><strong>{t('Audio windows')}</strong>{result.evidence_summary.window_count} {t('analyzed')}</span>}
      {result.evidence_summary?.live_smoothing_window_count !== undefined && <span><strong>{t('Live smoothing evidence')}</strong>{result.evidence_summary.live_smoothing_window_count}/{result.evidence_summary.live_smoothing_window_required ?? 3} {t('consecutive windows')}</span>}
    </div>
    <RiskBreakdown items={evidenceItems}/>
    {series.length > 0 && <div className="result-graph"><h4>{t(scoreChartTitle)}</h4><div className="result-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={series}><CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/><XAxis dataKey="time" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/><YAxis domain={[0,1]} tick={{fill:'var(--muted)',fontSize:10}}/><Tooltip formatter={(value) => [Number(value).toFixed(3), t('Uncalibrated score')]}/><Line type="monotone" dataKey="score" stroke="var(--primary)" dot={{r:2}} activeDot={{r:4}}/></LineChart></ResponsiveContainer></div></div>}
    {result.recommended_verification_action && <p className="notice">{result.recommended_verification_action}</p>}
    {result.evidence_summary?.suspicious_segments?.length > 0 && <div><h4>Suspicious segments</h4>{result.evidence_summary.suspicious_segments.map((segment: AnyResult, i: number) => <div className="segment" key={i}><span>{segment.start_seconds}s–{segment.end_seconds}s</span><strong>{segment.uncalibrated_score}</strong></div>)}</div>}
    {result.suspicious_frames?.length > 0 && <div><h4>High-score sampled frames (experimental)</h4>{result.suspicious_frames.map((frame: AnyResult) => <div className="segment" key={frame.frame_index}><span>Frame {frame.frame_index}{typeof frame.time_seconds === 'number' ? ` · ${frame.time_seconds.toFixed(2)}s` : ''}</span><strong>{frame.uncalibrated_score}</strong></div>)}</div>}
    {result.model_limitations && <details className="limitations"><summary>Model limitations and validation status</summary>{result.model_limitations.map((item: string) => <p key={item}>· {item}</p>)}</details>}
    {result.evidence_summary?.suspicious_segments?.length > 0 && <div className="result-graph"><h4>Suspicious timeline</h4><div className="segment-track">{result.evidence_summary.suspicious_segments.map((segment:AnyResult,i:number)=><div className="segment-marker" key={i} title={`${segment.start_seconds}s-${segment.end_seconds}s`} style={{left:`${Math.min(95,(segment.start_seconds/Math.max(segment.end_seconds,1))*100)}%`}}/> )}</div></div>}
  </Card>, t)
}

function AudioPage() {
  const workspace = useWorkspace()
  const file = workspace.audioFile
  const [loading, setLoading] = useState(false)
  const [progress, setProgress] = useState('')
  const result = workspace.audioResult
  const [error, setError] = useState('')
  const [duration, setDuration] = useState<number | null>(null)
  const [saveOriginal,setSaveOriginal]=useState(false)
  useEffect(()=>{api.get('/privacy/status').then(p=>setSaveOriginal(!!p.retain_media)).catch(()=>{})},[])
  function selectFile(next: File) {
    workspace.setAudioFile(next)
    workspace.setAudioResult(null)
    setError('')
    setDuration(null)
  }
  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    const audio = new Audio(url)
    audio.onloadedmetadata = () => setDuration(Number.isFinite(audio.duration) ? audio.duration : null)
    return () => URL.revokeObjectURL(url)
  }, [file])
  async function analyze() {
    if (!file) return
    setLoading(true); setError(''); setProgress('Uploading audio…')
    try {
      await workspace.startAudio(saveOriginal)
      setProgress('Background analysis complete')
    } catch (e) {
      const code = (e as {code?: string}).code
      const message = e instanceof Error ? e.message : 'Audio analysis failed'
      setError(code ? `${code}: ${message}` : message)
    }
    finally { setLoading(false) }
  }
  return <Page title="Audio deepfake detection" subtitle="Upload authorized speech for local analysis" action={result && <button className="button" onClick={() => downloadJson(`deepguard-${file?.name}.json`, result)}>Download JSON</button>}>
    <div className="two-column"><Card title="Source audio" subtitle="WAV, MP3, M4A, AAC, FLAC, OGG, OPUS, WEBM or AIFF"><UploadCard accept=".wav,.mp3,.m4a,.aac,.flac,.ogg,.opus,.webm,.aiff,.aif,.amr,audio/*" kind="audio" file={file} onFile={selectFile}/>{file && <><audio controls src={URL.createObjectURL(file)} /><p className="file-meta">{file.name} · {(file.size / 1024 / 1024).toFixed(2)} MB{duration ? ` · ${duration.toFixed(1)} seconds` : ''}</p></>}<label className="checkbox"><input type="checkbox" checked={saveOriginal} onChange={e=>setSaveOriginal(e.target.checked)} /> Save this original audio locally separately</label><button className="button primary wide" disabled={!file || loading} onClick={analyze}>{loading ? progress || 'Analyzing…' : 'Run audio analysis'}</button>{error && <p className="error">{error}</p>}<button className="button danger wide" onClick={workspace.clearAudio}>Clear audio workspace</button></Card>{loading ? <Card><div className="skeleton" /><div className="skeleton short" /></Card> : <ResultPanel result={result}/>}</div>
  </Page>
}

function VideoFrameThumbnail({
  source,
  timestamp,
}: {
  source: string
  timestamp: number
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  useEffect(() => {
    const canvas = canvasRef.current
    const context = canvas?.getContext('2d')
    if (!canvas || !context) return
    const frame = document.createElement('video')
    frame.muted = true
    frame.preload = 'metadata'
    frame.playsInline = true
    frame.src = source
    let disposed = false
    const seek = () => {
      if (!Number.isFinite(frame.duration) || frame.duration <= 0) return
      frame.addEventListener('seeked', draw, { once: true })
      frame.currentTime = Math.min(timestamp, Math.max(0, frame.duration - 0.01))
    }
    const draw = () => {
      if (disposed || !canvas || !context || !frame.videoWidth || !frame.videoHeight) return
      const scale = Math.min(1, 240 / frame.videoWidth)
      canvas.width = Math.max(1, Math.round(frame.videoWidth * scale))
      canvas.height = Math.max(1, Math.round(frame.videoHeight * scale))
      context.drawImage(frame, 0, 0, canvas.width, canvas.height)
    }
    frame.addEventListener('loadedmetadata', seek, { once: true })
    return () => {
      disposed = true
      frame.removeEventListener('loadedmetadata', seek)
      frame.removeEventListener('seeked', draw)
      frame.pause()
      frame.removeAttribute('src')
      frame.load()
    }
  }, [source, timestamp])
  return <canvas ref={canvasRef} className="video-frame-thumbnail" role="img" aria-label={`Actual video frame at ${timestamp.toFixed(2)} seconds`} />
}

function VideoEvidenceCharts({
  result,
  videoUrl,
  onSeek,
  onAttribution,
}: {
  result: AnyResult
  videoUrl: string
  onSeek: (timeSeconds: number) => unknown
  onAttribution: (timeSeconds: number) => void
}) {
  const { t } = useLocalization()
  const quality = result.video_quality ?? {}
  const frames = (Array.isArray(result.frame_scores) ? result.frame_scores : [])
    .map((point: AnyResult) => ({
      ...point,
      quality_value: point.quality?.laplacian_variance ?? null,
    }))
  const classifications = ['GENUINE', 'SUSPICIOUS_SYNTHETIC', 'INCONCLUSIVE']
  const distribution = classifications.map(value => ({
    label: value === 'GENUINE' ? 'Genuine score band'
      : value === 'SUSPICIOUS_SYNTHETIC' ? 'High fake score'
        : 'Inconclusive score',
    count: frames.filter((frame: AnyResult) =>
      frame.provisional_model_classification === value
    ).length,
  }))
  const measuredFrames = frames.filter((frame: AnyResult) =>
    typeof frame.time_seconds === 'number'
  )
  const fps = typeof quality.fps === 'number' ? `${quality.fps.toFixed(2)} fps` : 'Not reported'
  const duration = typeof quality.duration_seconds === 'number'
    ? `${quality.duration_seconds.toFixed(2)} s`
    : 'Not reported'
  const faceCoverage = typeof result.face_detection?.face_detection_coverage === 'number'
    ? `${(result.face_detection.face_detection_coverage * 100).toFixed(1)}%`
    : 'Not available'
  const galleryFrames = [...(result.suspicious_frames ?? [])]
    .filter((frame: AnyResult) => typeof frame.time_seconds === 'number')
    .sort((left: AnyResult, right: AnyResult) =>
      Number(right.uncalibrated_score) - Number(left.uncalibrated_score)
    )
    .slice(0, 6)

  return translateNode(<Card title="Frame Analysis evidence" subtitle="Measured sampled-frame outputs; model scores are uncalibrated">
    <div className="video-evidence-summary">
      <span><strong>Frames</strong>{quality.total_frame_count ?? 'Not reported'} total</span>
      <span><strong>Sampling</strong>{quality.sampled_frame_count ?? 0} sampled / {quality.sampling_method ?? 'unknown'}</span>
      <span><strong>Usable</strong>{quality.usable_frame_count ?? 0}</span>
      <span><strong>Rejected</strong>{quality.rejected_frame_count ?? 0}</span>
      <span><strong>Inconclusive</strong>{quality.inconclusive_frame_count ?? 0}</span>
      <span><strong>Duration</strong>{duration}</span>
      <span><strong>Resolution</strong>{quality.resolution ?? 'Not reported'}</span>
      <span><strong>Frame rate</strong>{fps}</span>
      <span><strong>Face coverage</strong>{faceCoverage}</span>
      <span><strong>Decoder</strong>{quality.decode_incomplete ? 'Incomplete decode' : 'No decode error reported'}</span>
      <span><strong>Codec</strong>{quality.codec_fourcc ?? 'Not reported'}</span>
      <span><strong>Compression quality</strong>{quality.compression_quality ?? 'Not measured'}</span>
    </div>
    <div className="video-evidence-charts">
      <div className="result-graph">
        <h4>Uncalibrated Fake-class score by original timestamp (s)</h4>
        <div className="result-chart"><ResponsiveContainer width="100%" height="100%">
          <LineChart data={measuredFrames}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
            <XAxis dataKey="time_seconds" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/>
            <YAxis domain={[0,1]} tick={{fill:'var(--muted)',fontSize:10}}/>
            <Tooltip formatter={(value) => [Number(value).toFixed(3), t('Uncalibrated score')]}/>
            <Line type="linear" dataKey="score" stroke="var(--primary)" connectNulls={false} dot={{r:3}}/>
          </LineChart>
        </ResponsiveContainer></div>
      </div>
      <div className="result-graph">
        <h4>Maximum softmax output (uncalibrated)</h4>
        <div className="result-chart"><ResponsiveContainer width="100%" height="100%">
          <LineChart data={measuredFrames}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
            <XAxis dataKey="time_seconds" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/>
            <YAxis domain={[0,1]} tick={{fill:'var(--muted)',fontSize:10}}/>
            <Tooltip formatter={(value) => [Number(value).toFixed(3), t('Uncalibrated softmax')]}/>
            <Line type="linear" dataKey="model_confidence_uncalibrated" stroke="#38bdf8" connectNulls={false} dot={{r:3}}/>
          </LineChart>
        </ResponsiveContainer></div>
      </div>
      <div className="result-graph">
        <h4>Sampled-frame blur measurement (Laplacian variance)</h4>
        <div className="result-chart"><ResponsiveContainer width="100%" height="100%">
          <LineChart data={measuredFrames}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
            <XAxis dataKey="time_seconds" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/>
            <YAxis tick={{fill:'var(--muted)',fontSize:10}}/>
            <Tooltip formatter={(value) => [Number(value).toFixed(2), t('Laplacian variance')]}/>
            <Line type="linear" dataKey="quality_value" stroke="#f59e0b" connectNulls={false} dot={{r:3}}/>
          </LineChart>
        </ResponsiveContainer></div>
      </div>
      <div className="result-graph">
        <h4>Provisional model score-band distribution</h4>
        <div className="result-chart"><ResponsiveContainer width="100%" height="100%">
          <BarChart data={distribution}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
            <XAxis dataKey="label" tick={{fill:'var(--muted)',fontSize:9}}/>
            <YAxis allowDecimals={false} tick={{fill:'var(--muted)',fontSize:10}}/>
            <Tooltip/>
            <Bar dataKey="count" fill="var(--primary)"/>
          </BarChart>
        </ResponsiveContainer></div>
      </div>
      <div className="result-graph">
        <h4>Face localization coverage by timestamp</h4>
        <div className="result-chart"><ResponsiveContainer width="100%" height="100%">
          <AreaChart data={measuredFrames}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
            <XAxis dataKey="time_seconds" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/>
            <YAxis domain={[0,1]} ticks={[0,1]} tick={{fill:'var(--muted)',fontSize:10}}/>
            <Tooltip formatter={(value) => [value ? t('Face detected') : t('No face detected'), t('Localization')]}/>
            <Area type="stepAfter" dataKey="face_available" stroke="#34d399" fill="#34d399" fillOpacity={0.2}/>
          </AreaChart>
        </ResponsiveContainer></div>
      </div>
      <div className="result-graph">
        <h4>Model inference latency per sampled frame (ms)</h4>
        <div className="result-chart"><ResponsiveContainer width="100%" height="100%">
          <BarChart data={measuredFrames}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
            <XAxis dataKey="time_seconds" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/>
            <YAxis tick={{fill:'var(--muted)',fontSize:10}}/>
            <Tooltip formatter={(value) => [`${Number(value).toFixed(2)} ms`, t('Inference latency')]}/>
            <Bar dataKey="inference_latency_ms" fill="#a78bfa"/>
          </BarChart>
        </ResponsiveContainer></div>
      </div>
    </div>
    {galleryFrames.length > 0 && <div className="video-frame-list">
      <h4>Highest-scoring sampled frames (provisional model outputs)</h4>
      {galleryFrames.map((frame: AnyResult) => <div className="video-frame-row" key={frame.frame_index}>
        <VideoFrameThumbnail source={videoUrl} timestamp={frame.time_seconds}/>
        <div className="video-frame-details">
          <strong>Frame {frame.frame_index} · {frame.time_seconds.toFixed(2)} s</strong>
          <span>Uncalibrated score {Number(frame.uncalibrated_score).toFixed(3)} · {frame.face_count} localized face(s)</span>
          <div className="button-row">
            <button className="button" onClick={() => onSeek(frame.time_seconds)}>Seek to frame</button>
            <button className="button" onClick={() => onAttribution(frame.time_seconds)}>Generate attribution</button>
          </div>
        </div>
      </div>)}
    </div>}
    <p className="notice">The local model is not independently validated as a video detector. Frame scores and quality measurements are evidence summaries, not proof of manipulation.</p>
  </Card>, t)
}

function VideoPage() {
  const workspace = useWorkspace()
  const file = workspace.videoFile
  const result = workspace.videoResult
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const [videoUrl, setVideoUrl] = useState('')
  const attribution = workspace.videoAttribution
  const [attributionMode, setAttributionMode] = useState<'original' | 'heatmap' | 'overlay'>('overlay')
  const [attributionOpacity, setAttributionOpacity] = useState(0.75)
  const [attributionExpanded, setAttributionExpanded] = useState(false)
  const [attributionError, setAttributionError] = useState('')
  const [seekStatus, setSeekStatus] = useState('')
  const [selectedTimestamp, setSelectedTimestamp] = useState<number | null>(null)
  const [saveOriginal,setSaveOriginal]=useState(false)
  useEffect(()=>{api.get('/privacy/status').then(p=>setSaveOriginal(!!p.retain_media)).catch(()=>{})},[])
  useEffect(() => {
    if (!file) {
      setVideoUrl('')
      return
    }
    const url = URL.createObjectURL(file)
    setVideoUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [analysisDepth, setAnalysisDepth] = useState('standard')
  function selectVideo(next: File) {
    workspace.setVideoFile(next)
    workspace.setVideoResult(null)
    workspace.setVideoAttribution(null)
    setAttributionError('')
    setError('')
    setSeekStatus('')
    setSelectedTimestamp(null)
  }
  async function analyze() {
    if (!file) return
    setLoading(true); setError('')
    try {
      const job = await workspace.startVideo(saveOriginal, analysisDepth)
      if (job.result) recordHistory('video', file.name, job.result)
    } catch (e) { setError(e instanceof Error ? e.message : 'Video analysis failed') }
    finally { setLoading(false) }
  }
  async function seekTo(timeSeconds: number): Promise<number | null> {
    const video = videoRef.current
    if (!video || !Number.isFinite(timeSeconds) || timeSeconds < 0) {
      setSeekStatus('Select a video and a valid frame timestamp before seeking.')
      return null
    }
    try {
      if (video.readyState < HTMLMediaElement.HAVE_METADATA) {
        setSeekStatus('Loading video metadata before seeking…')
        await new Promise<void>((resolve, reject) => {
          const cleanup = () => {
            window.clearTimeout(timer)
            video.removeEventListener('loadedmetadata', onLoaded)
            video.removeEventListener('error', onError)
          }
          const onLoaded = () => {
            cleanup()
            resolve()
          }
          const onError = () => {
            cleanup()
            reject(new Error('The video metadata could not be loaded.'))
          }
          const timer = window.setTimeout(() => {
            cleanup()
            reject(new Error('Timed out while loading video metadata.'))
          }, 10000)
          video.addEventListener('loadedmetadata', onLoaded, { once: true })
          video.addEventListener('error', onError, { once: true })
        })
      }
      if (!Number.isFinite(video.duration) || video.duration <= 0) {
        throw new Error('The video duration is unavailable.')
      }
      if (timeSeconds >= video.duration) {
        throw new Error('The selected frame timestamp is outside the video duration.')
      }
      const target = Math.min(timeSeconds, Math.max(0, video.duration - 0.01))
      if (video.seeking || Math.abs(video.currentTime - target) > 0.02) {
        await new Promise<void>((resolve, reject) => {
          const cleanup = () => {
            window.clearTimeout(timer)
            video.removeEventListener('seeked', onSeeked)
            video.removeEventListener('error', onError)
          }
          const onSeeked = () => {
            cleanup()
            resolve()
          }
          const onError = () => {
            cleanup()
            reject(new Error('The video could not seek to this frame.'))
          }
          const timer = window.setTimeout(() => {
            cleanup()
            reject(new Error('Timed out while seeking to the selected frame.'))
          }, 10000)
          video.addEventListener('seeked', onSeeked, { once: true })
          video.addEventListener('error', onError, { once: true })
          try {
            video.currentTime = target
          } catch (error) {
            cleanup()
            reject(error)
          }
        })
      }
      setSelectedTimestamp(target)
      setSeekStatus(`Video positioned at ${target.toFixed(2)} seconds.`)
      return target
    } catch (error) {
      setSeekStatus(error instanceof Error ? error.message : 'Could not seek to the selected frame.')
      return null
    }
  }
  async function generateAttribution(timeSeconds: number) {
    if (!file || !Number.isFinite(timeSeconds) || timeSeconds < 0) return
    setAttributionError('')
    workspace.setVideoAttribution(null)
    const seekedTimestamp = await seekTo(timeSeconds)
    if (seekedTimestamp === null) return
    try {
      const response = await api.upload('/video/attribution', file, {
        timestamp_seconds: String(seekedTimestamp),
      })
      workspace.setVideoAttribution(response)
      setAttributionMode('overlay')
    } catch (e) {
      setAttributionError(e instanceof Error ? e.message : 'Attribution generation failed')
    }
  }
  function clearVideoWorkspace() {
    workspace.clearVideo()
    setAttributionError('')
    setSeekStatus('')
    setSelectedTimestamp(null)
  }
  return <Page title="Video deepfake detection" subtitle="Experimental face-crop scoring; overall assessment remains inconclusive pending independent validation" action={result && <button className="button" onClick={() => downloadJson('deepguard-video.json', result)}>Download JSON</button>}>
    <div className="two-column"><Card title="Source video" subtitle="Authorized MP4 or supported video">
      <UploadCard accept="video/*" kind="video" file={file} onFile={selectVideo}/>
      {videoUrl && <video ref={videoRef} className="video-source-player" controls src={videoUrl} />}
      {selectedTimestamp !== null && <p className="notice">Selected frame: {selectedTimestamp.toFixed(2)} s</p>}
      {seekStatus && <p className={seekStatus.startsWith('Video positioned') ? 'notice' : 'error'} role="status">{seekStatus}</p>}
      <label className="field">Sampling depth<select value={analysisDepth} onChange={e=>setAnalysisDepth(e.target.value)}>
        <option value="quick">Quick · up to 6 sampled frames</option>
        <option value="standard">Standard · up to 12 sampled frames</option>
        <option value="detailed">Detailed · up to 24 sampled frames</option>
      </select></label>
      <label className="checkbox"><input type="checkbox" checked={saveOriginal} onChange={e=>setSaveOriginal(e.target.checked)} /> Save this original video locally separately</label>
      <button className="button primary wide" disabled={!file || loading} onClick={analyze}>{loading ? 'Analyzing sampled frames…' : 'Analyze video'}</button>
      {error && <p className="error">{error}</p>}
      <button className="button danger wide" onClick={clearVideoWorkspace}>Clear video workspace</button>
    </Card>{loading ? <Card><div className="skeleton"/><div className="skeleton short"/></Card> : <ResultPanel result={result} title="Frame analysis"/>}</div>
    {result && <VideoEvidenceCharts result={result} videoUrl={videoUrl} onSeek={seekTo} onAttribution={generateAttribution}/>}
    {attributionError && <p className="error">{attributionError}</p>}
    {attribution?.heatmap_png && <Card title="Frame attribution" subtitle={`Timestamp ${Number(attribution.timestamp_seconds).toFixed(2)} s · ${attribution.method}`}>
      <div className="button-row" role="group" aria-label="Attribution view">
        <button className={`button${attributionMode === 'original' ? ' primary' : ''}`} onClick={() => setAttributionMode('original')}>Original</button>
        <button className={`button${attributionMode === 'heatmap' ? ' primary' : ''}`} onClick={() => setAttributionMode('heatmap')}>Heatmap</button>
        <button className={`button${attributionMode === 'overlay' ? ' primary' : ''}`} onClick={() => setAttributionMode('overlay')}>Overlay</button>
        <button className="button" onClick={() => setAttributionExpanded(value => !value)}>{attributionExpanded ? 'Collapse' : 'Expand'}</button>
        {attribution.overlay_png && <button className="button" onClick={() => downloadDataUrl('deepguard-frame-attribution.png', attribution.overlay_png)}>Download overlay PNG</button>}
      </div>
      {attributionMode === 'heatmap' && <label className="field">Heatmap opacity
        <input type="range" min="0" max="1" step="0.05" value={attributionOpacity} onChange={event => setAttributionOpacity(Number(event.target.value))}/>
      </label>}
      <div className="attribution-stage" style={{ maxHeight: attributionExpanded ? '80vh' : '480px' }}>
        {attributionMode === 'original'
          ? <img className="video-attribution-image" src={attribution.original_frame_png ?? attribution.overlay_png ?? attribution.heatmap_png} alt="Original video frame"/>
          : attributionMode === 'overlay'
            ? <img className="video-attribution-image" src={attribution.overlay_png ?? attribution.heatmap_png} alt="Gradient attribution overlay on the detected face"/>
            : <div className="attribution-heatmap">
              <img className="video-attribution-image" src={attribution.original_frame_png ?? attribution.overlay_png} alt="Original video frame beneath the heatmap"/>
              <img className="video-attribution-image attribution-heatmap-layer" style={{ opacity: attributionOpacity }} src={attribution.heatmap_png} alt="Gradient heatmap over the detected face"/>
            </div>}
      </div>
      <p className="notice">This gradient attribution is model-derived but is not proof or a precise localization of manipulation. It remains in application memory only and is not retained.</p>
    </Card>}
  </Page>
}

function SpeakerPage() {
  const [subject, setSubject] = useState('')
  const [consent, setConsent] = useState(false)
  const [reference, setReference] = useState<File|null>(null)
  const [comparison, setComparison] = useState<File|null>(null)
  const [result, setResult] = useState<AnyResult|null>(null)
  const [error, setError] = useState('')
  async function enroll() {
    if (!reference || !subject) return
    setError('')
    try {
      const form = new FormData(); form.append('subject_id', subject); form.append('consent', String(consent)); form.append('file', reference)
      setResult(await api.post('/speaker/enroll', form))
    } catch (e) { setError(e instanceof Error ? e.message : 'Enrollment failed') }
  }
  async function verify() {
    if (!comparison || !subject) return
    setError('')
    try {
      const form = new FormData(); form.append('subject_id', subject); form.append('file', comparison)
      const response = await api.post('/speaker/verify', form); setResult(response); recordHistory('speaker', subject, response)
    } catch (e) { setError(e instanceof Error ? e.message : 'Verification failed') }
  }
  async function remove() {
    if (!subject) return
    setResult(await api.delete(`/speaker/reference/${encodeURIComponent(subject)}`))
  }
  return <Page title="Speaker consistency" subtitle="Consent-based ECAPA-TDNN similarity screening">
    <div className="two-column"><Card title="Reference voice" subtitle="Similarity is not identity verification"><label className="field">Subject label<input value={subject} onChange={e=>setSubject(e.target.value)} placeholder="e.g. authorized-participant-01"/></label><UploadCard accept="audio/*" kind="reference audio" file={reference} onFile={setReference}/><label className="checkbox"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)} /> I have explicit consent to create this reference.</label><div className="button-row"><button className="button primary" disabled={!consent} onClick={enroll}>Enroll reference</button><button className="button danger" onClick={remove}>Delete reference</button></div></Card><Card title="Comparison" subtitle="Compare against the consented reference"><UploadCard accept="audio/*" kind="comparison audio" file={comparison} onFile={setComparison}/><button className="button primary wide" disabled={!comparison} onClick={verify}>Verify consistency</button>{error && <p className="error">{error}</p>}<ResultPanel result={result}/></Card></div>
  </Page>
}

function TranscriptionPage() {
  const workspace = useWorkspace()
  const file = workspace.transcriptionFile
  const result = workspace.transcriptionResult
  const [loading, setLoading] = useState(false)
  const [retainTranscript, setRetainTranscript] = useState(false)
  const [error, setError] = useState('')
  async function transcribe() {
    if (!file) return
    setLoading(true)
    setError('')
    try {
      await workspace.startTranscription(retainTranscript)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Transcription failed')
    } finally {
      setLoading(false)
    }
  }
  return <Page title="Live transcription" subtitle="Local faster-whisper multilingual transcription">
    <div className="two-column">
      <Card title="Authorized audio" subtitle="English, Hindi or Telugu where supported">
        <UploadCard accept=".wav,.mp3,.m4a,.aac,.flac,.ogg,.opus,.webm,.aiff,audio/*" kind="audio" file={file} onFile={workspace.setTranscriptionFile}/>
        <label className="checkbox">
          <input type="checkbox" checked={retainTranscript} onChange={event => setRetainTranscript(event.target.checked)}/>
          Save this transcript in Analysis History (off by default)
        </label>
        <button className="button primary wide" disabled={!file || loading} onClick={transcribe}>
          {loading ? 'Transcribing…' : 'Transcribe locally'}
        </button>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button danger wide" onClick={workspace.clearTranscription}>Clear transcription workspace</button>
      </Card>
      {result ? <Card title="Transcript result">
        <p className="notice">Detected language: {result.detected_language ?? 'Not detected'} · {result.status}</p>
        {result.full_text ? <p>{result.full_text}</p> : <p>No transcript segments were produced.</p>}
        <div>{result.segments?.map((segment: AnyResult, index: number) => (
          <div className="segment" key={index}>
            <span>{segment.start_seconds}s–{segment.end_seconds}s</span><strong>{segment.text}</strong>
          </div>
        ))}</div>
      </Card> : <Card><div className="empty-state"><Captions size={24}/><p>Upload authorized audio to produce local transcripts.</p></div></Card>}
    </div>
  </Page>
}

function LipSyncPage() {
  const [video, setVideo] = useState<File|null>(null)
  const [audio, setAudio] = useState<File|null>(null)
  const [result, setResult] = useState<AnyResult|null>(null)
  const [error, setError] = useState('')
  const [diagnostic, setDiagnostic] = useState('')
  const [loading, setLoading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<number|null>(null)
  const [clientDuration, setClientDuration] = useState<number|null>(null)
  const [playbackSeconds, setPlaybackSeconds] = useState(0)
  const [previewDimensions, setPreviewDimensions] = useState<{width: number; height: number} | null>(null)
  const [modelReadiness, setModelReadiness] = useState<AnyResult|null>(null)
  const videoRef = useRef<HTMLVideoElement|null>(null)
  const videoUrl = useMemo(() => video ? URL.createObjectURL(video) : '', [video])
  const audioUrl = useMemo(() => audio ? URL.createObjectURL(audio) : '', [audio])
  useEffect(() => () => {
    if (videoUrl) URL.revokeObjectURL(videoUrl)
  }, [videoUrl])
  useEffect(() => () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl)
  }, [audioUrl])
  useEffect(() => {
    let active = true
    api.get('/lipsync/readiness')
      .then(response => {
        if (active) setModelReadiness(response)
      })
      .catch(error => {
        if (active) {
          setModelReadiness({
            status: 'READINESS_UNAVAILABLE',
            reason: error instanceof Error ? error.message : 'Could not check SyncNet readiness.',
          })
        }
      })
    return () => { active = false }
  }, [])

  const { t } = useLocalization()
  function chooseVideo(file: File) {
    setVideo(file)
    setResult(null)
    setPreviewDimensions(null)
    setError('')
    setDiagnostic('')
  }

  async function analyze() {
    if (!video) return
    setLoading(true)
    setError('')
    setDiagnostic('')
    setResult(null)
    setClientDuration(null)
    setUploadProgress(0)
    const started = performance.now()
    const form = new FormData()
    form.append('video', video)
    if (audio) form.append('audio', audio)
    try {
      const response = await api.postFormWithProgress<AnyResult>(
        '/analyze/lipsync',
        form,
        setUploadProgress,
      )
      setResult(response)
      setClientDuration(performance.now() - started)
      recordHistory('lipsync', video.name, response)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Lip-sync analysis failed')
      if (e instanceof Error && e.message.includes('Could not reach the local backend')) {
        try {
          await api.get('/health')
          setDiagnostic(`The backend health check succeeded at ${API_BASE}, but the analysis request did not complete. Inspect the failed POST in Network and the backend logs before retrying.`)
        } catch {
          setDiagnostic(`The backend health check also failed at ${API_BASE}. Confirm the local API process, address and CORS origin.`)
        }
      }
    } finally {
      setLoading(false)
    }
  }
  const timeline = Array.isArray(result?.synchronization_timeline)
    ? result.synchronization_timeline
    : []
  const waveform = Array.isArray(result?.audio_waveform) ? result.audio_waveform : []
  const offset = result?.experimental_audio_video_offset_ms
  const syncnet = result?.syncnet_model
  const syncnetTracks = Array.isArray(syncnet?.tracks) ? syncnet.tracks : []
  const faceDiagnostics = syncnet?.face_tracking_diagnostics
  const faceDetections = Array.isArray(faceDiagnostics?.face_detections)
    ? faceDiagnostics.face_detections as AnyResult[]
    : []
  const detectionFrameRate = Number(faceDiagnostics?.frame_rate)
  const detectionFrame = detectionFrameRate > 0
    ? Math.round(playbackSeconds * detectionFrameRate)
    : -1
  const detectionsAtPlayback = faceDetections.filter(
    (detection: AnyResult) => detection.frame === detectionFrame,
  )
  const detectionFrameWidth = Number(faceDiagnostics?.frame_width_px)
  const detectionFrameHeight = Number(faceDiagnostics?.frame_height_px)
  const previewMatchesDetectionFrames = previewDimensions !== null
    && previewDimensions.width === detectionFrameWidth
    && previewDimensions.height === detectionFrameHeight

  return translateNode(<Page title="Lip-sync analysis" subtitle="SyncNet research alignment measurements; no validated manipulation detector is available">
    <div className="two-column">
      <Card title="Media inputs" subtitle="Files are processed locally and are not retained as media">
        <UploadCard
          accept="video/mp4,video/quicktime,video/x-matroska,video/webm,video/x-msvideo,.mp4,.mov,.mkv,.webm,.avi"
          kind="video"
          file={video}
          onFile={chooseVideo}
        />
        <UploadCard accept="audio/*" kind="optional audio" file={audio} onFile={file => {
          setAudio(file)
          setResult(null)
        }}/>
        {modelReadiness && <p className="notice" role="status">
          {t('SyncNet readiness')}: {t(String(modelReadiness.status))}
          {modelReadiness.reason ? ` · ${t(String(modelReadiness.reason))}` : ''}
        </p>}
        {videoUrl && <div
          className="lipsync-video-preview"
          style={previewDimensions
            ? {aspectRatio: `${previewDimensions.width} / ${previewDimensions.height}`}
            : undefined}
        >
          <video
            ref={videoRef}
            className="lipsync-preview"
            src={videoUrl}
            controls
            preload="metadata"
            onLoadedMetadata={event => setPreviewDimensions({
              width: event.currentTarget.videoWidth,
              height: event.currentTarget.videoHeight,
            })}
            onTimeUpdate={event => setPlaybackSeconds(event.currentTarget.currentTime)}
            aria-label="Selected video preview"
          />
          {previewMatchesDetectionFrames && detectionsAtPlayback.length > 0 && <svg
            className="lipsync-face-overlay"
            viewBox={`0 0 ${detectionFrameWidth} ${detectionFrameHeight}`}
            preserveAspectRatio="xMidYMid meet"
            aria-label={t('S3FD face detections at current frame')}
            role="img"
          >
            {detectionsAtPlayback.map((detection: AnyResult, index: number) => {
              const [x1, y1, x2, y2] = detection.bbox as number[]
              return <rect
                key={`${detection.frame}-${index}`}
                x={x1}
                y={y1}
                width={x2 - x1}
                height={y2 - y1}
                fill="none"
                stroke="#2563eb"
                strokeWidth={Math.max(3, detectionFrameWidth / 500)}
              >
                <title>{`S3FD ${Number(detection.conf).toFixed(3)}`}</title>
              </rect>
            })}
          </svg>}
        </div>}
        {previewMatchesDetectionFrames && detectionsAtPlayback.length > 0 && <small>
          {t('S3FD detections at current frame')}: {detectionsAtPlayback.length}
        </small>}
        {video && <small className="lipsync-playback-time">{t('Preview position')}: {playbackSeconds.toFixed(2)} {t('seconds')}</small>}
        {audioUrl && <audio src={audioUrl} controls aria-label="Selected audio preview"/>}
        {loading && <div className="lipsync-progress" role="status" aria-live="polite">
          <strong>{uploadProgress !== null && uploadProgress < 100
            ? `${t('Uploading media')} · ${uploadProgress}%`
            : 'Media uploaded · running local CPU alignment analysis'}</strong>
          <progress max={100} value={uploadProgress !== null && uploadProgress < 100 ? uploadProgress : undefined}/>
          <small>{t('SyncNet can process up to 10 seconds per request; CPU analysis may take longer than upload.')}</small>
        </div>}
        <button className="button primary wide" disabled={!video || loading} onClick={() => void analyze()}>
          {loading ? 'Uploading and analyzing…' : 'Analyze lip-sync evidence'}
        </button>
        {error && <div className="lipsync-error">
          <p className="error" role="alert">{t(error)}</p>
          {diagnostic && <p className="notice">{t(diagnostic)}</p>}
          <button className="button" disabled={loading} onClick={() => void analyze()}>{t('Retry analysis')}</button>
        </div>}
      </Card>
      {result ? <div className="lipsync-results">
        <Card title="Assessment" subtitle="No authenticity conclusion is made by this experimental measurement">
          <div className="lipsync-summary">
            <div><strong>{t(result.assessment ?? 'INCONCLUSIVE')}</strong><span>Assessment</span></div>
            <div><strong>{offset == null ? '—' : `${Number(offset).toFixed(0)} ms`}</strong><span>Experimental offset estimate</span></div>
            <div><strong>{result.experimental_alignment_correlation == null
              ? '—'
              : Number(result.experimental_alignment_correlation).toFixed(3)}</strong><span>Unvalidated correlation</span></div>
            <div><strong>{result.analysis_duration_ms == null
              ? '—'
              : `${Number(result.analysis_duration_ms).toFixed(1)} ms`}</strong><span>Backend processing</span></div>
          </div>
          <p className="notice">
            {result.offset_measurement_status === 'EXPERIMENTAL_ESTIMATE_NOT_VALIDATED'
              ? <>{t('Experimental estimate only; audio source')}: {t(String(result.audio_source))}. {t('It is not a validated synchronization score.')}</>
              : <>{t('Insufficient evidence for an offset estimate. Audio track')}: {t(String(result.audio_track_status))}.</>}
          </p>
          <div className="lipsync-summary">
            <div><strong>{t(String(result.evidence_quality?.status ?? 'LOW'))}</strong><span>Evidence quality</span></div>
            <div><strong>{result.evidence_quality?.face_coverage == null
              ? '—'
              : `${(Number(result.evidence_quality.face_coverage) * 100).toFixed(1)}%`}</strong><span>Face sample coverage</span></div>
            <div><strong>{result.evidence_quality?.face_sample_count ?? 0}</strong><span>Face samples</span></div>
            <div><strong>{t(result.audio_present ? 'Available' : 'Unavailable')}</strong><span>Audio track</span></div>
          </div>
          <p className="model-note">
            <span><strong>{t(String(result.model_name ?? 'No validated authenticity detector'))}</strong><br/>
              {t(String(result.method ?? 'Experimental audiovisual measurements'))} · {t('Analysis ID')} {result.analysis_id ?? t('not assigned')}
            </span>
          </p>
          <div className="button-row">
            <button className="button" onClick={() => downloadPdf(
              `deepguard-lipsync-${result.analysis_id ?? 'analysis'}.pdf`,
              {
                title: video?.name ?? 'Lip-sync analysis',
                type: 'lipsync',
                createdAt: result.created_at,
                result,
              },
            )}>Download PDF</button>
            <button className="button" onClick={() => downloadJson(
              `deepguard-lipsync-${result.analysis_id ?? 'analysis'}.json`,
              result,
            )}>Download JSON</button>
          </div>
        </Card>
        <Card title={t('SyncNet V2 alignment measurement')} subtitle="Raw research-model outputs only; not a deepfake or authenticity score">
          <p className="notice">
            {t('Status')}: {t(String(syncnet?.status ?? 'MODEL_UNAVAILABLE'))}
            {syncnet?.reason ? ` · ${t(String(syncnet.reason))}` : ''}
          </p>
          {syncnetTracks.length > 0
            ? <div className="table-scroll">
              <table>
                <thead><tr>
                  <th>{t('Face track')}</th>
                  <th>{t('Track duration (s)')}</th>
                  <th>{t('Offset (ms)')}</th>
                  <th>{t('Audio coverage')}</th>
                  <th>LSE-C</th>
                  <th>LSE-D</th>
                </tr></thead>
                <tbody>{syncnetTracks.map((track: AnyResult) => (
                  <tr key={track.track_index}>
                    <td>{track.track_index}</td>
                    <td>{track.duration_seconds == null ? '—' : Number(track.duration_seconds).toFixed(2)}</td>
                    <td>{Number(track.offset_ms).toFixed(1)}</td>
                    <td>{track.audio_coverage_ratio == null ? '—' : `${(Number(track.audio_coverage_ratio) * 100).toFixed(1)}%`}</td>
                    <td>{Number(track.lse_c).toFixed(3)}</td>
                    <td>{Number(track.lse_d).toFixed(3)}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            : <p className="notice">{t('No SyncNet measurement was produced.')}</p>}
          {syncnet?.measured_duration_seconds != null && <p>
            {t('Measured video coverage')}: {Number(syncnet.measured_duration_seconds).toFixed(1)} s
            ({(Number(syncnet.duration_coverage_ratio ?? 0) * 100).toFixed(0)}%).
          </p>}
          {syncnet?.audio_duration_seconds != null && syncnet?.measured_duration_seconds != null && <p>
            {t('Audio coverage of analyzed window')}: {Number(syncnet.audio_duration_seconds).toFixed(2)} / {Number(syncnet.measured_duration_seconds).toFixed(2)} s
            ({(Number(syncnet.audio_window_coverage_ratio ?? 0) * 100).toFixed(1)}%).
          </p>}
          {syncnet?.face_tracking_diagnostics && <div className="lipsync-summary">
            <div>
              <strong>{syncnet.face_tracking_diagnostics.face_detection_coverage_ratio == null
                ? '—'
                : `${(Number(syncnet.face_tracking_diagnostics.face_detection_coverage_ratio) * 100).toFixed(1)}%`}</strong>
              <span>{t('Face detection coverage')}</span>
            </div>
            <div>
              <strong>{syncnet.face_tracking_diagnostics.face_detection_frame_count ?? 0} / {syncnet.face_tracking_diagnostics.decoded_frame_count ?? 0}</strong>
              <span>{t('Detected frames')}</span>
            </div>
            <div>
              <strong>{syncnet.face_tracking_diagnostics.face_track_attempt_count ?? 0}</strong>
              <span>{t('Tracking attempts')}</span>
            </div>
            <div>
              <strong>{syncnet.face_tracking_diagnostics.face_track_lengths_frames?.length ?? 0}</strong>
              <span>{t('Accepted face tracks')}</span>
            </div>
            <div>
              <strong>{syncnet.face_tracking_diagnostics.scene_count ?? 0}</strong>
              <span>{t('Detected scenes')}</span>
            </div>
            <div>
              <strong>{syncnet.face_tracking_diagnostics.tracking_eligible_scene_count ?? 0}</strong>
              <span>{t('Eligible scenes for tracking')}</span>
            </div>
          </div>}
          {Array.isArray(syncnet?.face_tracking_diagnostics?.scene_lengths_frames) && <p>
            {t('Scene lengths (frames)')}: {syncnet.face_tracking_diagnostics.scene_lengths_frames.join(', ') || '—'}
            {Array.isArray(syncnet.face_tracking_diagnostics.track_attempt_scene_lengths_frames)
              ? ` · ${t('Tracking-attempt scene lengths (frames)')}: ${syncnet.face_tracking_diagnostics.track_attempt_scene_lengths_frames.join(', ') || '—'}`
              : ''}
          </p>}
          {syncnet?.inference_duration_ms != null && <p>
            {t('Request processing duration')}: {Number(syncnet.inference_duration_ms).toFixed(1)} ms.
          </p>}
          {syncnet?.face_tracking_diagnostics?.pipeline_duration_ms != null && <p>
            {t('SyncNet pipeline duration')}: {Number(syncnet.face_tracking_diagnostics.pipeline_duration_ms).toFixed(1)} ms.
          </p>}
          {syncnet?.face_tracking_diagnostics?.model_load_duration_ms != null && <p>
            {t('Model load duration')}: {Number(syncnet.face_tracking_diagnostics.model_load_duration_ms).toFixed(1)} ms.
          </p>}
          <ul className="lipsync-limitations">
            {(syncnet?.model_limitations ?? []).map((limitation: string, index: number) => (
              <li key={`${index}-${limitation}`}>{t(limitation)}</li>
            ))}
          </ul>
        </Card>
        {waveform.length > 0 ? <Card title="Measured audio waveform" subtitle="Short-time RMS amplitude from the selected or embedded audio">
          <div className="result-chart">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={waveform}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
                <XAxis dataKey="time_seconds" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/>
                <YAxis tick={{fill:'var(--muted)',fontSize:10}}/>
                <Tooltip formatter={value => [Number(value).toFixed(5), t('Measured RMS')]}/>
                <Area type="linear" dataKey="rms" stroke="#22d3ee" fill="#22d3ee" fillOpacity={0.18}/>
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card> : <Card title="Measured audio waveform"><p className="notice">{t('No audio waveform is available because the uploaded video has no decodable audio track and no separate audio file was supplied.')}</p></Card>}
        {timeline.length > 0 && <Card title="Audiovisual measurement timeline" subtitle="Click the graph to seek the original video preview">
          <div className="result-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={timeline} onClick={event => {
                const time = Number(event?.activeLabel)
                if (Number.isFinite(time) && videoRef.current) videoRef.current.currentTime = time
              }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
                <XAxis dataKey="time_seconds" type="number" domain={['dataMin','dataMax']} tick={{fill:'var(--muted)',fontSize:10}}/>
                <YAxis yAxisId="motion" domain={[0,1]} tick={{fill:'var(--muted)',fontSize:10}}/>
                <YAxis yAxisId="audio" orientation="right" tick={{fill:'var(--muted)',fontSize:10}}/>
                <Tooltip/>
                <Line yAxisId="motion" type="linear" dataKey="mouth_motion" name={t('Measured mouth-region change')} stroke="#a78bfa" connectNulls={false} dot={false}/>
                <Line yAxisId="audio" type="linear" dataKey="audio_rms" name={t('Measured audio RMS')} stroke="#22d3ee" connectNulls={false} dot={false}/>
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>}
        <Card title="Suspicious interval analysis">
          <p className="notice">
            {Array.isArray(result.suspicious_intervals) && result.suspicious_intervals.length
              ? t('Intervals are reported by a validated analysis model.')
              : t('No suspicious intervals are inferred: this prototype has no validated lip-sync detector.')}
          </p>
        </Card>
        <Card title="Method limitations">
          <ul className="lipsync-limitations">
            {(result.model_limitations ?? []).map((limitation: string, index: number) => (
              <li key={`${index}-${limitation}`}>{t(limitation)}</li>
            ))}
          </ul>
          {clientDuration !== null && <p className="notice">{t('Browser submit-to-response duration')}: {clientDuration.toFixed(1)} ms. {t('Backend processing duration is measured separately above.')}</p>}
        </Card>
      </div> : <Card title="Analysis result">
        <div className="empty-state"><AudioLines size={24}/><p>Upload an authorized video to inspect its measured audio and mouth-region evidence.</p></div>
      </Card>}
    </div>
  </Page>, t)
}

function ThreatMeter({ result }: { result: AnyResult | null }) {
  const { t } = useLocalization()
  const actualScore = result?.actual_model_score
  const score = typeof actualScore === 'number' && Number.isFinite(actualScore) &&
    actualScore >= 0 && actualScore <= 1
    ? actualScore * 100
      : null
  const smoothedScore = typeof result?.smoothed_model_score === 'number' &&
    Number.isFinite(result.smoothed_model_score) &&
    result.smoothed_model_score >= 0 && result.smoothed_model_score <= 1
    ? result.smoothed_model_score * 100
    : null
  const assessment = result?.assessment ?? 'INCONCLUSIVE'
  const modelConfidence = typeof result?.model_confidence === 'number'
    ? result.model_confidence
    : null
  const quality = typeof result?.audio_quality?.score === 'number'
    ? result.audio_quality.score
    : null
  return translateNode(<Card title="Live synthetic-voice evidence" subtitle="Raw model output; not a calibrated probability or general risk score">
    <div className="threat-meter">
      <div className={`threat-ring${score === null ? ' unavailable' : ''}`} style={{ '--risk': `${score ?? 0}%` } as React.CSSProperties}>
        <strong>{score === null ? '—' : score.toFixed(1)}</strong>
        <span>{score === null ? t('No model score') : t('AIVoice score / 100')}</span>
      </div>
      <div>
        <strong>{t(assessment)}</strong>
        <p>{result?.assessment_reason ?? t('Awaiting usable voiced audio')}</p>
        <small>{t('Scam risk is not assessed by the live voice classifier.')}</small>
      </div>
    </div>
    <div className="model-list">
      <div className="model-row"><strong>{t('Model confidence (uncalibrated)')}</strong><span>{modelConfidence === null ? '—' : `${(modelConfidence * 100).toFixed(1)}%`}</span></div>
      <div className="model-row"><strong>{t('Three-window median used for assessment')}</strong><span>{smoothedScore === null ? '—' : `${smoothedScore.toFixed(1)}/100`}</span></div>
      <div className="model-row"><strong>{t('Audio quality (heuristic)')}</strong><span>{quality === null ? '—' : `${(quality * 100).toFixed(1)}%`}</span></div>
      <div className="model-row"><strong>{t('Scam risk')}</strong><span>{t('Not assessed')}</span></div>
    </div>
  </Card>, t)
}

function LiveMonitoring() {
  const monitoring = useMonitoring()
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  useEffect(() => {
    if (!canvasRef.current || monitoring.wave.length === 0) return
    const ctx = canvasRef.current.getContext('2d')
    if (!ctx) return
    const canvas = canvasRef.current
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    ctx.strokeStyle = '#22d3ee'
    ctx.beginPath()
    monitoring.wave.forEach((value, index) => {
      const x = index / Math.max(1, monitoring.wave.length - 1) * canvas.width
      const y = (value + 1) / 2 * canvas.height
      if (index === 0) ctx.moveTo(x, y)
      else ctx.lineTo(x, y)
    })
    ctx.stroke()
  }, [monitoring.wave])
  const result = monitoring.result
  const riskHistory = monitoring.history
  const summary = monitoring.summary
  return <Page title="Live monitoring" subtitle="Explicit-consent microphone analysis">
    {monitoring.error && <p className="error" role="alert">{monitoring.error}</p>}
    <div className="consent-banner"><div><Shield size={18}/><div><strong>Participant consent required</strong><p>Monitoring stops immediately if consent is withdrawn.</p></div></div><label className="switch"><input type="checkbox" checked={monitoring.consent} onChange={e=>monitoring.setConsent(e.target.checked)} /><span/></label></div>
    {monitoring.sessionId && <p className="notice">Active session: {monitoring.sessionId}</p>}
    <div className="live-grid">
      <Card title="Live waveform" subtitle={monitoring.status}><canvas ref={canvasRef} className="wave-canvas" /><div className="waveform">{Array.from({length:48}).map((_,i)=><i key={i} style={{height:`${Math.max(6,Math.abs(monitoring.wave[i]??0)*80)}%`}}/>)} </div></Card>
      <Card title="Session status" subtitle="No raw audio retention"><div className={`recording ${monitoring.active?'active':''}`}><span>{monitoring.active?'Recording':'Idle'}</span></div><p className="session-duration">{monitoring.elapsedSeconds}s elapsed</p><div className="button-row"><button className="button primary" disabled={!monitoring.consent||monitoring.active} onClick={()=>void monitoring.start()}><Mic size={16}/> Start monitoring</button><button className="button" disabled={!monitoring.active} onClick={()=>void monitoring.stop()}><X size={16}/> Stop</button></div></Card>
    </div>
    <div className="live-grid"><ThreatMeter result={result}/><ResultPanel result={result} title="Latest live inference"/></div>
    <div className="dashboard-grid">
      <Card title="Live synthetic-voice scores" subtitle="Raw model output and the three-window median used for assessment; neither is scam risk"><div className="chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={riskHistory}><XAxis dataKey="time" hide/><YAxis domain={[0,100]} stroke="var(--muted)"/><Tooltip formatter={(value, name) => [value == null ? 'No model output' : Number(value).toFixed(1), name === 'smoothedRisk' ? 'Three-window median / 100' : 'Raw AIVoice score / 100']}/><Area type="monotone" dataKey="risk" name="Raw AIVoice score" stroke="var(--primary)" fill="var(--primary)" fillOpacity={0.12} connectNulls={false}/><Line type="monotone" dataKey="smoothedRisk" name="Three-window median used for assessment" stroke="#f59e0b" strokeDasharray="5 4" dot={false} activeDot={{r:4}} connectNulls={false}/></AreaChart></ResponsiveContainer></div></Card>
      <Card title="Live model confidence (uncalibrated)" subtitle="Maximum softmax class score; not calibrated confidence"><div className="chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={riskHistory}><XAxis dataKey="time" hide/><YAxis domain={[0,100]} stroke="var(--muted)"/><Tooltip formatter={value => [value == null ? 'No model output' : Number(value).toFixed(1), 'Maximum class score / 100']}/><Area type="monotone" dataKey="confidence" name="Model confidence" stroke="#22d3ee" fill="#22d3ee" fillOpacity={0.15} connectNulls={false}/></AreaChart></ResponsiveContainer></div></Card>
    </div>
    {summary&&<Card title="Completed session summary" subtitle={monitoring.sessionId}><div className="metric-grid"><Metric label="Assessment" value={String(summary.assessment??'INCONCLUSIVE')}/><Metric label="Segments" value={String(summary.total_segments??0)}/><Metric label="Average synthetic-voice score / 100" value={summary.average_risk==null?'—':String(Math.round(summary.average_risk))}/><Metric label="Maximum synthetic-voice score / 100" value={summary.maximum_risk==null?'—':String(Math.round(summary.maximum_risk))}/></div></Card>}
  </Page>
}

function MultimodalPage() {
  const [audio,setAudio]=useState<File|null>(null)
  const [video,setVideo]=useState<File|null>(null)
  const [text,setText]=useState('')
  const [result,setResult]=useState<AnyResult|null>(null)
  const [error,setError]=useState('')
  async function analyze(){
    setError('')
    setResult(null)
    const form=new FormData(); if(audio)form.append('audio',audio); if(video)form.append('video',video); if(text)form.append('transcript',text)
    try{const r=await api.post('/analyze/multimodal',form);setResult(r);recordHistory('multimodal','Combined analysis',r)}
    catch(e){setError(e instanceof Error?e.message:'Fusion analysis failed')}
  }
  return <Page title="Multimodal analysis" subtitle="Quality-aware fusion across available evidence"><div className="two-column"><Card title="Evidence"><UploadCard accept="audio/*" kind="audio" file={audio} onFile={setAudio}/><UploadCard accept="video/*" kind="video" file={video} onFile={setVideo}/><label className="field">Authorized transcript<textarea value={text} onChange={e=>setText(e.target.value)} placeholder="Paste an English, Hindi or Telugu transcript"/></label><button className="button primary wide" disabled={!audio&&!video&&!text} onClick={analyze}>Run fusion analysis</button>{error&&<p className="error" role="alert">{error}</p>}</Card>{result?<Card title="Fused risk"><div className="risk-score"><strong>{result.overall_risk_score ?? '—'}</strong><span>{result.risk_category}</span></div><p className="notice">{result.warning}</p>{result.contributions&&Object.entries(result.contributions).map(([key,value]:[string,any])=>{const share=value.weight?Number(value.weight).toFixed(2):'—';return <div className="segment" key={key}><span>{key}</span><strong>{Number(value.risk_0_100).toFixed(1)} · weight {share}</strong></div>})}</Card>:<Card><div className="empty-state"><Activity size={24}/><p>Add at least one evidence type to begin.</p></div></Card>}</div></Page>
}

function ScamPage(){
  const [text,setText]=useState('')
  const [result,setResult]=useState<AnyResult|null>(null)
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState('')
  async function analyze(){
    setLoading(true);setError('');setResult(null)
    try{const r=await api.post('/scam/intelligence',JSON.stringify({text}),{'Content-Type':'application/json'});setResult(r);recordHistory('scam','Transcript analysis',r)}
    catch(e){setError(e instanceof Error?e.message:'Scam indicator analysis failed')}
    finally{setLoading(false)}
  }
  return <Page title="Scam intelligence" subtitle="Authorized transcript indicators are separate from media predictions"><div className="two-column"><Card title="Transcript"><label className="field">English, Hindi or Telugu<textarea value={text} onChange={e=>setText(e.target.value)} placeholder="Paste an authorized transcript…"/></label><button className="button primary wide" disabled={!text.trim()||loading} onClick={analyze}>{loading?'Analyzing…':'Analyze indicators'}</button>{error&&<p className="error" role="alert">{error}</p>}</Card>{result?<Card title="Indicator report"><div className="risk-score"><strong>{result.risk_score}</strong><span>{result.risk_category}</span></div>{result.indicator_categories?.map((category:string)=><div className="segment" key={category}><span>{category.replaceAll('_',' ')}</span><strong>Indicator</strong></div>)}<p className="notice">{result.separation_notice}</p></Card>:<Card><div className="empty-state"><ShieldAlert size={24}/><p>No transcript analyzed.</p></div></Card>}</div></Page>
}

function ThreatCenter(){
  const [items]=useState<AnyResult[]>(()=>JSON.parse(localStorage.getItem('deepguard-history')??'[]'))
  return <Page title="Threat center" subtitle="Recent evidence and session warnings"><Card title="Current alerts" subtitle="Based on stored browser analysis history">{items.length?items.slice(0,8).map(item=><div className="history-row" key={item.id}><div><strong>{item.title}</strong><p>{item.type} · {new Date(item.createdAt).toLocaleString()}</p></div><span className="badge warn">Review</span></div>):<div className="empty-state"><Shield size={24}/><p>No alerts recorded.</p></div>}</Card></Page>
}

function HistoryPage(){
  const workspace=useWorkspace()
  const [items,setItems]=useState<AnyResult[]>(()=>JSON.parse(localStorage.getItem('deepguard-history')??'[]'))
  const [sessions,setSessions]=useState<AnyResult[]>([])
  const [selectedSession,setSelectedSession]=useState<AnyResult|null>(null)
  const [query,setQuery]=useState('')
  const [media,setMedia]=useState('all')
  const [clearing,setClearing]=useState(false)
  const [clearError,setClearError]=useState('')
  const [clearNotice,setClearNotice]=useState('')
  useEffect(()=>{
    api.get('/monitoring/sessions?limit=100')
      .then(data=>setSessions(data.sessions??[]))
      .catch(()=>setSessions([]))
    api.get('/history?limit=200')
      .then(data=>{
        setItems(data.records??[])
      })
      .catch(()=>{})
  },[])
  function clear(){localStorage.removeItem('deepguard-history');setItems([])}
  async function remove(id:string){
    try{
      await api.delete(`/history/${encodeURIComponent(id)}`)
      setItems(items.filter(item=>item.id!==id))
      localStorage.setItem('deepguard-history',JSON.stringify(items.filter(item=>item.id!==id)))
    }catch{}
  }
  const filtered=items.filter(item=>(media==='all'||item.type===media)&&`${item.title} ${item.type}`.toLowerCase().includes(query.toLowerCase()))
  const classificationDistribution = selectedSession
    ? Object.entries((selectedSession.classification_timeline ?? []).reduce(
      (counts: Record<string, number>, item: AnyResult) => {
        const label = String(item.label ?? item.assessment ?? 'UNKNOWN')
        counts[label] = (counts[label] ?? 0) + 1
        return counts
      },
      {},
    )).map(([label, count]) => ({ label, count }))
    : []
  const riskSeries = (selectedSession?.risk_timeline ?? []).map((point: AnyResult, index: number) => ({
    ...point,
    elapsed_seconds: point.elapsed_seconds ?? index,
  }))
  const confidenceSeries = (selectedSession?.confidence_timeline ?? []).map((point: AnyResult, index: number) => ({
    ...point,
    elapsed_seconds: point.elapsed_seconds ?? index,
  }))
  async function viewSession(session:AnyResult){
    const detail=await api.get(`/monitoring/sessions/${session.id}`)
    setSelectedSession(detail)
  }
  async function deleteSession(session:AnyResult){
    await api.delete(`/monitoring/sessions/${session.id}`)
    setSessions(sessions.filter(item=>item.id!==session.id))
    if(selectedSession?.id===session.id)setSelectedSession(null)
  }
  async function clearDatabaseHistory(){
    if(!window.confirm('Delete all saved analysis records, monitoring sessions, and associated retained media?'))return
    setClearing(true)
    setClearError('')
    setClearNotice('')
    let deletionSucceeded=false
    try{
      const result=await api.delete('/history')
      deletionSucceeded=true
      if(!Number.isInteger(result.deleted))throw new Error('The backend returned an invalid deletion count.')
      localStorage.removeItem('deepguard-history')
      workspace.clearAnalysisResults()
      setItems([])
      setSessions([])
      setSelectedSession(null)
      const [historyData,sessionData]=await Promise.all([
        api.get('/history?limit=200'),
        api.get('/monitoring/sessions?limit=100'),
        api.get('/dashboard/stats'),
      ])
      setItems(historyData.records??[])
      setSessions(sessionData.sessions??[])
      localStorage.removeItem('deepguard-history')
      const mediaErrors=result.deleted_counts?.media_cleanup_errors??[]
      if(mediaErrors.length){
        setClearError(`History was removed, but retained media cleanup failed for: ${mediaErrors.map((item:AnyResult)=>item.file).join(', ')}`)
        return
      }
      setClearNotice(`Cleared ${result.deleted} analysis records and monitoring sessions.`)
    }catch(error){
      const message=error instanceof Error?error.message:'Unknown error'
      setClearError(deletionSucceeded?`History was deleted, but refreshing the page data failed: ${message}`:`Could not clear analysis history: ${message}`)
    }finally{
      setClearing(false)
    }
  }
  return (
    <Page
      title="Analysis history"
      subtitle="Database-persistent results and retained media"
      action={
        <div className="button-row">
          <button className="button" onClick={clear}>Clear browser cache</button>
          <button className="button danger" disabled={clearing} onClick={clearDatabaseHistory}>
            {clearing ? 'Clearing…' : 'Clear analysis history'}
          </button>
        </div>
      }
    >
      {clearError && <p className="error" role="alert">{clearError}</p>}
      {clearNotice && <p className="notice" role="status">{clearNotice}</p>}
      <div className="two-column">
        <Card title="Monitoring sessions" subtitle="Saved waveform and result metadata">
          {sessions.length ? sessions.map(session => (
            <div className="history-row" key={session.id}>
              <div><strong>{session.source || 'Monitoring session'}</strong><p>{session.id} · {session.status}</p></div>
              <div className="button-row">
                <button className="button" onClick={() => viewSession(session)}>View Analysis</button>
                <button className="button danger" onClick={() => deleteSession(session)}>Delete</button>
              </div>
            </div>
          )) : <div className="empty-state"><History size={24}/><p>No monitoring sessions recorded.</p></div>}
        </Card>
        <Card title="Selected session" subtitle="Saved actual waveform and timelines">
          {selectedSession ? <div>
            <p className="notice">Session: {selectedSession.id}</p>
            {selectedSession.waveform?.length ? <div>
              <div className="saved-waveform">
                {selectedSession.waveform.map((point: number | AnyResult, i: number) => {
                  const minimum = typeof point === 'number' ? point : Number(point.min ?? point.rms ?? 0)
                  const maximum = typeof point === 'number' ? point : Number(point.max ?? point.rms ?? 0)
                  const time = typeof point === 'number' ? i : Number(point.time_seconds ?? i)
                  return <i
                    key={i}
                    title={`${time.toFixed(2)} s · ${minimum.toFixed(3)} to ${maximum.toFixed(3)}`}
                    style={{height: `${Math.max(4, Math.max(Math.abs(minimum), Math.abs(maximum)) * 100)}%`}}
                  />
                })}
              </div>
              <div className="button-row">
                <button className="button" onClick={() => downloadWaveformPng(`deepguard-${selectedSession.id}-waveform.png`, selectedSession.waveform)}>Waveform PNG</button>
                <button className="button" onClick={() => downloadWaveformJson(`deepguard-${selectedSession.id}-waveform.json`, selectedSession)}>Waveform JSON</button>
              </div>
            </div> : <p>No saved waveform data.</p>}
            <div className="segment"><span>Duration</span><strong>{selectedSession.summary?.duration_seconds == null ? '—' : `${Number(selectedSession.summary.duration_seconds).toFixed(1)} s`}</strong></div>
            <div className="segment"><span>Maximum synthetic-voice score / 100</span><strong>{selectedSession.summary?.maximum_risk ?? '—'}</strong></div>
            <div className="segment"><span>Average synthetic-voice score / 100</span><strong>{selectedSession.summary?.average_risk == null ? '—' : String(selectedSession.summary.average_risk)}</strong></div>
            <div className="segment"><span>Audio retained</span><strong>{selectedSession.media_available ? 'Yes' : 'No'}</strong></div>
            <button className="button" onClick={() => downloadPdf(`deepguard-session-${selectedSession.id}.pdf`, selectedSession)}>Download session PDF</button>
            {selectedSession.media_available && selectedSession.media_path && <>
              <audio controls src={`${API_BASE}/monitoring/sessions/${selectedSession.id}/media`} />
              <a className="button" href={`${API_BASE}/monitoring/sessions/${selectedSession.id}/media`} target="_blank" rel="noreferrer">Download retained audio</a>
            </>}
            {(selectedSession.summary?.detection_timestamps?.length > 0
              || selectedSession.summary?.suspicious_timestamps?.length > 0) && <details>
              <summary>Detection timestamps and suspicious intervals</summary>
              {(selectedSession.summary.detection_timestamps ?? []).map((event: AnyResult, index: number) => (
                <div className="segment" key={`detection-${index}`}>
                  <span>{event.elapsed_seconds?.toFixed?.(2) ?? '—'} s · {event.timestamp ?? 'timestamp unavailable'}</span>
                  <strong>{event.assessment}</strong>
                </div>
              ))}
              {(selectedSession.summary.suspicious_intervals ?? []).map((interval: AnyResult, index: number) => (
                <div className="segment" key={`interval-${index}`}>
                  <span>{Number(interval.start_seconds).toFixed(2)}–{Number(interval.end_seconds).toFixed(2)} s</span>
                  <strong>Suspicious synthetic indicator</strong>
                </div>
              ))}
            </details>}
          </div> : <div className="empty-state"><History size={24}/><p>Select a monitoring session.</p></div>}
        </Card>
      </div>
      {selectedSession && <div className="dashboard-grid">
        <Card title="Historical synthetic-voice score" subtitle="Saved AIVoice-class model outputs × 100; not scam risk">
          <div className="chart">{riskSeries.length ? <ResponsiveContainer width="100%" height="100%">
            <LineChart data={riskSeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
              <XAxis dataKey="elapsed_seconds" type="number" tickFormatter={value => `${Number(value).toFixed(0)}s`} stroke="var(--muted)"/>
              <YAxis domain={[0, 100]} stroke="var(--muted)"/>
              <Tooltip/>
              <Line type="monotone" dataKey="risk" stroke="#f97316" dot={false}/>
            </LineChart>
          </ResponsiveContainer> : <div className="empty-state"><p>No saved risk events.</p></div>}</div>
        </Card>
        <Card title="Historical model confidence" subtitle={selectedSession.summary?.confidence_semantics ?? 'Saved maximum uncalibrated softmax class score'}>
          <div className="chart">{confidenceSeries.length ? <ResponsiveContainer width="100%" height="100%">
            <LineChart data={confidenceSeries}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
              <XAxis dataKey="elapsed_seconds" type="number" tickFormatter={value => `${Number(value).toFixed(0)}s`} stroke="var(--muted)"/>
              <YAxis domain={[0, 100]} stroke="var(--muted)"/>
              <Tooltip/>
              <Line type="monotone" dataKey="confidence" stroke="#22d3ee" dot={false}/>
            </LineChart>
          </ResponsiveContainer> : <div className="empty-state"><p>No saved confidence events.</p></div>}</div>
        </Card>
        <Card title="Classification distribution" subtitle="Saved AI-versus-human assessment events">
          <div className="chart">{classificationDistribution.length ? <ResponsiveContainer width="100%" height="100%">
            <BarChart data={classificationDistribution}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)"/>
              <XAxis dataKey="label" stroke="var(--muted)"/>
              <YAxis allowDecimals={false} stroke="var(--muted)"/>
              <Tooltip/>
              <Bar dataKey="count" fill="var(--primary)"/>
            </BarChart>
          </ResponsiveContainer> : <div className="empty-state"><p>No saved classifications.</p></div>}</div>
        </Card>
      </div>}
      <Card title="Analysis records">
        <div className="history-filters">
          <label className="field">Search<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Title or media type"/></label>
          <label className="field">Media type<select value={media} onChange={e => setMedia(e.target.value)}>
            <option value="all">All media</option><option value="audio">Audio</option><option value="video">Video</option>
            <option value="speaker">Speaker</option><option value="transcription">Transcription</option><option value="lipsync">Lip-sync</option><option value="multimodal">Multimodal</option><option value="scam">Scam</option>
          </select></label>
        </div>
        {filtered.length ? filtered.map(item => (
          <div className="history-row" key={item.id}>
            <div><strong>{item.title}</strong><p>{item.type} · {new Date(item.createdAt).toLocaleString()}</p></div>
            <div className="button-row">
              {item.mediaAvailable && item.type === 'audio' && <audio controls src={`${API_BASE}/history/${item.id}/media`}/>}
              {item.mediaAvailable && item.type === 'video' && <video controls src={`${API_BASE}/history/${item.id}/media`} />}
              {item.mediaAvailable && <a className="button" href={`${API_BASE}/history/${item.id}/media`} target="_blank" rel="noreferrer">Media</a>}
              <button className="button" onClick={() => downloadJson(`deepguard-${item.id}.json`, item.result)}>JSON</button>
              <button className="button danger" onClick={() => remove(item.id)}>Delete</button>
            </div>
          </div>
        )) : <div className="empty-state"><History size={24}/><p>No matching analyses.</p></div>}
      </Card>
    </Page>
  )
}

function Benchmarks(){
  const [metrics,setMetrics]=useState<AnyResult>({})
  const [loading,setLoading]=useState('')
  const [error,setError]=useState('')
  useEffect(()=>{api.get('/evaluation/metrics').then(setMetrics).catch(()=>setMetrics({status:'NOT_EVALUATED'}))},[])
  async function run(modality:string){
    setLoading(modality);setError('')
    try{
      const result=await api.post('/evaluation/run',JSON.stringify({modality,limit:10}),{'Content-Type':'application/json'})
      const refreshed=await api.get('/evaluation/metrics')
      setMetrics(refreshed)
      if(result.status==='NOT_EVALUATED')setError(result.reason||'No labeled samples were available')
    }catch(e){setError(e instanceof Error?e.message:'Evaluation failed')}
    finally{setLoading('')}
  }
  const fields=[
    ['Accuracy','accuracy'],['Balanced accuracy','balanced_accuracy'],['Precision','precision'],['Recall','recall'],['F1','f1'],['Equal Error Rate','equal_error_rate'],['ROC-AUC','roc_auc'],['False positive rate','false_positive_rate'],
  ]
  const modalities=metrics.modalities??{}
  const primary=modalities.audio??metrics
  const confusion=primary.confusion_matrix?.matrix
  return <Page title="Accuracy and benchmarks" subtitle="Actual labeled-sample evaluation only" action={<div className="button-row"><button className="button" disabled={!!loading} onClick={()=>run('audio')}>{loading==='audio'?'Running audio…':'Run audio evaluation'}</button><button className="button" disabled={!!loading} onClick={()=>run('video')}>{loading==='video'?'Running video…':'Run video evaluation'}</button><button className="button" onClick={()=>downloadJson('deepguard-benchmarks.json',metrics)}>Download JSON</button></div>}><div className="metric-grid">{fields.map(([label,key])=><Card key={key}><Metric label={label} value={primary[key]==null?(metrics.status==='NOT_EVALUATED'||!metrics.status?'Not evaluated':String(primary[key]??'—')):String(primary[key])}/></Card>)}</div>{error&&<p className="error">{error}</p>}<div className="two-column"><Card title="Confusion matrix" subtitle="Synthetic media is the positive class"><div className="confusion"><div/><span>Predicted genuine</span><span>Predicted synthetic</span><span>Actual genuine</span><strong>{confusion?.[0]?.[0]??'—'}</strong><strong>{confusion?.[0]?.[1]??'—'}</strong><span>Actual synthetic</span><strong>{confusion?.[1]?.[0]??'—'}</strong><strong>{confusion?.[1]?.[1]??'—'}</strong></div></Card><Card title="Evaluation state"><p className="notice">{metrics.status==='EVALUATED'?'Actual labeled evaluations completed.':metrics.status==='NOT_EVALUATED'||!metrics.status?'No approved evaluation has produced metrics.':'No evaluation response.'}</p>{primary.dataset&&<p>Audio: {primary.dataset}</p>}{primary.sample_count!==undefined&&<p>Audio samples: {primary.sample_count}</p>}{modalities.video&&<p>Video: {modalities.video.dataset}</p>}{modalities.video&&<p>Video samples: {modalities.video.sample_count}</p>}<p>INT8 quantization is blocked. ONNX inference is not enabled.</p></Card></div>{modalities.video&&<Card title="Video evaluation" subtitle="Actual frame-level ViT benchmark"><div className="metric-grid">{[['Accuracy','accuracy'],['Balanced accuracy','balanced_accuracy'],['Precision','precision'],['Recall','recall'],['F1','f1'],['ROC-AUC','roc_auc']].map(([label,key])=><Card key={key}><Metric label={label} value={modalities.video[key]==null?'—':String(modalities.video[key])}/></Card>)}</div><div className="confusion"><div/><span>Predicted genuine</span><span>Predicted synthetic</span><span>Actual genuine</span><strong>{modalities.video.confusion_matrix?.matrix?.[0]?.[0]??'—'}</strong><strong>{modalities.video.confusion_matrix?.matrix?.[0]?.[1]??'—'}</strong><span>Actual synthetic</span><strong>{modalities.video.confusion_matrix?.matrix?.[1]?.[0]??'—'}</strong><strong>{modalities.video.confusion_matrix?.matrix?.[1]?.[1]??'—'}</strong></div></Card>}</Page>
}

function Compression(){
  const [status,setStatus]=useState<AnyResult>({})
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState('')
  useEffect(()=>{api.get('/compression/results').then(setStatus).catch(()=>setStatus({status:'NOT_EVALUATED'}))},[])
  async function run(){
    setLoading(true);setError('')
    try{setStatus(await api.post('/compression/run',JSON.stringify({limit:4}),{'Content-Type':'application/json'}))}
    catch(e){setError(e instanceof Error?e.message:'Compression evaluation failed')}
    finally{setLoading(false)}
  }
  return <Page title="Compression resilience" subtitle="Controlled degradation of labeled local audio" action={<button className="button" disabled={loading} onClick={run}>{loading?'Running…':'Run compression benchmark'}</button>}><Card title="Benchmark status"><p className="notice">{status.status ?? 'NOT_EVALUATED'}</p>{status.message&&<p>{status.message}</p>}{error&&<p className="error">{error}</p>}<div className="condition-grid">{(status.conditions??['Clean','MP3','Opus','AAC','Low bitrate','Resampling','Packet loss','Noise']).map((item:string)=><div key={item}><strong>{item}</strong><span>{status.summary?.[item.toLowerCase()]?.sample_count??(status.status==='EVALUATED'?'Evaluated':'Pending')}</span></div>)}</div>{status.aac_reason&&<p className="notice">AAC: {status.aac_reason}</p>}</Card></Page>
}

function Models(){
  return <Page title="AI model status" subtitle="Local model availability and limitations"><Card title="Readiness"><ModelList/></Card><div className="model-note"><Shield size={18}/><p>The 95.45% value reported by the third-party audio model card is not an independent DeepGuardAI benchmark.</p></div></Page>
}

function TestingEvaluation(){
  const [runs,setRuns]=useState<AnyResult[]>([])
  const [running,setRunning]=useState('')
  const [error,setError]=useState('')
  useEffect(()=>{api.get('/testing/runs').then(d=>setRuns(d.runs??[])).catch(()=>setRuns([]))},[])
  async function run(type:string){
    setRunning(type);setError('')
    try{
      const run=await api.post('/testing/run',JSON.stringify({type}),{'Content-Type':'application/json'})
      setRuns([run,...runs])
    }catch(e){setError(e instanceof Error?e.message:'Test run failed')}
    finally{setRunning('')}
  }
  const latest=runs[0]
  const summary=latest?.summary??{total:0,passed:0,failed:0,skipped:0}
  async function clearTestRuns(){
    if(!window.confirm('Clear all saved test runs?'))return
    try{
      await api.delete('/testing/runs')
      setRuns([])
    }catch(e){setError(e instanceof Error?e.message:'Could not clear test history')}
  }
  return <Page title="Testing and Evaluation" subtitle="Actual predefined local test workflows" action={<div className="button-row"><button className="button" disabled={!!running} onClick={()=>run('system')}>{running==='system'?'Running…':'Run System Tests'}</button><button className="button primary" disabled={!!running} onClick={()=>run('all')}>{running==='all'?'Running…':'Run All Available Tests'}</button><button className="button danger" onClick={clearTestRuns}>Clear Test History</button></div>}><div className="metric-grid"><Card><Metric label="Tests executed" value={String(summary.total)}/></Card><Card><Metric label="Passed" value={String(summary.passed)} trend="Actual result"/></Card><Card><Metric label="Failed" value={String(summary.failed)} trend={summary.failed?'Review required':'No failures'}/></Card><Card><Metric label="Pass percentage" value={summary.total?`${((summary.passed/summary.total)*100).toFixed(1)}%`:'Not run'}/></Card></div>{error&&<p className="error">{error}</p>}<Card title="Latest test run" subtitle={latest?.created_at?new Date(latest.created_at).toLocaleString(): 'No run executed'}>{latest?.results?.length?latest.results.map((test:AnyResult,i:number)=><div className="history-row" key={i}><div><strong>{test.name}</strong><p>{test.category} · {test.actual}</p></div><span className={test.status==='PASSED'?'badge good':'badge warn'}>{test.status}</span></div>):<div className="empty-state"><FlaskConical size={24}/><p>Run a supported system test workflow.</p></div>}</Card></Page>
}

function EvaluationHistory(){
  const [records,setRecords]=useState<AnyResult[]>([])
  useEffect(()=>{api.get('/evaluation/metrics').then(data=>setRecords(data.status==='EVALUATED'?[data]:[])).catch(()=>setRecords([]))},[])
  return <Page title="Evaluation History" subtitle="Persistent actual evaluation results"><Card>{records.length?records.map((record,i)=><div className="history-row" key={i}><div><strong>{record.status}</strong><p>{Object.keys(record.modalities??{}).join(', ') || 'No modality'} · Actual result API</p></div><button className="button" onClick={()=>downloadJson('deepguard-evaluation.json',record)}>JSON</button></div>):<div className="empty-state"><ClipboardCheck size={24}/><p>No evaluated records have been persisted.</p></div>}</Card></Page>
}

function FutureImprovements(){
  const [gaps,setGaps]=useState<AnyResult[]>([])
  const [feature,setFeature]=useState('')
  const [description,setDescription]=useState('')
  const [solution,setSolution]=useState('')
  const [selected,setSelected]=useState<AnyResult|null>(null)
  useEffect(()=>{api.get('/gaps').then(d=>setGaps(d.gaps??[])).catch(()=>setGaps([]))},[])
  async function add(){
    if(!feature||!description)return
    try{
      const gap=await api.post('/gaps',JSON.stringify({feature,description,solution,priority:'P2',status:'Open',acceptance:'Relevant verification succeeds.',evidence:'User-reported or documented project gap.'}),{'Content-Type':'application/json'})
      setGaps([gap,...gaps]);setFeature('');setDescription('');setSolution('')
    }catch{}
  }
  async function update(status:string){
    if(!selected)return
    const gap=await api.patch(`/gaps/${selected.id}`,JSON.stringify({status}),{'Content-Type':'application/json'})
    setGaps(gaps.map(g=>g.id===gap.id?gap:g));setSelected(gap)
  }
  function promptFor(gap:AnyResult){
    return `Fix DeepGuardAI gap ${gap.id}\\n\\nProblem:\\n${gap.description}\\n\\nObserved evidence:\\n${gap.evidence}\\n\\nRoot cause:\\n${gap.root_cause||'Not established'}\\n\\nRequired changes:\\n${gap.solution||'Implement the acceptance criteria.'}\\n\\nAcceptance criteria:\\n${gap.acceptance||'Relevant verification succeeds.'}\\n\\nRequired tests:\\nRun backend tests and the relevant browser/extension verification.\\n\\nExpected output:\\nWorking implementation, test evidence and updated status.`
  }
  async function copyPrompt(gap:AnyResult){
    await navigator.clipboard.writeText(promptFor(gap))
  }
  return <Page title="Future improvements" subtitle="Evidence-based technical gaps and fix prompts" action={<button className="button" onClick={()=>selected&&copyPrompt(selected)} disabled={!selected}>Copy selected prompt</button>}><div className="two-column"><Card title="Add improvement"><label className="field">Feature<input value={feature} onChange={e=>setFeature(e.target.value)} placeholder="e.g. Browser tab capture"/></label><label className="field">Description<textarea value={description} onChange={e=>setDescription(e.target.value)} placeholder="Observed problem"/></label><label className="field">Recommended solution<textarea value={solution} onChange={e=>setSolution(e.target.value)} placeholder="Concrete implementation approach"/></label><button className="button primary wide" onClick={add}>Add gap</button></Card><Card title="Gap list">{gaps.length?gaps.map(gap=><div className="history-row" key={gap.id}><button className="gap-select" onClick={()=>setSelected(gap)}><strong>{gap.feature}</strong><p>{gap.priority} · {gap.status}</p></button><button className="button" onClick={()=>copyPrompt(gap)}>Copy Prompt</button></div>):<div className="empty-state"><Lightbulb size={24}/><p>No technical gaps recorded.</p></div>}</Card></div>{selected&&<Card title="Selected gap"><p>{selected.description}</p><p className="notice">Evidence: {selected.evidence}</p><div className="button-row"><button className="button" onClick={()=>update('In Progress')}>In Progress</button><button className="button" onClick={()=>update('Blocked')}>Blocked</button><button className="button" onClick={()=>update('Resolved')}>Resolved</button><button className="button" onClick={()=>update('Verification Required')}>Verification Required</button></div></Card>}</Page>
}

function Reports(){
  const [items]=useState<AnyResult[]>(()=>JSON.parse(localStorage.getItem('deepguard-history')??'[]'))
  const videoReportPath='/reports/frame-analysis-accuracy-improvement-report'
  return <Page title="Reports" subtitle="Download evidence without raw recordings">
    <Card title="Frame Analysis accuracy report" subtitle="Measured local evaluation; not an independent held-out test">
      <p className="notice">The current video model is not validated for authenticity decisions. The report includes actual evaluation metrics, sampled-frame evidence, limitations and the historical baseline caveat.</p>
      <div className="button-row">
        <a className="button" href={`${API_BASE}${videoReportPath}.json`}>Download Frame Analysis JSON</a>
        <a className="button" href={`${API_BASE}${videoReportPath}.pdf`}>Download Frame Analysis PDF</a>
      </div>
    </Card>
    <Card title="Implementation reports" subtitle="Actual feature implementation state"><div className="button-row"><button className="button" onClick={()=>downloadJson('phase-1-feature-implementation-report.json',{status:'PARTIAL',requirements_audited:34,enhanced:12,partial:10,blocked:4,not_implemented:1,tracker:'docs/phase-1-implementation-tracker.md'})}>Phase 1 JSON</button><button className="button" onClick={()=>downloadPdf('phase-1-feature-implementation-report.pdf',{title:'Phase 1 Feature Implementation Report',type:'Implementation',result:{assessment:'PARTIAL'}})}>Phase 1 PDF</button><button className="button" onClick={()=>downloadJson('phase-2-remaining-18-feature-completion-report.json',{status:'PARTIAL',total_mandatory_features:18,tracker:'reports/phase-2-remaining-18-feature-completion-report.json'})}>Phase 2 18-Feature JSON</button><button className="button" onClick={()=>downloadPdf('phase-2-final-testing-and-evaluation-report.pdf',{title:'Phase 2 Final Testing and Evaluation Report',type:'Phase 2 evaluation',result:{assessment:'PARTIAL'}})}>Phase 2 PDF</button><button className="button" onClick={()=>downloadJson('phase-3-final-bug-fixing-and-ai-improvement-report.json',{status:'PARTIAL',confirmed_bugs:8,fixed_bugs:4,remaining_bugs:4})}>Phase 3 JSON</button><button className="button" onClick={()=>downloadPdf('phase-3-final-bug-fixing-and-ai-improvement-report.pdf',{title:'Phase 3 Bug-Fixing and AI Improvement Report',type:'Phase 3 report',result:{assessment:'PARTIAL'}})}>Phase 3 PDF</button></div></Card>
    <Card title="Analysis reports">{items.length?items.map(item=><div className="history-row" key={item.id}><div><strong>{item.title}</strong><p>{item.type} · {new Date(item.createdAt).toLocaleString()}</p></div><div className="button-row"><button className="button" onClick={()=>downloadPdf(`deepguard-${item.id}.pdf`,item)}>Download PDF</button><button className="button" onClick={()=>downloadJson(`deepguard-report-${item.id}.json`,{report:item,result:item.result,limitations:item.result?.model_limitations??[]})}>Download JSON</button></div></div>):<div className="empty-state"><WalletCards size={24}/><p>Complete an analysis to create a report.</p></div>}</Card>
  </Page>
}

function ExtensionSetup(){
  return <Page title="Chrome extension" subtitle="Install the local unpacked DeepGuardAI extension"><div className="two-column"><Card title="Installation status"><div className="status-line"><Puzzle size={18}/><div><strong>Unpacked build available</strong><p>Installation is not claimed until you load and verify it in Chrome.</p></div></div><ol className="install-list"><li>Open <code>chrome://extensions</code></li><li>Enable Developer mode</li><li>Choose Load unpacked</li><li>Select the extension build folder</li><li>Pin DeepGuardAI and verify backend connectivity</li></ol></Card><Card title="Build location"><code>./extension/build</code><p className="notice">The extension sends only authorized microphone or tab audio to the local backend.</p><div className="button-row"><button className="button primary" onClick={()=>downloadJson('deepguard-extension-settings.json',{backend:'http://127.0.0.1:8080',capture:'explicit-consent-only'})}>Download settings</button></div></Card></div></Page>
}

function Landing(){
  const navigate=useNavigate()
  const { t } = useLocalization()
  return translateNode(<div className="landing"><div className="landing-glow"/><div className="landing-copy"><span className="eyebrow"><Shield size={15}/> Authorized media verification</span><h1>Trust what you see.<br/><em>Verify what you hear.</em></h1><p>Detect suspicious synthetic media with local-first audio, video, speaker, lip-sync and scam evidence.</p><div className="landing-actions"><button className="button primary large" onClick={()=>navigate('/monitor')}><Mic size={17}/> Start live monitoring</button><button className="button large" onClick={()=>navigate('/audio')}>Analyze audio</button></div><div className="trust-row"><span><LockKeyhole size={15}/> Local processing</span><span><Shield size={15}/> Consent required</span><span><Activity size={15}/> No probability claims</span></div></div><div className="landing-orb"><div className="orb-ring ring-one"/><div className="orb-ring ring-two"/><div className="orb-core"><Shield size={48}/><strong>AI evidence</strong><span>Human review required</span></div></div></div>, t)
}

function Privacy(){
  const [consent,setConsent]=useState(localStorage.getItem('deepguard-consent')==='true')
  const [liveRetention,setLiveRetention]=useState(localStorage.getItem('deepguard-retain-live-media')==='true')
  const [privacy,setPrivacy]=useState<AnyResult|null>(null)
  useEffect(()=>{api.get('/privacy/status').then(setPrivacy).catch(()=>setPrivacy(null))},[])
  async function updatePrivacy(field:string,value:boolean|number){
    try{const next=await api.patch('/privacy/status',JSON.stringify({[field]:value}),{'Content-Type':'application/json'});setPrivacy(next)}catch{}
  }
  function update(value:boolean){setConsent(value);localStorage.setItem('deepguard-consent',String(value))}
  function updateLiveRetention(value:boolean){setLiveRetention(value);localStorage.setItem('deepguard-retain-live-media',String(value))}
  function deleteHistory(){localStorage.removeItem('deepguard-history')}
  return <Page title="Privacy and consent" subtitle="Local-first, participant-controlled analysis"><div className="two-column"><Card title="Participant consent"><p>Microphone and reference voice analysis require explicit consent. Consent is not stored as a substitute for authorization.</p><label className="checkbox"><input type="checkbox" checked={consent} onChange={e=>update(e.target.checked)} /> I consent to local DeepGuardAI analysis.</label></Card><Card title="Privacy Mode"><label className="checkbox"><input type="checkbox" checked={privacy?.privacy_mode!==false} onChange={e=>updatePrivacy('privacy_mode',e.target.checked)} /> Privacy Mode enabled</label><label className="checkbox"><input type="checkbox" checked={!!privacy?.retain_media} onChange={e=>updatePrivacy('retain_media',e.target.checked)} /> Save original uploads separately</label><label className="checkbox"><input type="checkbox" checked={liveRetention} onChange={e=>updateLiveRetention(e.target.checked)} /> Save authorized live monitoring recordings separately</label><p className="notice">Local processing: {privacy?.local_processing?'Enabled':'Unknown'} · External transfer: {privacy?.external_transfer?'Enabled':'Disabled'} · Stored media: {privacy?.stored_media_bytes??0} bytes</p></Card></div><Card title="Data controls"><div className="privacy-row"><div><strong>Browser analysis history</strong><p>Stored in SQLite and browser metadata only.</p></div><button className="button danger" onClick={deleteHistory}>Delete browser metadata</button></div></Card></Page>
}

function SettingsPage(){
  const { locale, setLocale, t } = useLocalization()
  const [retention,setRetention]=useState('No retention')
  return <Page title="Settings" subtitle="Local interface preferences"><div className="two-column"><Card title="Interface"><label className="field">{t('Language')}<select value={locale} onChange={e=>setLocale(e.target.value as Locale)}><option value="en">English</option><option value="hi">हिन्दी</option><option value="te">తెలుగు</option></select></label><label className="field">Raw recording retention<select value={retention} onChange={e=>setRetention(e.target.value)}><option>No retention</option></select></label></Card><Card title="Privacy"><p className="notice">Current backend configuration is local-only. No paid APIs or external media uploads are configured.</p></Card></div></Page>
}

function Help(){
  const items=[
    ['How should I interpret a score?','Scores are uncalibrated model outputs, not verified probabilities. Use trusted out-of-band verification.'],
    ['When should I use live monitoring?','Only with explicit participant consent and in an authorized monitoring session.'],
    ['Does speaker comparison prove identity?','No. It measures embedding similarity and may vary by audio quality or language.'],
    ['What is missing in Accuracy & Benchmarks?','Approved labeled datasets have not been evaluated, so metrics remain pending.'],
  ]
  return <Page title="Help center" subtitle="A beginner-friendly guide to evidence"><div className="help-list">{items.map(([q,a])=><details key={q}><summary>{q}</summary><p>{a}</p></details>)}</div></Page>
}

export default function App(){
  return <LocalizationProvider><BrowserRouter><Shell/></BrowserRouter></LocalizationProvider>
}


