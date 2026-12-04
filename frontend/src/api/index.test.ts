import { expect, test } from 'vitest'

import type { DocumentStatus, SearchResponse } from './index'

// Compile-time check that the generated types carry the contract's shapes.
const example: SearchResponse = {
  results: [
    {
      page_id: 2,
      document_id: 1,
      document_name: 'linear-algebra.pdf',
      page_number: 2,
      score: 0.92,
      snippet: 'eigenvalues',
      thumbnail_url: '/api/pages/2/image',
    },
  ],
}

const statuses: DocumentStatus[] = ['queued', 'processing', 'ready', 'failed']

test('generated types describe the API contract', () => {
  expect(example.results[0].page_id).toBe(2)
  expect(statuses).toHaveLength(4)
})
