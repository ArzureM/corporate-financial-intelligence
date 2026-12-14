import { createContext, useCallback, useContext } from 'react'

type Source = { ticker: string; cik: string; revision: string; changed: () => void }
export const SourceContext = createContext<Source | null>(null)
export const revisionHeader = 'X-CFIE-Revision'

export class SourceChanged extends Error {
  constructor() { super('Financial source changed. Refresh the company before continuing.') }
}

export async function sourceFetch(url: string, revision?: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers)
  if (revision) headers.set(revisionHeader, revision)
  const response = await fetch(url, { ...options, headers, cache: 'no-store' })
  if (response.status === 409 || (revision && response.ok && response.headers.get(revisionHeader) !== revision)) {
    await response.body?.cancel()
    throw new SourceChanged()
  }
  return response
}

export function useSourceFetch() {
  const source = useContext(SourceContext)
  return useCallback(async (url: string, options: RequestInit = {}) => {
    try {
      return await sourceFetch(url, source?.revision, options)
    } catch (error) {
      if (error instanceof SourceChanged && !options.signal?.aborted) source?.changed()
      throw error
    }
  }, [source])
}
