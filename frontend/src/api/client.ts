// Thin fetch wrappers over the API, typed with the generated schema.
import type { DocumentList, SearchResponse, UploadAccepted } from './index'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) {
    throw new ApiError(response.status, await errorMessage(response))
  }
  return (await response.json()) as T
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
  } catch {
    // not JSON
  }
  return `${response.status} ${response.statusText}`
}

export function uploadDocument(file: File): Promise<UploadAccepted> {
  const body = new FormData()
  body.append('file', file)
  return request('/api/documents', { method: 'POST', body })
}

export function listDocuments(): Promise<DocumentList> {
  return request('/api/documents')
}

export function search(q: string, limit = 20): Promise<SearchResponse> {
  const params = new URLSearchParams({ q, limit: String(limit) })
  return request(`/api/search?${params}`)
}
