import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import App, { POLL_INTERVAL_MS } from './App'
import type { DocumentDetail, DocumentList, PageDetail, SearchResponse } from './api'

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

const detail: DocumentDetail = {
  id: 1,
  name: 'algebra.pdf',
  status: 'ready',
  error: null,
  page_count: 2,
  pages: [
    { id: 6, page_number: 1, status: 'ready', thumbnail_url: '/api/pages/6/image' },
    { id: 7, page_number: 2, status: 'ready', thumbnail_url: '/api/pages/7/image' },
  ],
}

const page: PageDetail = {
  id: 7,
  document_id: 1,
  document_name: 'algebra.pdf',
  page_number: 2,
  status: 'ready',
  error: null,
  image_url: '/api/pages/7/image',
  width: 1240,
  height: 1754,
  transcript: 'Eigenvalues\nThe roots of det(A - λI) = 0',
  spans: [],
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
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  window.location.hash = ''
})

test('lists documents with their status and shows search results', async () => {
  stubApi({ '/api/documents': () => ready, '/api/search': () => hits })

  render(<App />)

  expect(await screen.findByText('algebra.pdf')).toBeTruthy()
  expect(screen.getByText('ready').className).toContain('status-ready')
  expect(screen.getByRole('link', { name: 'download' }).getAttribute('href')).toBe(
    '/api/documents/1/original',
  )

  fireEvent.change(screen.getByLabelText('Search query'), { target: { value: 'eigen' } })
  fireEvent.submit(screen.getByRole('search'))

  expect(await screen.findByText('Eigenvalues and eigenvectors')).toBeTruthy()
  expect(screen.getByText('page 2')).toBeTruthy()
  expect(screen.getByText('0.85')).toBeTruthy()
  expect(
    screen.getByRole('link', { name: /Eigenvalues and eigenvectors/ }).getAttribute('href'),
  ).toBe('#/pages/7')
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

test('the page route shows the image, transcript, neighbours and the original download', async () => {
  stubApi({
    '/api/documents': () => ready,
    '/api/documents/1': () => detail,
    '/api/pages/7': () => page,
  })

  render(<App />)
  await act(async () => {
    window.location.hash = '#/pages/7'
  })

  expect(await screen.findByText('page 2 of 2')).toBeTruthy()
  expect(screen.getByText('The roots of det(A - λI) = 0', { exact: false })).toBeTruthy()
  expect(screen.getByRole('img', { name: 'algebra.pdf, page 2' }).getAttribute('src')).toBe(
    '/api/pages/7/image',
  )
  expect(screen.getByRole('link', { name: 'previous' }).getAttribute('href')).toBe('#/pages/6')
  expect(screen.queryByRole('link', { name: 'next' })).toBeNull()
  expect(screen.getByRole('link', { name: 'All pages' }).getAttribute('href')).toBe('#/documents/1')
  expect(screen.getByRole('link', { name: 'Download original' }).getAttribute('href')).toBe(
    '/api/documents/1/original',
  )
  // The home screen is hidden, so its search form is out of the accessibility tree.
  expect(screen.queryByRole('search')).toBeNull()

  await act(async () => {
    window.location.hash = '#/'
  })
  expect(await screen.findByRole('search')).toBeTruthy()
})

function stubDocumentsWithDelete(deleteStatus: number, deleteBody: unknown = null) {
  let listed: DocumentList = ready
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === 'DELETE') {
      if (deleteStatus === 204) listed = { documents: [] }
      return Promise.resolve(
        deleteBody === null
          ? new Response(null, { status: deleteStatus })
          : new Response(JSON.stringify(deleteBody), {
              status: deleteStatus,
              headers: { 'Content-Type': 'application/json' },
            }),
      )
    }
    if (url === '/api/documents') return Promise.resolve(jsonResponse(listed))
    if (url === '/api/documents/1') return Promise.resolve(jsonResponse(detail))
    throw new Error(`unexpected request ${url}`)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

test('delete asks first, removes the document and refreshes the list', async () => {
  const fetchMock = stubDocumentsWithDelete(204)
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)

  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Delete algebra.pdf' }))

  expect(await screen.findByText('No documents yet.')).toBeTruthy()
  expect(confirm).toHaveBeenCalledWith(expect.stringContaining('Delete algebra.pdf?'))
  expect(fetchMock).toHaveBeenCalledWith('/api/documents/1', { method: 'DELETE' })
})

test('declining the confirmation sends nothing', async () => {
  const fetchMock = stubDocumentsWithDelete(204)
  vi.spyOn(window, 'confirm').mockReturnValue(false)

  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Delete algebra.pdf' }))

  expect(screen.getByText('algebra.pdf')).toBeTruthy()
  expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false)
})

