import type { ReactNode } from 'react'
import { apiUrl, type Cell, type Row } from './api'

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

export function Status({ loading, error, empty, loadingText = "Loading financial data…" }: { loading?: boolean; error?: string; empty?: string; loadingText?: string }) {
  return <div className={'status ' + (error ? 'status-error' : '')} role={error ? 'alert' : 'status'}>
    {loading ? loadingText : error || empty || 'No data available.'}
  </div>
}

export function DownloadLink({ href, children = 'CSV' }: { href: string; children?: ReactNode }) {
  return <a className="button" href={apiUrl(href)}>{children}</a>
}

export function DataTable({ columns, rows }: { columns: { key: string; label?: string; render?: (value: Cell, row: Row) => ReactNode }[]; rows: Row[] }) {
  if (!rows.length) return <Status />
  return <div className="table-scroll" tabIndex={0} aria-label="Scrollable data table">
    <table><thead><tr>{columns.map(column => <th key={column.key} scope="col">{column.label || column.key}</th>)}</tr></thead>
      <tbody>{rows.map((row, index) => <tr key={index}>{columns.map((column, cell) => {
        const content = column.render ? column.render(row[column.key], row) : row[column.key] ?? 'N/A'
        return cell === 0 ? <th scope="row" key={column.key}>{content}</th> : <td key={column.key}>{content}</td>
      })}</tr>)}</tbody>
    </table>
  </div>
}
