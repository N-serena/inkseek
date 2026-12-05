// The URL hash picks the screen, so a result can open in a new tab and the back button works.
import { useEffect, useState } from 'react'

export type Route = { kind: 'home' } | { kind: 'page'; pageId: number }

export function pageHref(pageId: number): string {
  return `#/pages/${pageId}`
}

export function parseRoute(hash: string): Route {
  const match = /^#\/pages\/(\d+)$/.exec(hash)
  return match ? { kind: 'page', pageId: Number(match[1]) } : { kind: 'home' }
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
