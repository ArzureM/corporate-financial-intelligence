import type { Quality, Row } from './api'
import type { Readiness, ProjectionResult } from './financial-modeling'

export type AnnualOverview = Row & {
  Ticker: string; CIK: string; 'Fiscal Period End': string; 'Source Revision': string
  'Directory Name': string; 'Issuer Listings': string; Revenue: number | null
}

function requireField(condition: unknown, path: string): asserts condition {
  if (!condition) throw new Error('Invalid financial response at ' + path + '. Retry to reload the data.')
}

function record(value: unknown, name: string): asserts value is Record<string, unknown> {
  requireField(value && typeof value === 'object' && !Array.isArray(value), name)
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(item => typeof item === 'string')
}

function evidence(value: unknown, name: string, nullable = true) {
  record(value, name)
  for (const [field, item] of Object.entries(value)) {
    if (item === null && nullable) continue
    record(item, name + '.' + field)
    requireField(item.value === null || Number.isFinite(item.value), name + '.' + field + '.value')
    requireField(typeof item.kind === 'string' && (item.source === null || typeof item.source === 'string'), name + '.' + field)
  }
}

function overview(data: unknown, ticker: string): asserts data is AnnualOverview {
  record(data, 'overview')
  requireField(data.Ticker === ticker, 'overview.Ticker')
  requireField(typeof data.CIK === 'string' && /^[0-9]{10}$/.test(data.CIK), 'overview.CIK')
  requireField(typeof data['Fiscal Period End'] === 'string', 'overview.Fiscal Period End')
  requireField(typeof data['Directory Name'] === 'string' && typeof data['Issuer Listings'] === 'string', 'overview.directory')
  for (const key of ['Revenue', 'Net Income', 'Operating Income', 'Free Cash Flow', 'Gross Margin (%)',
    'Net Profit Margin (%)', 'Revenue Growth (%)', 'Current Ratio']) {
    if (key === 'Revenue' || key in data) requireField(data[key] === null || Number.isFinite(data[key]), 'overview.' + key)
  }
}

function quality(data: unknown, ticker: string): asserts data is Quality {
  record(data, 'validation')
  requireField(data.ticker === ticker && typeof data.cik === 'string', 'validation.ticker')
  requireField(Number.isFinite(data.completeness), 'validation.completeness')
  const basis = data.coverage_basis
  record(basis, 'validation.coverage_basis')
  requireField(typeof basis.fields_per_period === 'number' && typeof data.periods === 'number'
    && basis.fields_per_period * data.periods === basis.total && typeof basis.present === 'number'
    && typeof data.missing_values === 'number' && basis.total - data.missing_values === basis.present,
  'validation.coverage_basis.total')
  requireField(Array.isArray(data.period_details) && data.period_details.length === data.periods, 'validation.period_details')
  for (const period of data.period_details) {
    record(period, 'validation.period')
    requireField(typeof period.date === 'string' && strings(period.missing), 'validation.period.missing')
    record(period.provenance, 'validation.period.provenance')
  }
  record(data.archived_reconciliation, 'validation.archived_reconciliation')
}

function readiness(data: unknown): asserts data is Readiness {
  record(data, 'projections')
  requireField(typeof data.anchor_end === 'string' && typeof data.source_revision === 'string', 'projections.anchor')
  requireField(strings(data.missing) && (data.blocked === null || typeof data.blocked === 'string'), 'projections.missing')
  record(data.share_eligibility, 'projections.share_eligibility')
  requireField(typeof data.share_eligibility.eligible === 'boolean', 'projections.share_eligibility.eligible')
  evidence(data.history, 'projections.history', false)
  evidence(data.defaults, 'projections.defaults')
}

export function checkFinancialRead(url: string, data: unknown, revision: string | null) {
  const match = url.split('?')[0].match(/\/company\/([^/]+)\/(overview|validation|projections)$/)
  if (!match) return
  const [, symbol, resource] = match
  const ticker = decodeURIComponent(symbol).toUpperCase()
  record(data, resource)
  requireField(revision && data[resource === 'overview' ? 'Source Revision' : 'source_revision'] === revision, resource + '.revision')
  if (resource === 'overview') overview(data, ticker)
  if (resource === 'validation') quality(data, ticker)
  if (resource === 'projections') readiness(data)
}

export function checkProjection(data: unknown, horizon: number): asserts data is ProjectionResult {
  record(data, 'projection')
  requireField(data.horizon === horizon, 'projection.horizon')
  record(data.units, 'projection.units')
  requireField(data.units.amounts === 'USD' && data.units.rates === 'decimal fraction', 'projection.units')
  record(data.assumptions, 'projection.assumptions')
  record(data.formulas, 'projection.formulas')
  record(data.scenarios, 'projection.scenarios')
  for (const name of ['base', 'optimistic', 'pessimistic']) {
    const item = data.scenarios[name]
    record(item, name)
    requireField(strings(item.missing) && strings(item.warnings), name + '.missing')
    requireField(Array.isArray(item.rows) && item.rows.length === (item.mode === 'unavailable' ? 0 : horizon), name + '.rows')
    evidence(item.opening, name + '.opening')
    requireField(Array.isArray(item.drivers) && item.drivers.length === horizon, name + '.drivers')
    for (const driver of item.drivers) evidence(driver, name + '.drivers')
    for (const row of item.rows) {
      record(row, name + '.row')
      for (const key of ['year', 'revenue', 'ebit', 'operating_tax', 'nopat', 'da', 'gross_capex', 'working_capital',
        'change_working_capital', 'fcff']) requireField(Number.isFinite(row[key]), name + '.row.' + key)
    }
  }
}
