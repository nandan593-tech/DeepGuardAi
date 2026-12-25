import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from './api'

type JobStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'

function readWorkspace(): Record<string, any> {
  const serialized = localStorage.getItem('deepguard-workspace')
  if (!serialized) return {}
  try {
    const saved: unknown = JSON.parse(serialized)
    return typeof saved === 'object' && saved !== null
      ? saved as Record<string, any>
      : {}
  } catch {
    localStorage.removeItem('deepguard-workspace')
    return {}
  }
}

export type AnalysisJob = {
  id: string
  type: 'audio' | 'video' | 'transcription'
  filename: string
  status: JobStatus
  progress: number | null
  result: Record<string, any> | null
  error: string | null
  startedAt: string
  endedAt: string | null
}

type WorkspaceState = {
  audioFile: File | null
  videoFile: File | null
  transcriptionFile: File | null
  audioResult: Record<string, any> | null
  videoResult: Record<string, any> | null
  videoAttribution: Record<string, any> | null
  transcriptionResult: Record<string, any> | null
  jobs: AnalysisJob[]
  setAudioFile: (file: File | null) => void
  setVideoFile: (file: File | null) => void
  setTranscriptionFile: (file: File | null) => void
  setAudioResult: (result: Record<string, any> | null) => void
  setVideoResult: (result: Record<string, any> | null) => void
  setVideoAttribution: (result: Record<string, any> | null) => void
  setTranscriptionResult: (result: Record<string, any> | null) => void
  clearAudio: () => void
  clearVideo: () => void
  clearTranscription: () => void
  clearAnalysisResults: () => void
  startAudio: (saveOriginal: boolean) => Promise<AnalysisJob>
  startVideo: (saveOriginal: boolean, analysisDepth?: string) => Promise<AnalysisJob>
  startTranscription: (retainTranscript: boolean) => Promise<AnalysisJob>
  cancelJob: (id: string) => void
  retryJob: (id: string) => Promise<void>
}

