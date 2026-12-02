import { Bar, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Row } from './api'
import { money, number, Status } from './components'

const colors = ['#356da5', '#293c51', '#38745e', '#765998', '#a34b43']

export default function Chart({ data, keys, x, unit = 'USD B', dashed = [], bars = [], height = 252, zero = false, lastObserved }: {
  data: Row[]; keys: string[]; x: string; unit?: string; dashed?: string[]; bars?: string[]; height?: number; zero?: boolean; lastObserved?: string
}) {
  const seriesColor = (key: string) => colors[keys.indexOf(key) % colors.length]
  const axis = '#46586b'
  const visible = keys.filter(key => data.some(row => typeof row[key] === 'number'))
  if (!visible.length) return <Status empty="No chartable values for this selection." />
  const format = (value: number, tick = false) => unit === 'USD B' ? (tick ? number(value / 1e9, 0) + 'B' : money(value))
    : unit === 'USD M' ? number(value / 1e6, tick ? 0 : 2) + 'M'
    : (tick ? new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(value) : number(value)) + (unit === 'index' ? '' : unit)
  return <div className="chart" aria-label={visible.join(', ') + ' by ' + x + ' · ' + unit} role="img">
    <div className="chart-key"><span className="chart-unit">{unit === 'index' ? 'Index · base 100' : unit}</span>
      {visible.length > 1 && visible.map(key => <span key={key}><i style={bars.includes(key)
        ? { background: seriesColor(key), border: 0, height: 7, opacity: 0.75 }
        : { borderColor: seriesColor(key), borderStyle: dashed.includes(key) ? 'dashed' : 'solid' }} />{key}</span>)}
      {lastObserved && <span className="chart-cutoff">Last observed FY {lastObserved}</span>}
    </div>
    <ResponsiveContainer width="100%" height={height} minWidth={0}>
      <ComposedChart data={data} margin={{ top: 12, right: 13, bottom: 3, left: 0 }}>
        <CartesianGrid vertical={false} stroke={'#dfe6ed'} />
        <XAxis dataKey={x} tick={{ fill: axis, fontSize: 11 }} minTickGap={14} tickLine={false} axisLine={{ stroke: '#b7c2ce' }} />
        <YAxis width={57} domain={zero || bars.length ? [0, 'auto'] : ['auto', 'auto']}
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
          strokeWidth={2} strokeDasharray={dashed.includes(key) ? '6 4' : undefined}
          dot={data.filter(row => typeof row[key] === 'number').length === 1 ? { r: 3 } : false} activeDot={{ r: 4 }}
          connectNulls={false} isAnimationActive={false} />)}
      </ComposedChart>
    </ResponsiveContainer>
  </div>
}
