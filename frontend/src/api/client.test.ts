import { afterEach, expect, test, vi } from 'vitest'

import {
  ApiError,
  deleteDocument,
  getPage,
  listDocuments,
  originalUrl,
  search,
  uploadDocument,
} from './client'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

test('search builds the query string and returns the parsed body', async () => {
  const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ results: [] }))
  vi.stubGlobal('fetch', fetchMock)

  const body = await search('second law', 5)

  expect(body.results).toEqual([])
  expect(fetchMock).toHaveBeenCalledWith('/api/search?q=second+law&limit=5', undefined)
})

test('uploadDocument posts the file as multipart form data', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue(
      jsonResponse({ id: 1, name: 'a.pdf', status: 'queued', page_count: null }, 202),
    )
  vi.stubGlobal('fetch', fetchMock)

  const accepted = await uploadDocument(new File([new Uint8Array([1])], 'a.pdf'))

  expect(accepted.status).toBe('queued')
  const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
  expect(url).toBe('/api/documents')
  expect(init.method).toBe('POST')
  expect((init.body as FormData).get('file')).toBeInstanceOf(File)
})

test('page and original URLs follow the contract', async () => {
  const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: 7 }))
  vi.stubGlobal('fetch', fetchMock)

  await getPage(7)

  expect(fetchMock).toHaveBeenCalledWith('/api/pages/7', undefined)
  expect(originalUrl(3)).toBe('/api/documents/3/original')
})

test('deleteDocument sends DELETE and accepts an empty 204', async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', fetchMock)

  await deleteDocument(3)

  expect(fetchMock).toHaveBeenCalledWith('/api/documents/3', { method: 'DELETE' })
})

test('deleteDocument rejects with the detail of a 409', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(jsonResponse({ detail: 'a.pdf is still processing' }, 409)),
  )

  await expect(deleteDocument(3)).rejects.toMatchObject(
    new ApiError(409, 'a.pdf is still processing') as unknown as Record<string, unknown>,
  )
})

test('an error response becomes an ApiError carrying the detail', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'not a PDF' }, 415)))

  await expect(listDocuments()).rejects.toMatchObject(
    new ApiError(415, 'not a PDF') as unknown as Record<string, unknown>,
  )
})
