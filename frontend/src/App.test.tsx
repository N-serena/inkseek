import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import App, { POLL_INTERVAL_MS } from './App'
import type { DocumentList, SearchResponse } from './api'

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
}

const ready: DocumentList = {
  documents: [
    {
      id: 1,
      name: 'algebra.pdf',
      status: 'ready',
      page_count: 2,
      uploaded_at: '2026-12-05T10:00:00Z',
    },
  ],
}

const hits: SearchResponse = {
  results: [
    {
      page_id: 7,
      document_id: 1,
      document_name: 'algebra.pdf',
      page_number: 2,
      score: 0.85,
      snippet: 'Eigenvalues and eigenvectors',
      thumbnail_url: '/api/pages/7/image',
    },
  ],
}

function stubApi(responses: Record<string, () => unknown>) {
  const fetchMock = vi.fn((url: string) => {
    const path = url.split('?')[0]
    const body = responses[path]
    if (!body) throw new Error(`unexpected request ${url}`)
    return Promise.resolve(jsonResponse(body()))
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

test('lists documents with their status and shows search results', async () => {
  stubApi({ '/api/documents': () => ready, '/api/search': () => hits })

  render(<App />)

  expect(await screen.findByText('algebra.pdf')).toBeTruthy()
  expect(screen.getByText('ready').className).toContain('status-ready')

  fireEvent.change(screen.getByLabelText('Search query'), { target: { value: 'eigen' } })
  fireEvent.submit(screen.getByRole('search'))

  expect(await screen.findByText('Eigenvalues and eigenvectors')).toBeTruthy()
  expect(screen.getByText('page 2')).toBeTruthy()
  expect(screen.getByText('0.85')).toBeTruthy()
})

test('polls while a document is processing and stops once it is ready', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  let status: 'processing' | 'ready' = 'processing'
  const fetchMock = stubApi({
    '/api/documents': () => ({
      documents: [{ ...ready.documents[0], status }],
    }),
  })

  render(<App />)
  await act(async () => {})
  expect(screen.getByText('processing')).toBeTruthy()
  expect(fetchMock).toHaveBeenCalledTimes(1)

  status = 'ready'
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS)
  })
  await act(async () => {})
  expect(screen.getByText('ready')).toBeTruthy()
  expect(fetchMock).toHaveBeenCalledTimes(2)

  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS * 3)
  })
  expect(fetchMock).toHaveBeenCalledTimes(2)
})
