import { api, downloadFile } from './client'
import type { CheckOptions, Page, RecordDetail, RecordStatus, RecordSummary, SheetData, SheetTypeDef, User } from './types'

export const authApi = {
  me: () => api<{ user: User | null }>('/api/auth/me/'),
  login: (email: string, password: string) => api<{ user: User }>('/api/auth/login/', { json: { email, password } }),
  register: (email: string, password: string) => api<{ user: User }>('/api/auth/register/', { json: { email, password } }),
  logout: () => api<void>('/api/auth/logout/', { method: 'POST' }),
}

export interface RecordFilters {
  q?: string
  sheet_type?: string
  date_from?: string
  date_to?: string
  status?: RecordStatus
  page?: number
  page_size?: number
}

function query(filters: RecordFilters): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
  }
  const text = params.toString()
  return text ? `?${text}` : ''
}

export interface RecordPatch {
  data?: SheetData
  title?: string
  check_options?: CheckOptions
}

export const recordsApi = {
  sheetTypes: () => api<SheetTypeDef[]>('/api/sheet-types/'),
  list: (filters: RecordFilters) => api<Page<RecordSummary>>(`/api/records/${query(filters)}`),
  get: (id: string) => api<RecordDetail>(`/api/records/${id}/`),
  upload: (sheetType: string, file: File, rotation: number) => {
    const form = new FormData()
    form.append('sheet_type', sheetType)
    form.append('image', file)
    form.append('rotation', String(rotation))
    return api<RecordDetail>('/api/records/', { form })
  },
  sample: (sheetType: string) => api<RecordDetail>('/api/records/sample/', { json: { sheet_type: sheetType } }),
  extract: (id: string) => api<RecordDetail>(`/api/records/${id}/extract/`, { method: 'POST' }),
  manual: (id: string) => api<RecordDetail>(`/api/records/${id}/manual/`, { method: 'POST' }),
  update: (id: string, patch: RecordPatch) => api<RecordDetail>(`/api/records/${id}/`, { method: 'PATCH', json: patch }),
  approve: (id: string, body: { acknowledge_issues: boolean; override_note: string }) =>
    api<RecordDetail>(`/api/records/${id}/approve/`, { json: body }),
  remove: (id: string) => api<void>(`/api/records/${id}/`, { method: 'DELETE' }),
  exportOne: (id: string) => downloadFile(`/api/records/${id}/export/`),
  exportFiltered: (filters: RecordFilters) => downloadFile(`/api/records/export/${query(filters)}`),
}
