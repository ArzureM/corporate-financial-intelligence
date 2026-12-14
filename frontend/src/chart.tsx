import { useState } from 'react'
import { Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Row } from './api'
import { DataTable, Status } from './components'
import { currency, number, scaleFor } from './format'

const colors = ['#356da5', '#293c51', '#38745e', '#765998', '#a34b43']
const linePatterns = [undefined, '6 4', '2 3', '8 3 2 3', '12 4']
const currencyTick = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 4 })
const exactNumber = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 17 })

export default function Chart({ data, keys, x, unit: supplied, dashed = [], bars = [], height = 252, zero = false, lastObserved }: {
  data: Row[]; keys: string[]; x: string; unit?: string; dashed?: string[]; bars?: string[]; height?: number; zero?: boolean; lastObserved?: string
}) {
  const [showValues, setShowValues] = useState(false)
  const seriesColor = (key: string) => colors[keys.indexOf(key) % colors.length]
  const axis = '#46586b'
  const visible = keys.filter(key => data.some(row => typeof row[key] === 'number'))
  if (!visible.length) return <Status empty="No chartable values for this selection." />
  const unit = supplied ?? ('USD ' + scaleFor(data.flatMap(row => visible.map(key => row[key])))).trim()
  const availablePatterns = dashed.length ? linePatterns.filter(pattern => pattern !== '6 4') : linePatterns
  const solidAndPatterned = visible.filter(key => !dashed.includes(key) && !bars.includes(key))
  const patternFor = (key: string) => dashed.includes(key) ? '6 4'
    : availablePatterns[solidAndPatterned.indexOf(key) % availablePatterns.length]
  const chartName = visible.join(', ') + ' by ' + x
  const valueUnit = unit.startsWith('USD') ? 'USD' : unit
  const firstValue = data.flatMap(row => visible.map(key => row[key])).find(value => typeof value === 'number')
  const isConstant = typeof firstValue === 'number'
    && data.every(row => visible.every(key => typeof row[key] !== 'number' || row[key] === firstValue))
  const padding = isConstant ? Math.abs(firstValue) * 0.1 || 1 : 0
  const domain: [number | 'auto', number | 'auto'] = zero || bars.length ? [0, 'auto']
    : isConstant ? [firstValue - padding, firstValue + padding] : ['auto', 'auto']
  const scale = unit.slice(4) as ReturnType<typeof scaleFor>
  const divisor = { T: 1e12, B: 1e9, M: 1e6, K: 1e3, '': 1 }[scale]
  const format = (value: number, tick = false) => unit.startsWith('USD')
    ? (tick ? currencyTick.format(value / divisor).replace('-', '−') + scale : currency(value, scale))
    : (tick ? currencyTick.format(value).replace('-', '−') : number(value)) + (unit === 'index' ? '' : unit)
  return <div className="chart">
    <div aria-label={chartName + ' · ' + unit} role="img">
    <div className="chart-key"><span className="chart-unit">{unit === 'index' ? 'Index · base 100' : unit}</span>
      {visible.length > 1 && visible.map(key => <span key={key}>
        <svg width="19" height="8" aria-hidden="true">
          {bars.includes(key) ? <rect x="0" y="1" width="19" height="6" fill={seriesColor(key)} opacity={0.75} />
            : <line x1="0" x2="19" y1="4" y2="4" stroke={seriesColor(key)} strokeWidth="2" strokeDasharray={patternFor(key)} />}
        </svg>{key}</span>)}
      {lastObserved && <span className="chart-cutoff">Last observed FY {lastObserved}</span>}
    </div>
    <ResponsiveContainer width="100%" height={height} minWidth={0}>
      <ComposedChart accessibilityLayer={false} data={data} margin={{ top: 12, right: 13, bottom: 3, left: 0 }}>
        <CartesianGrid vertical={false} stroke={'#dfe6ed'} />
        <XAxis dataKey={x} tick={{ fill: axis, fontSize: 11 }} minTickGap={14} tickLine={false} axisLine={{ stroke: '#b7c2ce' }} />
        <YAxis width={57} domain={domain}
          tickFormatter={value => format(value, true)}
          tick={{ fill: axis, fontSize: 11 }} tickLine={false} axisLine={false} />
        {(zero || bars.length > 0) && <ReferenceLine y={0} stroke="#64758c" />}
        {unit === 'index' && <ReferenceLine y={100} stroke="#708399" strokeDasharray="3 3" />}
        {lastObserved && <ReferenceLine x={lastObserved} stroke="#708399" strokeDasharray="3 3" />}
        <Tooltip cursor={{ stroke: '#8291a1', strokeDasharray: '3 3' }} content={({ active, label, payload }) => active && payload?.length
          ? <div className="financial-tooltip"><strong>{x === 'Year' || x === 'Fiscal Year' ? 'FY ' : ''}{label}</strong><dl>{payload.map(entry => <div key={String(entry.dataKey)}><dt>{entry.name}</dt><dd>{typeof entry.value === 'number' ? format(entry.value) : '—'}</dd></div>)}</dl></div>
          : null} />
        {visible.map(key => bars.includes(key) ? <Bar key={key} dataKey={key} fill={seriesColor(key)}
          fillOpacity={0.70} maxBarSize={30} isAnimationActive={false} />
          : <Line key={key} dataKey={key} stroke={seriesColor(key)}
          strokeWidth={2} strokeDasharray={patternFor(key)}
          dot={data.filter(row => typeof row[key] === 'number').length === 1 ? { r: 3 } : false} activeDot={{ r: 4 }}
          connectNulls={false} isAnimationActive={false} />)}
      </ComposedChart>
    </ResponsiveContainer>
    </div>
    <details className="chart-data" onToggle={event => setShowValues(event.currentTarget.open)}>
      <summary aria-label={'Chart values for ' + chartName}>Chart values</summary>
      {showValues && <DataTable label={chartName} rows={data} columns={[{ key: x },
        ...visible.map(key => ({ key, label: key + ' (' + valueUnit + ')',
          render: (value: Row[string]) => typeof value === 'number' ? exactNumber.format(value) : 'N/A' }))]} />}
    </details>
  </div>
}
