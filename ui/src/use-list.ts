import { useEffect, useRef, useState } from 'react'
import { api, type Listing } from './api'

export function useList(route: string | undefined, refresh: number) {
  const [data, setData] = useState<Listing>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(Boolean(route))
  const paginationRequest = useRef<AbortController | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    setLoading(Boolean(route))
    setData(undefined)
    if (route) api<Listing>(route, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => { controller.abort(); paginationRequest.current?.abort() }
  }, [route, refresh])
  const more = async () => {
    if (!data?.next_cursor || !route) return
    paginationRequest.current?.abort()
    const controller = new AbortController()
    paginationRequest.current = controller
    setLoading(true)
    try {
      const additional = await api<Listing>(route + (route.includes('?') ? '&' : '?') + 'cursor=' + encodeURIComponent(data.next_cursor),
        { signal: controller.signal })
      if (!controller.signal.aborted) setData(previous => ({ ...additional, items: [...previous?.items ?? [], ...additional.items] }))
    } catch (reason) { if (!controller.signal.aborted) setError((reason as Error).message) }
    finally { if (!controller.signal.aborted) setLoading(false) }
  }
  return { data, error, loading, more }
}