const WorkspaceContext = createContext<WorkspaceState | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [restored] = useState(readWorkspace)
  const [audioFile, setAudioFileState] = useState<File | null>(null)
  const [videoFile, setVideoFileState] = useState<File | null>(null)
  const [transcriptionFile, setTranscriptionFileState] = useState<File | null>(null)
  const [audioResult, setAudioResultState] = useState<Record<string, any> | null>(() => restored.audioResult ?? null)
  const [videoResult, setVideoResultState] = useState<Record<string, any> | null>(() => restored.videoResult ?? null)
  const [videoAttribution, setVideoAttributionState] = useState<Record<string, any> | null>(null)
  const [transcriptionResult, setTranscriptionResultState] = useState<Record<string, any> | null>(
    () => restored.transcriptionRetained === true ? restored.transcriptionResult ?? null : null,
  )
  const [transcriptionRetained, setTranscriptionRetained] = useState(
    () => restored.transcriptionRetained === true,
  )
  const [jobs, setJobs] = useState<AnalysisJob[]>([])
  const jobAbortRef = useRef<Map<string, AbortController>>(new Map())

  useEffect(() => {
    const saved: Record<string, unknown> = {
      audioResult,
      videoResult,
    }
    if (transcriptionRetained && transcriptionResult) {
      saved.transcriptionRetained = true
      saved.transcriptionResult = transcriptionResult
    }
    localStorage.setItem('deepguard-workspace', JSON.stringify(saved))
  }, [audioResult, videoResult, transcriptionResult, transcriptionRetained])

  function setAudioFile(file: File | null) {
    setAudioFileState(file)
  }

  function setVideoFile(file: File | null) {
    setVideoFileState(file)
  }

  function setTranscriptionFile(file: File | null) {
    setTranscriptionFileState(file)
  }

  function clearAudio() {
    setAudioFileState(null)
    setAudioResultState(null)
  }

  function clearVideo() {
    setVideoFileState(null)
    setVideoResultState(null)
    setVideoAttributionState(null)
  }

  function clearTranscription() {
    setTranscriptionFileState(null)
    setTranscriptionResultState(null)
    setTranscriptionRetained(false)
  }

  function clearAnalysisResults() {
    setAudioResultState(null)
    setVideoResultState(null)
    setTranscriptionResultState(null)
    setTranscriptionRetained(false)
    localStorage.removeItem('deepguard-workspace')
  }

  function setAudioResult(result: Record<string, any> | null) {
    setAudioResultState(result)
  }

  function setVideoResult(result: Record<string, any> | null) {
    setVideoResultState(result)
  }

  function setVideoAttribution(result: Record<string, any> | null) {
    setVideoAttributionState(result)
  }

  function setTranscriptionResult(result: Record<string, any> | null) {
    setTranscriptionResultState(result)
  }

  function makeJob(type: AnalysisJob['type'], filename: string): AnalysisJob {
    return {
      id: crypto.randomUUID(),
      type,
      filename,
      status: 'queued',
      progress: null,
      result: null,
      error: null,
      startedAt: new Date().toISOString(),
      endedAt: null,
    }
  }

  function updateJob(id: string, patch: Partial<AnalysisJob>) {
    setJobs(items => items.map(item => item.id === id ? { ...item, ...patch } : item))
  }

  async function startAudio(saveOriginal: boolean) {
    if (!audioFile) throw new Error('Select an audio file first')
    const job = makeJob('audio', audioFile.name)
    setJobs(items => [job, ...items])
    updateJob(job.id, { status: 'running' })
    try {
      await api.post('/analysis/jobs', JSON.stringify({
        analysis_type: 'audio',
        filename: audioFile.name,
      }), { 'Content-Type': 'application/json' })
    } catch (error) {
      console.error('Could not persist the audio analysis job.', error)
    }
    try {
      const response = await api.upload('/analyze/audio', audioFile, { save_original: saveOriginal })
      updateJob(job.id, {
        status: 'completed',
        progress: null,
        result: response,
        endedAt: new Date().toISOString(),
      })
      setAudioResultState(response)
      return { ...job, status: 'completed' as JobStatus, result: response }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Audio analysis failed'
      updateJob(job.id, {
        status: 'failed',
        error: message,
        endedAt: new Date().toISOString(),
      })
      throw error instanceof Error ? error : new Error(message)
    }
  }

  async function startVideo(saveOriginal: boolean, analysisDepth = 'standard') {
    if (!videoFile) throw new Error('Select a video file first')
    const job = makeJob('video', videoFile.name)
    setJobs(items => [job, ...items])
    updateJob(job.id, { status: 'running' })
    try {
      await api.post('/analysis/jobs', JSON.stringify({
        analysis_type: 'video',
        filename: videoFile.name,
      }), { 'Content-Type': 'application/json' })
    } catch (error) {
      console.error('Could not persist the video analysis job.', error)
    }
    try {
      const response = await api.upload('/analyze/video', videoFile, {
        save_original: saveOriginal,
        analysis_depth: analysisDepth,
      })
      updateJob(job.id, {
        status: 'completed',
        progress: null,
        result: response,
        endedAt: new Date().toISOString(),
      })
      setVideoResultState(response)
      return { ...job, status: 'completed' as JobStatus, result: response }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Video analysis failed'
      updateJob(job.id, {
        status: 'failed',
        error: message,
        endedAt: new Date().toISOString(),
      })
      throw error instanceof Error ? error : new Error(message)
    }
  }

  async function startTranscription(retainTranscript: boolean) {
    if (!transcriptionFile) throw new Error('Select a transcription audio file first')
    const job = makeJob('transcription', transcriptionFile.name)
    setJobs(items => [job, ...items])
    updateJob(job.id, { status: 'running' })
    try {
      await api.post('/analysis/jobs', JSON.stringify({
        analysis_type: 'transcription',
        filename: transcriptionFile.name,
      }), { 'Content-Type': 'application/json' })
    } catch (error) {
      console.error('Could not persist the transcription job.', error)
    }
    try {
      const response = await api.upload('/transcribe/audio', transcriptionFile, {
        retain_transcript: retainTranscript,
      })
      updateJob(job.id, {
        status: 'completed',
        result: response,
        endedAt: new Date().toISOString(),
      })
      setTranscriptionResultState(response)
      setTranscriptionRetained(retainTranscript)
      return { ...job, status: 'completed' as JobStatus, result: response }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Transcription failed'
      updateJob(job.id, { status: 'failed', error: message, endedAt: new Date().toISOString() })
      throw error instanceof Error ? error : new Error(message)
    }
  }

  function cancelJob(id: string) {
    jobAbortRef.current.get(id)?.abort()
    updateJob(id, { status: 'cancelled', endedAt: new Date().toISOString() })
  }

  async function retryJob(id: string) {
    const job = jobs.find(item => item.id === id)
    if (!job) return
    if (job.type === 'audio') await startAudio(false)
    if (job.type === 'video') await startVideo(false)
    if (job.type === 'transcription') await startTranscription(false)
  }

  const value: WorkspaceState = {
    audioFile,
    videoFile,
    transcriptionFile,
    audioResult,
    videoResult,
    videoAttribution,
    transcriptionResult,
    jobs,
    setAudioFile,
    setVideoFile,
    setTranscriptionFile,
    setAudioResult,
    setVideoResult,
    setVideoAttribution,
    setTranscriptionResult,
    clearAudio,
    clearVideo,
    clearTranscription,
    clearAnalysisResults,
    startAudio,
    startVideo,
    startTranscription,
    cancelJob,
    retryJob,
  }

  return (
    <WorkspaceContext.Provider value={value}>
      {children}
    </WorkspaceContext.Provider>
  )
}

export function useWorkspace() {
  const context = useContext(WorkspaceContext)
  if (!context) throw new Error('useWorkspace must be used inside WorkspaceProvider')
  return context
}
