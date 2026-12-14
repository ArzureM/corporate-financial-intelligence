import { Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { ChartProps } from './chart-view'
import { currency, number, type scaleFor } from './format'

const currencyTick = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 4 })

export default function Plot({ data, x, unit, bars = [], height = 252, zero = false, lastObserved,
  visible, chartName, seriesColor, patternFor }: ChartProps & {
    visible: string[]; unit: string; chartName: string
    seriesColor: (key: string) => string; patternFor: (key: string) => string | undefined
  }) {
  const axis = '#46586b'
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
  return <div aria-label={chartName + ' · ' + unit} role="img">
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
}
