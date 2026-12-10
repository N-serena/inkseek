import { useEffect } from 'react'

export const POLL_INTERVAL_MS = 2000

/** Call `tick` every POLL_INTERVAL_MS while `active` is true. Pass a stable `tick`. */
export function usePolling(active: boolean, tick: () => unknown): void {
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => void tick(), POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [active, tick])
}
