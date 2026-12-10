import { expect, test } from 'vitest'

import { documentHref, pageHref, parseRoute } from './route'

test('parseRoute reads pages and documents and falls back to home', () => {
  expect(parseRoute(pageHref(7))).toEqual({ kind: 'page', pageId: 7 })
  expect(parseRoute(documentHref(3))).toEqual({ kind: 'document', documentId: 3 })
  expect(parseRoute('')).toEqual({ kind: 'home' })
  expect(parseRoute('#/')).toEqual({ kind: 'home' })
  expect(parseRoute('#/documents/abc')).toEqual({ kind: 'home' })
  expect(parseRoute('#/documents/3/extra')).toEqual({ kind: 'home' })
})
