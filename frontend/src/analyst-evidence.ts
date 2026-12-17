import type { Row } from './api'

export type AnalystEvidence = {
  kind: 'annual' | 'market'; ticker: string; cik: string; date: string; rows: Row[]; payload: Record<string, unknown>
}

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('Incomplete analyst research file.')
  return value as Record<string, unknown>
}

function amount(value: unknown) {
  if (value === null) return value
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new Error('Invalid numerical value in the research file.')
  return value
}

function fiscalDate(value: unknown) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) throw new Error('The research file needs a fiscal or valuation date.')
  const date = new Date(value)
  if (!Number.isFinite(date.valueOf()) || date.toISOString().slice(0, 10) !== value) throw new Error('Invalid fiscal or valuation date.')
  return value
}

const annualMetrics = {
  dupont: { common_roe: 'Return on common equity' },
  capital_efficiency: { roic: 'Return on invested capital', capital_turnover: 'Capital turnover' },
  ratios: { quick_ratio: 'Quick ratio', interest_coverage: 'Interest coverage', net_debt_to_ebitda: 'Net debt / EBITDA' },
  health: { score: 'Financial health score' },
}

const multipleLabels = { ev_revenue: 'EV / revenue', ev_ebit: 'EV / EBIT', ev_ebitda: 'EV / EBITDA', price_earnings: 'Price / earnings' }

export function analystEvidence(value: unknown, ticker: string, cik: string): AnalystEvidence {
  const payload = record(value)
  if (payload.mode !== 'analyst-assisted' || payload.currency !== 'USD') throw new Error('Choose an available USD analyst research result.')
  const inputs = record(payload.inputs)
  const market = payload.methodology_version === 'cfie-comparables-1'
  if (!market && payload.methodology_version !== 'cfie-annual-research-1') throw new Error('Unrecognized analyst research version.')
  const identity = market ? record(inputs.subject) : inputs
  if (identity.ticker !== ticker || identity.cik !== cik) throw new Error('The research file belongs to another listing or issuer.')

  if (market) {
    const implied = record(payload.implied)
    const rows = Object.entries(multipleLabels).map(([key, metric]) => {
      const result = record(implied[key])
      return { metric, sample: amount(result.sample),
        enterprise: result.enterprise_usd === null ? null : amount(record(result.enterprise_usd).median),
        equity: result.equity_usd === null ? null : amount(record(result.equity_usd).median),
        reason: typeof result.reason === 'string' ? result.reason : null }
    })
    return { kind: 'market', ticker, cik, date: fiscalDate(payload.as_of), rows, payload }
  }

  if (!Array.isArray(payload.years)) throw new Error('The annual research result needs a fiscal year.')
  const latest = record(payload.years.at(-1))
  const rows = Object.entries(annualMetrics).flatMap(([group, labels]) => {
    const data = record(latest[group])
    return Object.entries(labels).map(([key, metric]) => ({ metric, value: amount(data[key]),
      unit: key === 'score' ? 'score' : ['common_roe', 'roic'].includes(key) ? 'rate' : 'multiple' }))
  })
  return { kind: 'annual', ticker, cik, date: fiscalDate(latest.fiscal_close), rows, payload }
}
