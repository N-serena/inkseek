import { afterEach, expect, test, vi } from 'vitest'

import { ApiError, listDocuments, search, uploadDocument } from './client'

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

test('an error response becomes an ApiError carrying the detail', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'not a PDF' }, 415)))

  await expect(listDocuments()).rejects.toMatchObject(
    new ApiError(415, 'not a PDF') as unknown as Record<string, unknown>,
  )
})
