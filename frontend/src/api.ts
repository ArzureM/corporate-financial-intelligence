import { useEffect, useState } from 'react'
import { requestJson } from './api-requests'

export const DATE = 'Fiscal Period End'
export type Cell = string | number | null | undefined
export type Row = Record<string, Cell>
export type Company = { ticker: string; name: string; cik: string }
export type Ratios = { definitions: Record<string, Record<string, string>>; history: Row[] }
export type Forecast = { forecasts: Row[]; backtesting: Row[]; holdout: Row[]; details: Row[]; point_in_time: boolean }
type Fact = { derived?: boolean; status?: string; reason?: string; formula?: string; tag?: string; filed?: string; accession?: string; start?: string; filing_url?: string }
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
const recent = new Map<string, { data: unknown; savedAt: number }>()

export function useApi<T>(url: string | null, priority = 1): Result<T> {
  const [result, setResult] = useState<Result<T> & { url: string }>({ url: '', loading: true })
  const key = url?.replace(/\?retry=\d+$/, '')

  useEffect(() => {
    if (!url || !key) return
    const saved = recent.get(key)
    if (saved && Date.now() - saved.savedAt < 20000 && !/\?retry=[1-9]/.test(url)) {
      setResult({ url, data: saved.data as T, loading: false })
      return
    }
    let current = true
    const request = requestJson(apiUrl(url), { hosted: Boolean(apiBase), priority })
    void request.promise.then(data => {
      if (!current) return
      recent.delete(key)
      recent.set(key, { data, savedAt: Date.now() })
      if (recent.size > 64) recent.delete(recent.keys().next().value!)
      setResult({ url, data: data as T, loading: false })
    }, error => {
      if (current) setResult({
        url, data: recent.get(key)?.data as T | undefined, loading: false,
        error: error instanceof Error ? error.message : 'Unable to load data.',
      })
    })
    return () => { current = false; request.release() }
  }, [url, key, priority])

  if (!url || !key) return { loading: false }
  return result.url === url ? result : { loading: true, data: recent.get(key)?.data as T | undefined }
}

export function useCompanySearch(query: string, open: boolean) {
  const input = open ? query.trim() : ''
  const [debounced, setDebounced] = useState('')
  useEffect(() => {
    const timeout = window.setTimeout(() => setDebounced(input), 225)
    return () => window.clearTimeout(timeout)
  }, [input])
  const result = useApi<Company[]>(input && input === debounced
    ? '/api/companies/search?q=' + encodeURIComponent(input) : null, 2)
  return input !== debounced && input ? { loading: true } : result
}
