import { createContext, useContext, useEffect, useState } from 'react'
import { requestJson } from './api-requests'
import { revisionHeader, SourceChanged, SourceContext, useSourceFetch } from './source'

export const DATE = 'Fiscal Period End'
export type Cell = string | number | null | undefined
export type Row = Record<string, Cell>
export type Company = { ticker: string; name: string; cik: string }
export type Ratios = { definitions: Record<string, Record<string, string>>; history: Row[] }
export type Forecast = { forecasts: Row[]; backtesting: Row[]; holdout: Row[]; details: Row[]; point_in_time: boolean }
type Fact = { derived?: boolean; status?: string; reason?: string; formula?: string; tag?: string; filed?: string; accession?: string; start?: string; filing_url?: string }
export const SourceNotice = createContext<string | undefined>(undefined)
export type Freshness = {
  state: string; last_success: string | null; latest_filing: string | null; cache_created_at: string | null
  refresh_attempt_at: string | null; refresh_failure: string | null; expires_at: string | null
}
export type Quality = {
  coverage_basis: { fields_per_period: number; total: number; present: number; includes_derived: boolean; first_end: string; last_end: string }
  ticker: string; listing_cik: string; source_revision: string
  freshness?: Freshness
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

export type Result<T> = {
  data?: T; error?: string; loading: boolean; savedAt?: number; retry?: () => void
  notice?: string; attemptedAt?: number
}
type Entry = { data: unknown; savedAt: number; expiresAt: number; notice?: string }
const recent = new Map<string, Entry>()
export function clearIssuer(ticker: string) {
  for (const key of recent.keys()) {
    if (key.startsWith(companyPath(ticker, '') + '/') || key.startsWith('/api/benchmark')) recent.delete(key)
  }
}

const FRESH_MS = 20_000
const RETAIN_MS = 86_400_000

function entryFor(data: unknown): Entry {
  const savedAt = Date.now()
  const rows = (Array.isArray(data) ? data : [data]).filter(item => item && typeof item === 'object')
  const warnings = new Set<string>()
  let expiresAt = savedAt + RETAIN_MS
  for (const row of rows) {
    const cutoff = Date.parse(row['Cache Expires At'] ?? row.freshness?.expires_at)
    if (Number.isFinite(cutoff)) expiresAt = Math.min(expiresAt, cutoff)
    const failure = row['Refresh Failure'] ?? row.freshness?.refresh_failure
    const state = row.Freshness ?? row.freshness?.state
    if (failure || state === 'stale') {
      const attempt = row['Refresh Attempt At'] ?? row.freshness?.refresh_attempt_at
      const retrieved = row['Fetched At'] ?? row.freshness?.last_success
      const mode = row['Source Mode'] ?? row.freshness?.source_mode
      warnings.add((Array.isArray(data) && row.Ticker ? row.Ticker + ' · ' : '') +
        (failure ? 'SEC refresh failed (' + String(failure).replaceAll('_', ' ') + ') at ' + attempt + '. ' : '') +
        'Using ' + (mode === 'stale' ? 'stale cached filings' : 'an offline ' + mode) + '. ' +
        (retrieved ? 'Last successful retrieval ' + retrieved + '.' : 'Retrieval time unavailable.'))
    }
  }
  return { data, savedAt, expiresAt, notice: [...warnings].join(' ') || undefined }
}

function usable(entry: Entry, now: number) {
  return entry.savedAt <= now && now < entry.expiresAt
}

export function useApi<T>(url: string | null, priority = 1): Result<T> {
  const [result, setResult] = useState<Result<T> & { url: string }>({ url: '', loading: true })
  const [attempt, setAttempt] = useState(0)
  const source = useContext(SourceContext)
  const revision = source && url?.startsWith(companyPath(source.ticker, '') + '/') ? source.revision : undefined
  const peers = url?.startsWith('/api/benchmark') ? source : null
  const key = url?.replace(/\?retry=\d+$/, '') + '#' + (revision ?? peers?.revision ?? '')

  useEffect(() => {
    if (!url || !key) return
    let current = true
    let timer: number | undefined
    let retained: Entry | undefined
    const expire = () => {
      if (!current || !retained) return
      const now = Date.now()
      if (!usable(retained, now)) {
        if (recent.get(key) === retained) recent.delete(key)
        retained = undefined
        setResult({ url, loading: false, error: 'Cached data expired. Refresh to continue.' })
      } else {
        window.clearTimeout(timer)
        timer = window.setTimeout(expire, Math.min(60_000, retained.expiresAt - now))
      }
    }
    const display = (entry: Entry, error?: string) => {
      retained = entry
      setResult({ url, data: entry.data as T, savedAt: entry.savedAt, notice: entry.notice,
        error, attemptedAt: error ? Date.now() : undefined, loading: false })
      expire()
    }
    window.addEventListener('focus', expire)
    document.addEventListener('visibilitychange', expire)
    const saved = recent.get(key)
    const now = Date.now()
    if (saved && !usable(saved, now)) recent.delete(key)
    let request: ReturnType<typeof requestJson> | undefined
    if (saved && usable(saved, now) && now - saved.savedAt < FRESH_MS && !attempt && !/\?retry=[1-9]/.test(url)) {
      display(saved)
    } else {
      setResult({ url, loading: true })
      request = requestJson(apiUrl(url), { hosted: Boolean(apiBase), priority, revision })
      void request.promise.then(data => {
        if (!current) return
        if (peers && Array.isArray(data) && data.some(row => row.CIK === peers.cik && row['Source Revision'] !== peers.revision)) {
          peers.changed()
          return
        }
        const entry = entryFor(data)
        recent.delete(key)
        recent.set(key, entry)
        if (recent.size > 64) recent.delete(recent.keys().next().value!)
        display(entry)
      }, error => {
        if (!current) return
        if (error instanceof SourceChanged && source) {
          source.changed()
          return
        }
        const fallback = recent.get(key)
        const message = error instanceof Error ? error.message : 'Unable to load data.'
        if (fallback && usable(fallback, Date.now())) display(fallback, message)
        else setResult({ url, loading: false, error: message + (saved ? ' Cached data expired.' : '') })
      })
    }
    return () => {
      current = false
      window.clearTimeout(timer)
      window.removeEventListener('focus', expire)
      document.removeEventListener('visibilitychange', expire)
      request?.release()
    }
  }, [url, key, priority, attempt, revision, source, peers])

  if (!url || !key) return { loading: false }
  return result.url === url ? { ...result, retry: () => setAttempt(value => value + 1) } : { loading: true }
}

export async function submitModel(send: ReturnType<typeof useSourceFetch>, path: string, body: object, signal: AbortSignal) {
  const response = await send(apiUrl(path), { method: 'POST', signal, cache: 'no-store',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const payload = await response.json().catch(() => null)
  if (response.ok && (!payload?.source_revision || payload.source_revision !== response.headers.get(revisionHeader))) {
    throw new Error('Financial response revision unavailable. Refresh and recalculate.')
  }
  return { response, payload }
}

// Private analyst inputs live only in the mounted view. Never add these bodies to the GET cache.
export function useCalculation<T>(url: string, body: string | null): Result<T> {
  const send = useSourceFetch()
  const [result, setResult] = useState<Result<T> & { url?: string; body?: string }>({ loading: false })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!body) {
      setResult({ loading: false })
      return
    }
    const controller = new AbortController()
    const timer = window.setTimeout(() => controller.abort('timeout'), 80_000)
    setResult({ url, body, loading: true })
    void send(apiUrl(url), { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body, signal: controller.signal, cache: 'no-store' }).then(async response => {
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the supplied assumptions.')
      if (!controller.signal.aborted) setResult({ url, body, loading: false, data })
    }).catch(error => {
      if (controller.signal.reason === 'timeout') setResult({ url, body, loading: false, error: 'Calculation timed out.' })
      else if (!controller.signal.aborted) setResult({ url, body, loading: false,
        error: error instanceof Error ? error.message : 'The calculation failed.' })
    }).finally(() => window.clearTimeout(timer))
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [url, body, attempt, send])
  if (!body) return { loading: false }
  return result.url === url && result.body === body
    ? { ...result, retry: () => setAttempt(previous => previous + 1) } : { loading: true }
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
