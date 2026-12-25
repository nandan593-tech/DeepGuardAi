export const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8080')
  .replace(/\/$/, '')
export const WS_BASE = API_BASE.replace(/^http/, 'ws')

export class ApiError extends Error {
  status: number
  code?: string

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

async function request(path: string, options: RequestInit = {}) {
  let lastError: unknown = null
  for (let attempt = 0; attempt < 2; attempt++) {
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 120_000)
    try {
      const response = await fetch(`${API_BASE}${path}`, {
        ...options,
        signal: controller.signal,
      })
      if (!response.ok) {
        let detail: unknown = null
        try {
          detail = await response.json()
        } catch {
          detail = null
        }
        if (typeof detail === 'object' && detail !== null && 'detail' in detail) {
          throw new ApiError(
            typeof (detail as any).detail === 'object'
              ? (detail as any).detail.message ?? JSON.stringify((detail as any).detail)
              : String((detail as any).detail),
            response.status,
            typeof (detail as any).detail === 'object'
              ? (detail as any).detail.code
              : undefined,
          )
        }
        throw new ApiError(`Request failed (${response.status})`, response.status)
      }
      return await response.json()
    } catch (error) {
      if (error instanceof ApiError) throw error
      lastError = error
      if (attempt === 0 && (options.method ?? 'GET').toUpperCase() === 'GET') {
        await new Promise(resolve => window.setTimeout(resolve, 500))
      }
    } finally {
      window.clearTimeout(timeout)
    }
  }
  if (lastError instanceof ApiError) throw lastError
  throw new Error(
    lastError instanceof Error
      ? `Could not reach the local backend: ${lastError.message}`
      : 'Could not reach the local backend.',
  )
}

function postFormWithProgress<T>(
  path: string,
  form: FormData,
  onProgress: (progress: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}${path}`)
    xhr.timeout = 240_000
    xhr.upload.onprogress = event => {
      if (event.lengthComputable && event.total > 0) {
        onProgress(Math.round(event.loaded / event.total * 100))
      }
    }
    xhr.onload = () => {
      let payload: unknown
      try {
        payload = JSON.parse(xhr.responseText)
      } catch {
        payload = null
      }
      if (xhr.status < 200 || xhr.status >= 300) {
        const detail = typeof payload === 'object' && payload !== null && 'detail' in payload
          ? (payload as { detail: unknown }).detail
          : null
        const message = typeof detail === 'object' && detail !== null && 'message' in detail
          ? String((detail as { message: unknown }).message)
          : detail === null
            ? `Request failed (${xhr.status})`
            : String(detail)
        const code = typeof detail === 'object' && detail !== null && 'code' in detail
          ? String((detail as { code: unknown }).code)
          : undefined
        reject(new ApiError(message, xhr.status, code))
        return
      }
      if (payload === null) {
        reject(new Error('The local backend returned an invalid JSON response.'))
        return
      }
      resolve(payload as T)
    }
    xhr.onerror = () => reject(
      new Error('Could not reach the local backend: Failed to fetch'),
    )
    xhr.ontimeout = () => reject(
      new Error('Lip-sync analysis timed out after 240 seconds. Check backend health before retrying.'),
    )
    xhr.send(form)
  })
}

export const api = {
  get: (path: string) => request(path),
  post: (path: string, body: RequestInit['body'], headers?: HeadersInit) =>
    request(path, { method: 'POST', body, headers }),
  patch: (path: string, body: RequestInit['body'], headers?: HeadersInit) =>
    request(path, { method: 'PATCH', body, headers }),
  delete: (path: string) => request(path, { method: 'DELETE' }),
  upload: (path: string, file: File, extra?: Record<string, string | boolean>) => {
    const form = new FormData()
    Object.entries(extra ?? {}).forEach(([key, value]) => form.append(key, String(value)))
    form.append('file', file)
    return request(path, { method: 'POST', body: form })
  },
  postFormWithProgress: postFormWithProgress,
}
