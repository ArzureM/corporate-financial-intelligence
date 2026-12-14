import { lazy, useState } from 'react'
import type { Row } from './api'
import { DataTable, Status } from './components'
import { scaleFor } from './format'
import { LazyArea } from './lazy-boundary'

const Plot = lazy(() => import('./chart'))
const colors = ['#356da5', '#293c51', '#38745e', '#765998', '#a34b43']
// Keep consecutive styles distinct through the workstation's largest peer group.
const linePatterns = [undefined, '6 4', '2 3', '8 3 2 3', '12 4', '3 2 3 5', '1 3 6 3', '4 2',
  '8 2 1 2 1 2', '1 2', '5 2 2 2', '10 2 4 2', '2 2 2 4', '5 5', '1 2 3 2', '8 5', '4 2 1 2 1 2']
const exactNumber = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 17 })

export type ChartProps = {
  data: Row[]; keys: string[]; x: string; unit?: string; dashed?: string[]; bars?: string[]; height?: number; zero?: boolean; lastObserved?: string
}

export default function Chart(props: ChartProps) {
  const { data, keys, x, unit: supplied, dashed = [], bars = [], height = 252, lastObserved } = props
  const [showValues, setShowValues] = useState(false)
  const seriesColor = (key: string) => colors[keys.indexOf(key) % colors.length]
  const visible = keys.filter(key => data.some(row => typeof row[key] === 'number'))
  if (!visible.length) return <Status empty="No chartable values for this selection." />
  const unit = supplied ?? ('USD ' + scaleFor(data.flatMap(row => visible.map(key => row[key])))).trim()
  const availablePatterns = dashed.length ? linePatterns.filter(pattern => pattern !== '6 4') : linePatterns
  const solidAndPatterned = visible.filter(key => !dashed.includes(key) && !bars.includes(key))
  const patternFor = (key: string) => dashed.includes(key) ? '6 4'
    : availablePatterns[solidAndPatterned.indexOf(key) % availablePatterns.length]
  const chartName = visible.join(', ') + ' by ' + x
  const valueUnit = unit.startsWith('USD') ? 'USD' : unit
  return <div className="chart">
    <div className="chart-key"><span className="chart-unit">{unit === 'index' ? 'Index · base 100' : unit}</span>
      {visible.length > 1 && visible.map(key => <span key={key}>
        <svg width="24" height="8" aria-hidden="true">
          {bars.includes(key) ? <rect x="0" y="1" width="19" height="6" fill={seriesColor(key)} opacity={0.75} />
            : <line x1="0" x2="24" y1="4" y2="4" stroke={seriesColor(key)} strokeWidth="2" strokeDasharray={patternFor(key)} />}
        </svg>{key}</span>)}
      {lastObserved && <span className="chart-cutoff">Last observed FY {lastObserved}</span>}
    </div>
    <div style={{ minHeight: height }}>
      <LazyArea name="chart">
        <Plot {...props} unit={unit} visible={visible} chartName={chartName} seriesColor={seriesColor} patternFor={patternFor} />
      </LazyArea>
    </div>
    <details className="chart-data" onToggle={event => setShowValues(event.currentTarget.open)}>
      <summary aria-label={'Chart values for ' + chartName}>Chart values</summary>
      {showValues && <DataTable label={chartName} rows={data} columns={[{ key: x },
        ...visible.map(key => ({ key, label: key + ' (' + valueUnit + ')',
          render: (value: Row[string]) => typeof value === 'number' ? exactNumber.format(value) : 'N/A' }))]} />}
    </details>
  </div>
}
