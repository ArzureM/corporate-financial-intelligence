import { useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { SourceContext, useSourceFetch } from './source'
import { apiUrl, companyPath, SourceNotice, type Cell, type Result, type Row } from './api'

export const number = (value: Cell, digits = 2) => typeof value === 'number' ? value.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits }) : 'N/A'
export const money = (value: Cell) => typeof value === 'number' ? (value < 0 ? '−' : '') + '$' + number(Math.abs(value) / 1e9) + 'B' : 'N/A'
export const percent = (value: Cell) => typeof value === 'number' ? number(value) + '%' : 'N/A'
export const valueFor = (value: Cell, metric: string, dollars: boolean) => {
  if (metric.includes('(%)')) return percent(value)
  return dollars ? money(value) : typeof value === 'number' ? number(value) + '×' : 'N/A'
}

export function Panel({ title, children, action, className = '' }: { title: string; children: ReactNode; action?: ReactNode; className?: string }) {
  return <section className={'panel ' + className}>
    <header className="panel-header"><h2>{title}</h2>{action}</header>
    {children}
  </section>
}

export function Status({ loading, error, retry, empty, loadingText = 'Loading financial data…' }: {
  loading?: boolean; error?: string; retry?: () => void; empty?: string; loadingText?: string
}) {
  return <div className={'status ' + (error ? 'status-error' : '')} role={error ? 'alert' : 'status'}>
    {loading ? loadingText : error || empty || 'No data available.'}
    {error && retry && <button type="button" className="retry" onClick={retry}>Retry request</button>}
  </div>
}

export function RefreshNotice({ result, label }: { result: Result<unknown>; label: string }) {
  const { error, notice, savedAt, attemptedAt, retry } = result
  const parent = useContext(SourceNotice)
  if (!result.data || (!error && (!notice || parent === notice))) return null
  const age = savedAt && attemptedAt ? Math.max(0, Math.floor((attemptedAt - savedAt) / 60_000)) : 0
  const cached = error && savedAt && attemptedAt
    ? 'Refresh failed at ' + new Date(attemptedAt).toISOString() + '. ' + error +
      ' Using cached results from ' + new Date(savedAt).toISOString() + ' (' + (age || '<1') + ' min old at the failed attempt).'
    : ''
  return <Status retry={retry} error={[label + '.', cached, notice].filter(Boolean).join(' ')} />
}

function saveBlob(data: Blob, name: string) {
  const url = URL.createObjectURL(data)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function useDownload() {
  const source = useContext(SourceContext)
  const send = useSourceFetch()
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])
  async function download(href: string, local?: { name: string; data: Blob }) {
    if (pending) return
    setError('')
    setPending(true)
    const request = new AbortController()
    current.current = request
    const timer = window.setTimeout(() => request.abort('timeout'), 80_000)
    try {
      const response = await send(apiUrl(href), { signal: request.signal })
      if (!response.ok) throw new Error('Export unavailable.')
      const name = response.headers.get('Content-Disposition')?.match(/filename="([A-Za-z0-9_.-]+)"/)?.[1]
      if (local) await response.body?.cancel()
      const data = local?.data ?? await response.blob()
      if (!request.signal.aborted) saveBlob(data, local?.name ?? name ?? 'financial-data.csv')
    } catch {
      if (!request.signal.aborted || request.signal.reason === 'timeout') setError('Export unavailable. Check the source and retry.')
    } finally {
      window.clearTimeout(timer)
      setPending(false)
    }
  }
  return { source, error, pending, download }
}

export function ExportButton({ name, data, children }: { name: string; data: unknown; children: ReactNode }) {
  const { source, error, pending, download } = useDownload()
  return <><button type="button" disabled={!source || pending}
    onClick={() => source && download(companyPath(source.ticker, 'overview'), {
      name, data: data instanceof Blob ? data : new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
    })}>{children}</button>
    {error && <Status error={error} />}</>
}

export function DownloadLink({ href, children = 'CSV' }: { href: string; children?: ReactNode }) {
  const { source, error, pending, download } = useDownload()
  const link = href + (source ? (href.includes('?') ? '&' : '?') + 'revision=' + source.revision : '')
  return <><a className="button" href={apiUrl(link)} aria-disabled={pending} onClick={event => {
    event.preventDefault()
    void download(link)
  }}>{children}</a>{error && <Status error={error} />}</>
}

export function ScrollTable({ children, label }: { children: ReactNode; label: string }) {
  const viewport = useRef<HTMLDivElement>(null)
  const hint = useId()
  const [overflow, setOverflow] = useState({ start: false, end: false })

  useEffect(() => {
    const region = viewport.current!
    const table = region.querySelector('table')!
    function measure() {
      const start = region.scrollLeft > 1
      const end = region.scrollWidth - region.clientWidth - region.scrollLeft > 1
      setOverflow(previous => previous.start === start && previous.end === end ? previous : { start, end })
    }
    const observer = new ResizeObserver(measure)
    observer.observe(region)
    observer.observe(table)
    region.addEventListener('scroll', measure, { passive: true })
    measure()
    return () => {
      observer.disconnect()
      region.removeEventListener('scroll', measure)
    }
  }, [])

  const scrollable = overflow.start || overflow.end
  return <>
    {scrollable && <p className="table-scroll-hint" id={hint}>
      <span aria-hidden="true">{overflow.start && '← '}{overflow.end && '→ '}</span>
      Scroll to see more columns
    </p>}
    <div className="table-scroll" ref={viewport}
      role={scrollable ? 'region' : undefined} tabIndex={scrollable ? 0 : undefined}
      aria-label={scrollable ? label : undefined} aria-describedby={scrollable ? hint : undefined}>
      {children}
    </div>
  </>
}

export function DataTable({ columns, rows, label = 'Financial data' }: {
  columns: { key: string; label?: string; render?: (value: Cell, row: Row) => ReactNode }[]; rows: Row[]; label?: string
}) {
  if (!rows.length) return <Status />
  return <ScrollTable label={label}>
    <table><thead><tr>{columns.map(column => <th key={column.key} scope="col">{column.label || column.key}</th>)}</tr></thead>
      <tbody>{rows.map((row, index) => <tr key={index}>{columns.map((column, cell) => {
        const content = column.render ? column.render(row[column.key], row) : row[column.key] ?? 'N/A'
        return cell === 0 ? <th scope="row" key={column.key}>{content}</th> : <td key={column.key}>{content}</td>
      })}</tr>)}</tbody>
    </table>
  </ScrollTable>
}
