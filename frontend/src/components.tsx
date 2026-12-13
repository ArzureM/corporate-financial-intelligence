import { useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { apiUrl, SourceNotice, type Cell, type Result, type Row } from './api'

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

export function DownloadLink({ href, children = 'CSV' }: { href: string; children?: ReactNode }) {
  return <a className="button" href={apiUrl(href)}>{children}</a>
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
