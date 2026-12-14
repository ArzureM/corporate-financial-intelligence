import type { Cell } from './api'

const scales = { T: 1e12, B: 1e9, M: 1e6, K: 1e3, '': 1 } as const
export type Scale = keyof typeof scales
const numeric = (value: Cell): value is number => typeof value === 'number' && Number.isFinite(value)
export const exact = (value: number) => value.toLocaleString('en-US', { maximumSignificantDigits: 17 })

export function scaleFor(values: Cell[]): Scale {
  const peak = values.reduce<number>((max, value) => numeric(value) ? Math.max(max, Math.abs(value)) : max, 0)
  return (Object.keys(scales) as Scale[]).find(key => peak >= scales[key]) ?? ''
}

export function number(value: Cell, digits = 2) {
  if (!numeric(value)) return 'N/A'
  const magnitude = Math.abs(value)
  const precision = magnitude === 0 || magnitude >= 10 ** -digits
    ? digits : Math.max(digits, 1 - Math.floor(Math.log10(magnitude)))
  const text = precision > 12 ? magnitude.toExponential(3) : magnitude.toLocaleString('en-US', {
    minimumFractionDigits: precision, maximumFractionDigits: precision,
  })
  return (value < 0 ? '−' : '') + text
}

export function currency(value: Cell, scale: Scale, digits = 2, suffix = true) {
  if (!numeric(value)) return 'N/A'
  const amount = Math.abs(value) / scales[scale]
  if (value && !amount) return (value < 0 ? '−' : '') + '<$0.000000000001' + (suffix ? scale : '')
  return (value < 0 ? '−' : '') + '$' + number(amount, digits) + (suffix ? scale : '')
}

export const money = (value: Cell) => currency(value, scaleFor([value]))
export const percent = (value: Cell) => numeric(value) ? number(value) + '%' : 'N/A'
export const valueFor = (value: Cell, metric: string, dollars: boolean) => {
  if (metric.includes('(%)')) return percent(value)
  return dollars ? money(value) : numeric(value) ? number(value) + '×' : 'N/A'
}

export function distinctDigits(values: number[], minimum = 2) {
  const unique = [...new Set(values)]
  for (let digits = minimum; digits < 12; digits++) {
    if (new Set(unique.map(value => value.toFixed(digits))).size === unique.length) return digits
  }
  return 12
}

export function axisDigits(values: number[], minimum = 2) {
  const distinct = distinctDigits(values, minimum)
  for (let digits = distinct; digits < 10; digits++) {
    if (values.every(value => Math.abs(value - Number(value.toFixed(digits))) < 1e-10)) return digits
  }
  return Math.max(10, distinct)
}
