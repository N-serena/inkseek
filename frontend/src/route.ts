// The URL hash picks the screen, so a result can open in a new tab and the back button works.
import { useEffect, useState } from 'react'

export type Route =
  { kind: 'home' } | { kind: 'page'; pageId: number } | { kind: 'document'; documentId: number }

export function pageHref(pageId: number): string {
  return `#/pages/${pageId}`
}

export function documentHref(documentId: number): string {
  return `#/documents/${documentId}`
}

export function parseRoute(hash: string): Route {
  const page = /^#\/pages\/(\d+)$/.exec(hash)
  if (page) return { kind: 'page', pageId: Number(page[1]) }
  const document = /^#\/documents\/(\d+)$/.exec(hash)
  if (document) return { kind: 'document', documentId: Number(document[1]) }
  return { kind: 'home' }
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash))
  useEffect(() => {
    const update = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return route
}
