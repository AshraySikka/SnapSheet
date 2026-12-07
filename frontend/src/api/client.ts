/**
 * Small typed fetch client. Auth is the HTTP-only session cookie, so nothing
 * is kept in localStorage. Unsafe requests carry the CSRF token header.
 */

export class ApiError extends Error {
  status: number
  code: string
  data: unknown

  constructor(status: number, code: string, message: string, data?: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.data = data
  }
}

const FALLBACK: Record<number, string> = {
  0: 'Could not reach the server. Check your connection and try again.',
  401: 'Please sign in.',
  403: 'You do not have access to that.',
  404: 'Not found.',
  413: 'That file is too big.',
  429: 'Too many tries. Wait a moment and try again.',
  500: 'Something went wrong on our side. Try again.',
  502: 'The server could not finish that. Try again.',
  503: 'That service is not available right now.',
}

function readCookie(name: string): string | null {
  const part = document.cookie.split('; ').find((item) => item.startsWith(`${name}=`))
  return part ? decodeURIComponent(part.slice(name.length + 1)) : null
}

let csrfRequest: Promise<void> | null = null

export async function ensureCsrf(): Promise<void> {
  if (readCookie('csrftoken')) return
  if (!csrfRequest) {
    csrfRequest = fetch('/api/auth/csrf/', { credentials: 'same-origin' })
      .then(() => undefined)
      .finally(() => {
        csrfRequest = null
      })
  }
  await csrfRequest
}

interface Options {
  method?: string
  json?: unknown
  form?: FormData
  signal?: AbortSignal
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const method = options.method ?? (options.json !== undefined || options.form ? 'POST' : 'GET')
  const headers: Record<string, string> = { Accept: 'application/json' }
  let body: BodyInit | undefined
  if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.json)
  } else if (options.form) {
    body = options.form
  }
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    await ensureCsrf()
    headers['X-CSRFToken'] = readCookie('csrftoken') ?? ''
  }

  let response: Response
  try {
    response = await fetch(path, { method, headers, body, credentials: 'same-origin', signal: options.signal })
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error
    throw new ApiError(0, 'network', FALLBACK[0])
  }
  if (response.status === 204) return undefined as T

  const isJson = (response.headers.get('content-type') ?? '').includes('application/json')
  const data: unknown = isJson ? await response.json().catch(() => null) : null
  if (!response.ok) {
    const info = (data ?? {}) as { detail?: string; code?: string }
    if (response.status === 401) window.dispatchEvent(new CustomEvent('snapsheet:signed-out'))
    throw new ApiError(
      response.status,
      info.code ?? `http_${response.status}`,
      info.detail ?? FALLBACK[response.status] ?? `Request failed (${response.status}).`,
      data,
    )
  }
  return data as T
}

/** Download a file through fetch so errors show as messages, not broken files. */
export async function downloadFile(path: string): Promise<void> {
  let response: Response
  try {
    response = await fetch(path, { credentials: 'same-origin' })
  } catch {
    throw new ApiError(0, 'network', FALLBACK[0])
  }
  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as { detail?: string; code?: string } | null
    throw new ApiError(response.status, data?.code ?? 'error', data?.detail ?? FALLBACK[response.status] ?? 'Download failed.', data)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('content-disposition') ?? ''
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)
  const name = match ? decodeURIComponent(match[1]) : 'snapsheet.xlsx'
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000)
}

export function errorMessage(error: unknown, fallback = 'Something went wrong. Try again.'): string {
  if (error instanceof ApiError) return error.message
  return fallback
}