test('a refused delete shows the reason and keeps the document', async () => {
  stubDocumentsWithDelete(409, { detail: 'algebra.pdf is still processing; try again when done' })
  vi.spyOn(window, 'confirm').mockReturnValue(true)

  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: 'Delete algebra.pdf' }))

  expect(
    await screen.findByText(
      'Could not delete algebra.pdf: algebra.pdf is still processing; try again when done',
    ),
  ).toBeTruthy()
  expect(screen.getByText('algebra.pdf')).toBeTruthy()
})

test('delete is disabled while a document is processing', async () => {
  stubApi({
    '/api/documents': () => ({ documents: [{ ...ready.documents[0], status: 'processing' }] }),
  })

  render(<App />)

  const button = await screen.findByRole('button', { name: 'Delete algebra.pdf' })
  expect((button as HTMLButtonElement).disabled).toBe(true)
})

test('a document name opens the document view with every page', async () => {
  const withFailure: DocumentDetail = {
    ...detail,
    pages: [detail.pages[0], { ...detail.pages[1], status: 'failed' }],
  }
  stubApi({ '/api/documents': () => ready, '/api/documents/1': () => withFailure })

  render(<App />)
  const name = await screen.findByRole('link', { name: 'algebra.pdf' })
  expect(name.getAttribute('href')).toBe('#/documents/1')
  await act(async () => {
    window.location.hash = '#/documents/1'
  })

  expect(await screen.findByRole('heading', { name: 'algebra.pdf' })).toBeTruthy()
  expect(screen.getByText('2 pages')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Page 1' }).getAttribute('href')).toBe('#/pages/6')
  expect(
    screen.getByRole('link', { name: 'Page 2, recognition failed' }).getAttribute('href'),
  ).toBe('#/pages/7')
  expect(screen.getByRole('link', { name: 'Download original' }).getAttribute('href')).toBe(
    '/api/documents/1/original',
  )
  expect(screen.queryByRole('search')).toBeNull()
})

test('deleting from the document view returns to the list', async () => {
  stubDocumentsWithDelete(204)
  vi.spyOn(window, 'confirm').mockReturnValue(true)

  render(<App />)
  await act(async () => {
    window.location.hash = '#/documents/1'
  })
  fireEvent.click(await screen.findByRole('button', { name: 'Delete algebra.pdf' }))

  expect(await screen.findByText('No documents yet.')).toBeTruthy()
  expect(window.location.hash).toBe('#/')
})

test('the document view polls while the document is processing', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  let current: DocumentDetail = { ...detail, status: 'processing', page_count: null, pages: [] }
  stubApi({ '/api/documents': () => ready, '/api/documents/1': () => current })

  render(<App />)
  await act(async () => {
    window.location.hash = '#/documents/1'
  })
  expect(await screen.findByText('Pages appear here as they are rendered.')).toBeTruthy()
  expect(
    (screen.getByRole('button', { name: 'Delete algebra.pdf' }) as HTMLButtonElement).disabled,
  ).toBe(true)

  current = detail
  await act(async () => {
    await vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS)
  })

  expect(await screen.findByRole('link', { name: 'Page 2' })).toBeTruthy()
})
