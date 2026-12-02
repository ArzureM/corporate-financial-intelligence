import { useEffect, useState } from 'react'

export const DATE = 'Fiscal Period End'
export type Cell = string | number | null | undefined
export type Row = Record<string, Cell>
export type Company = { ticker: string; name: string; cik: string }
export type Ratios = { definitions: Record<string, Record<string, string>>; history: Row[] }
export type Forecast = { forecasts: Row[]; backtesting: Row[]; holdout: Row[]; details: Row[]; point_in_time: boolean }
type Fact = { derived: boolean; formula?: string; tag?: string; filed?: string; accession?: string; start?: string; filing_url?: string }
export type Quality = {
  source_origin: string | null
  source_mode: string | null
  predecessor?: { cik: string; effective: string; filing_url: string; name: string } | null
  cik: string; industry_profile: string; coverage: string; has_archived_reconciliation: boolean;
  periods: number; source: string; source_url: string; completeness: number; missing_values: number
  accounting_checks_passed: number; accounting_checks_failed: number; accounting_checks_unknown: number
  independently_verified: boolean
  archived_reconciliation: { matched: number; differences: number; missing_baseline: number }
  captured_reconciliation?: { reported_matches: number; derived_matches: number; missing_baseline: number; differences: Row[] }
  fetched_at: string | null
  period_details: { date: string; missing: string[]; equation: string; provenance: Record<string, Fact> }[]
}

export const companyPath = (ticker: string, resource: string) => '/api/company/' + encodeURIComponent(ticker) + (resource ? '/' + resource : '')
export const reportPath = (ticker: string, kind: string, years = 10) => companyPath(ticker, 'reports/' + kind + '.csv?years=' + years)
const apiBase = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '')
export const apiUrl = (path: string) => apiBase + path

type Result<T> = { data?: T; error?: string; loading: boolean }
export function useApi<T>(url: string | null): Result<T> {
  const [result, setResult] = useState<Result<T> & { url: string }>({ url: '', loading: true })

  useEffect(() => {
    if (url === null) return
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort('timeout'), apiBase ? 80000 : 35000)
    async function load() {
      try {
        const response = await fetch(apiUrl(url!), { signal: controller.signal })
        if (!response.ok) {
          if (response.status === 429 && apiBase) throw new Error('The API request limit was reached. Try again shortly.')
          if (response.status >= 500 && apiBase && !response.headers.get('content-type')?.includes('application/json')) {
            throw new Error('The financial service may be starting or temporarily unavailable. Try again shortly.')
          }
          const payload = await response.json().catch(() => ({}))
          throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Request failed (' + response.status + ').')
        }
        const data = await response.json() as T
        if (!controller.signal.aborted) setResult({ url: url!, data, loading: false })
      } catch (error) {
        if (controller.signal.reason === 'timeout') setResult({
          url: url!, error: apiBase ? 'The financial service is taking longer than expected. Try again shortly.' : 'The request timed out.', loading: false,
        })
        else if (!controller.signal.aborted) setResult({
          url: url!, loading: false, error: (error instanceof TypeError || error instanceof SyntaxError) && apiBase
            ? 'Unable to load data from the financial service. Check your connection and try again.'
            : error instanceof Error ? error.message : 'Unable to load data.',
        })
      } finally {
        window.clearTimeout(timeout)
      }
    }
    void load()
    return () => { window.clearTimeout(timeout); controller.abort() }
  }, [url])

  if (!url) return { loading: false }
  return result.url === url ? result : { loading: true }
}


export function useCompanySearch(query: string, open: boolean) {
  const input = open ? query.trim() : ''
  const [debounced, setDebounced] = useState('')
  useEffect(() => {
    const timeout = window.setTimeout(() => setDebounced(input), 225)
    return () => window.clearTimeout(timeout)
  }, [input])
  const result = useApi<Company[]>(input && input === debounced
    ? '/api/companies/search?q=' + encodeURIComponent(input) : null)
  return input !== debounced && input ? { loading: true } : result
}
