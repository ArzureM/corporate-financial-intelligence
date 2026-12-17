import { useContext, useState } from 'react'
import { csvBlob } from './csv'
import { currency } from './format'
import type { FormEvent } from 'react'
import { companyPath, DATE, reportPath, useApi, useCalculation, useCompanySearch } from './api'
import type { Company, Forecast, Quality, Ratios, Row } from './api'
import { CoverageBasis, DataTable, DownloadLink, ExportButton, money, number, Panel, percent, RefreshNotice, Status, valueFor } from './components'
import Chart from './chart-view'
import { SourceContext } from './source'

const headline = ['Revenue', 'Net Income', 'Operating Income', 'Free Cash Flow']
const statements = {
  income: ['Revenue', 'Cost of Revenue', 'Gross Profit', 'Operating Income', 'Net Income'],
  balance: ['Current Assets', 'Total Assets', 'Current Liabilities', 'Total Liabilities', 'Shareholder Equity'],
  cash: ['Operating Cash Flow', 'Capital Expenditures', 'Free Cash Flow'],
}
const sectionLabels = { income: 'Income statement', balance: 'Balance sheet', cash: 'Cash flow statement' }
const dateColumn = { key: DATE, label: 'Fiscal close' }
const toYears = (rows: Row[]): Row[] => rows.map(row => ({ ...row, Year: String(row[DATE]).slice(0, 4) }))

export function Overview({ ticker, data }: { ticker: string; data: Row }) {
  const [periods, setPeriods] = useState(10)
  const history = useApi<Row[]>(companyPath(ticker, 'financials?years=' + periods), 2)
  const insights = useApi<Record<string, string>>(companyPath(ticker, 'insights'))
  const quality = useApi<Quality>(!history.loading ? companyPath(ticker, 'validation') : null, 0)
  const forecast = useApi<Forecast>(!history.loading ? companyPath(ticker, 'forecast?horizon=2') : null, 0)
  const latest = data
  const annual = toYears(history.data ?? [])
  const margins = ['Gross Margin (%)', 'Operating Margin (%)', 'Net Profit Margin (%)']
  const growth = latest['Revenue YoY (%)'] ?? latest['Revenue Growth (%)']
  const growthClass = typeof growth === 'number' && growth !== 0 ? (growth > 0 ? 'positive' : 'negative') : undefined
  const summary = [
    { title: 'Annual results', rows: [
      ['Revenue', money(latest.Revenue)],
      ['Revenue growth (YoY)', <span className={growthClass}>{percent(growth)}</span>],
      ['Net income', money(latest['Net Income'])],
      ['Operating income', money(latest['Operating Income'])],
      ['Free cash flow', money(latest['Free Cash Flow'])],
    ] },
    { title: 'Margins and financial health', rows: [
      ['Gross margin', percent(latest['Gross Margin (%)'])],
      ['Net profit margin', percent(latest['Net Profit Margin (%)'])],
      ['Current ratio', valueFor(latest['Current Ratio'], 'Current Ratio', false)],
      ['Liabilities to assets', percent(latest['Liabilities to Assets (%)'])],
      ['Free cash flow margin', percent(latest['Free Cash Flow Margin (%)'])],
    ] },
  ]
  return <div className="overview-content">
    <RefreshNotice result={history} label="Historical financials" />
    <RefreshNotice result={insights} label="Commentary" />
    <RefreshNotice result={forecast} label="Forecast" />
    <RefreshNotice result={quality} label="Filing evidence" />
    <section aria-labelledby="financial-summary">
      <h2 id="financial-summary">Financial summary</h2>
      <div className="overview-pair">
        {summary.map(({ title, rows }) => <table className="summary-table" key={title}>
          <thead><tr><th scope="col">{title}</th><th scope="col">Latest fiscal year</th></tr></thead>
          <tbody>{rows.map(([label, value]) => <tr key={String(label)}><th scope="row">{label}</th><td>{value}</td></tr>)}</tbody>
        </table>)}
      </div>
    </section>
    <section aria-labelledby="financial-history">
      <div className="overview-section-head">
        <h2 id="financial-history">Historical financials</h2>
        <label className="inline-control">Annual history <select value={periods} onChange={event => setPeriods(+event.target.value)}>
          {[3, 5, 10, 20].map(period => <option key={period} value={period}>{period} years</option>)}
        </select></label>
      </div>
      {history.data?.length ? <div className="overview-pair history-pair">
        <section><h3>Revenue and earnings</h3><Chart data={annual} keys={['Revenue', 'Operating Income', 'Net Income']} bars={['Revenue']} x="Year" height={194} /></section>
        <section><h3>Profitability trends</h3><Chart data={annual} keys={margins} x="Year" unit="%" height={194} /></section>
      </div> : <div className="chart-placeholder"><Status {...history} /></div>}
    </section>
    <section aria-labelledby="performance-commentary">
      <h2 id="performance-commentary">Financial performance commentary</h2>
      {insights.data && Object.keys(insights.data).length ? <dl className="commentary">{Object.entries(insights.data).map(([title, value]) =>
        <div key={title}><dt>{title}</dt><dd>{value}</dd></div>)}</dl> : <Status {...insights} />}
    </section>
    <div className="overview-pair overview-outlook">
    <section aria-labelledby="forecast-preview">
      <div className="overview-section-head"><h2 id="forecast-preview">Revenue forecast preview</h2><a href="#forecast">View revenue models</a></div>
      {forecast.data ? <DataTable rows={forecast.data.forecasts} columns={[
        { key: 'Fiscal Year', label: 'Fiscal year' }, { key: 'Forecast Revenue', label: 'Projected revenue (USD)', render: money }, { key: 'Model', label: 'Forecasting model' },
      ]} /> : <Status {...forecast} loading={history.loading || forecast.loading} />}
    </section>
    <section aria-labelledby="filing-coverage">
      <h2 id="filing-coverage">Filing coverage and verification</h2>
      {quality.data ? <dl className="metrics">
        <div><dt>Statement field coverage</dt><dd>{percent(quality.data.completeness)}</dd></div>
        <div><dt>Coverage basis</dt><dd><CoverageBasis quality={quality.data} /></dd></div>
        <div><dt>Accounting checks passed</dt><dd>{quality.data.accounting_checks_passed} / {quality.data.periods}</dd></div>
        <div><dt>Independent verification</dt><dd>{quality.data.has_archived_reconciliation ? <a href="#quality">Archived reconciliation</a> : "No independent reconciliation"}</dd></div>
        {quality.data.captured_reconciliation && <div><dt>Captured reconciliation</dt><dd>
          {quality.data.captured_reconciliation.reported_matches} reported matches · {quality.data.captured_reconciliation.derived_matches} summed-line matches · {quality.data.captured_reconciliation.differences.length} differences · {quality.data.captured_reconciliation.missing_baseline} missing baselines
        </dd></div>}
      </dl> : <Status {...quality} loading={history.loading || quality.loading} />}
    </section>
    </div>
  </div>
}

type PeriodCell = {
  value: number | null; unit?: 'USD' | 'shares'; status: 'reported' | 'derived' | 'missing' | 'inapplicable'
  tag?: string; accession?: string; filed?: string; start?: string; end?: string; filing_url?: string
  formula?: string; reason?: string; operands?: PeriodCell[]; reconciliation?: PeriodCell
}
type PeriodStatements = {
  source: string | null; notice: string | null; definitions?: Record<string, string>
  rows: { end: string; start: string | null; quarter: number; cells: Record<string, PeriodCell> }[]
}

function PeriodSource({ cell }: { cell: PeriodCell }) {
  return <>
    <span>{cell.formula || cell.tag || cell.reason || cell.status}</span>
    {cell.end && <> · {cell.start ? cell.start + ' to ' : ''}{cell.end}</>}
    {cell.filed && <> · Filed {cell.filed}</>}
    {cell.accession && <> · {cell.filing_url ? <a href={cell.filing_url}>{cell.accession}</a> : cell.accession}</>}
    {cell.operands && <ul>{cell.operands.map((operand, index) =>
      <li key={index}><PeriodSource cell={operand} /></li>)}</ul>}
    {cell.reconciliation && <p>Reconciled to <PeriodSource cell={cell.reconciliation} /></p>}
  </>
}

export function Statements({ ticker }: { ticker: string }) {
  const source = useContext(SourceContext)
  const [section, setSection] = useState<keyof typeof statements>('income')
  const [years, setYears] = useState(5)
  const [period, setPeriod] = useState<'annual' | 'quarter' | 'ttm'>('annual')
  const [modeling, setModeling] = useState(false)
  const [growth, setGrowth] = useState(false)
  const [millions, setMillions] = useState(false)
  const [commonSize, setCommonSize] = useState(false)
  const [trend, setTrend] = useState('')
  const annual = period === 'annual' && !modeling
  const periodPath = companyPath(ticker, 'period-statements?section=' + section + '&period=' + period + '&limit=' + years + (modeling ? '&scope=modeling' : ''))
  const result = useApi<Row[]>(annual ? companyPath(ticker, 'financials?section=' + section + '&years=' + years) : null)
  const periodic = useApi<PeriodStatements>(annual ? null : periodPath)
  const periods = [...(periodic.data?.rows ?? [])].reverse()
  const rows = [...(result.data ?? [])].sort((a, b) => String(b[DATE]).localeCompare(String(a[DATE])))
  const industryMetrics = section === 'income' ? ['Net Interest Income', 'Net Premiums Earned', 'Operating Lease Income']
    : section === 'balance' ? ['Deposits'] : []
  const shown = [...statements[section], ...industryMetrics.filter(metric => rows.some(row => Object.hasOwn(row, metric)))]
  const denominator = section === 'income' ? 'Revenue' : 'Total Assets'
  const metricValue = (row: Row, metric: string) => {
    if (growth) return row[metric + ' YoY (%)']
    const value = row[metric], base = row[denominator]
    if (commonSize) return typeof value === 'number' && typeof base === 'number' && base > 0 ? 100 * value / base : null
    return value
  }
  const method = growth ? 'annual-yoy' : 'annual-common-size'
  const analysis = annual && (growth || commonSize) && rows.length && source ? csvBlob(
    ['ticker', 'cik', 'source_revision', 'fiscal_close', 'section', 'analysis', 'metric', 'basis', 'value_percent'],
    shown.flatMap(metric => rows.map(row => {
      const value = metricValue(row, metric)
      return [ticker, source.cik, source.revision, String(row[DATE]), section, method, metric,
        growth ? 'Prior consecutive fiscal year' : denominator, typeof value === 'number' ? value : null]
    }))) : null
  return <Panel className="statement-sheet" title={sectionLabels[section]} action={(annual ? rows.length : periods.length) > 0 &&
    <div className="controls">
      <DownloadLink href={annual ? reportPath(ticker, section, years) : periodPath + '&format=csv'} />
      {analysis && <ExportButton name={`${ticker}-${section}-${method}.csv`} data={analysis}>Export analysis CSV</ExportButton>}
    </div>}>
    <RefreshNotice result={annual ? result : periodic} label="Statements" />
    <div className="controls">
      {Object.entries(sectionLabels).map(([key, label]) => <button key={key} aria-pressed={key === section}
        onClick={() => { setSection(key as keyof typeof statements); setTrend(''); if (key === 'cash') setCommonSize(false) }}>{label}</button>)}
      <label>Reporting period <select value={period} onChange={event => {
        setPeriod(event.target.value as typeof period); setTrend(''); setGrowth(false); setCommonSize(false)
      }}>
        <option value="annual">Annual</option><option value="quarter">Quarterly</option><option value="ttm">Trailing twelve months</option>
      </select></label>
      <label><input type="checkbox" checked={modeling} onChange={event => {
        setModeling(event.target.checked); setTrend(''); setGrowth(false); setCommonSize(false)
      }} /> Modeling inputs</label>
      <label>{annual ? 'Annual periods' : 'Periods'} <select aria-label={annual ? 'Annual periods' : 'Periods'} value={years} onChange={event => setYears(+event.target.value)}>{[3, 5, 10, 20].map(n => <option key={n}>{n}</option>)}</select></label>
      {annual && <label><input type="checkbox" checked={growth} onChange={event => { setGrowth(event.target.checked); setCommonSize(false) }} /> Show YoY growth</label>}
      {annual && section !== 'cash' && <label><input type="checkbox" checked={commonSize} onChange={event => { setCommonSize(event.target.checked); setGrowth(false) }} /> Common size</label>}
      <label>Units <select value={millions ? 'M' : 'B'} disabled={growth || commonSize} onChange={event => setMillions(event.target.value === 'M')}>
        <option value="B">USD billions</option><option value="M">USD millions</option>
      </select></label>
      {annual && <a href="#quality">Filing provenance</a>}
    </div>
    {(annual ? result.data : periodic.data) && <p className="note">{(annual ? rows.length : periods.length)
      ? 'Statement CSV includes unscaled USD amounts' + (modeling ? ' or shares' : '') + (annual ? ' and YoY percentages.' : ' with source evidence.')
      : 'CSV unavailable because the selected period has no records.'}</p>}
    {!annual ? periods.length ? <>
      <p>{periodic.data?.source}{period === 'ttm' && section === 'balance' ? ' · Balances at each quarter end' : ''}</p>
      <DataTable rows={Object.keys(periods[0].cells).map(metric => ({ metric }))}
        columns={[{ key: 'metric', label: 'Metric · USD ' + (millions ? 'millions' : 'billions') + (modeling ? ' or shares' : '') },
          ...periods.map(row => ({ key: row.end, label: (period === 'quarter' ? 'Q' + row.quarter + ' · ' : '') + row.end,
            render: (_: Row[string], metric: Row) => {
              const cell = row.cells[String(metric.metric)]
              const value = cell.unit === 'shares' && cell.value !== null ? cell.value.toLocaleString('en-US') + ' shares'
                : typeof cell.value === 'number' && millions
                  ? number(cell.value / 1e6).replace(/\.00$/, '') : currency(cell.value, 'B')
              const definition = periodic.data?.definitions?.[String(metric.metric)]
              return <details><summary>{value} · {cell.status}</summary>
                {definition && <p>{definition}</p>}<PeriodSource cell={cell} />
              </details>
            } }))]} />
    </> : <Status {...periodic} empty={periodic.data?.notice ?? undefined} /> : rows.length && shown.length ? <>
      <DataTable rows={shown.map(metric => Object.fromEntries([
        ['metric', metric], ...rows.map(row => [String(row[DATE]), metricValue(row, metric)]),
      ]))} columns={[{ key: 'metric', label: growth ? 'Metric · YoY %' : commonSize ? 'Metric · % of ' + denominator.toLowerCase() : 'Metric · USD ' + (millions ? 'millions' : 'billions') },
        ...rows.map(row => ({ key: String(row[DATE]), render: growth || commonSize ? percent : millions
          ? (value: Row[string]) => typeof value === 'number' ? number(value / 1e6).replace(/\.00$/, '') : 'N/A'
          : (value: Row[string]) => currency(value, 'B') }))]} />
      <div className="controls"><label>Historical trend <select value={trend} onChange={event => setTrend(event.target.value)}><option value="">Select a line item</option>{shown.map(metric => <option key={metric}>{metric}</option>)}</select></label></div>
      {trend && shown.includes(trend) && <Chart data={toYears([...rows].reverse().map(row => ({ ...row, [trend]: metricValue(row, trend) })))} keys={[trend]} x="Year" unit={growth || commonSize ? '%' : millions ? 'USD M' : 'USD B'} />}
      <details><summary>Statement methodology</summary><p>YoY growth requires consecutive annual periods and a positive prior value. Common-size values use revenue or total assets for the same fiscal period. The source currency is USD. The analysis CSV exports percentages with the selected fiscal dates and source revision.</p></details>
    </> : <Status {...result} />}
  </Panel>
}

function PeerComparison({ companies, selected, metric, dollars, comparePeriods = false }: { companies: Company[]; selected: string[]; metric: string; dollars: boolean; comparePeriods?: boolean }) {
  const [descending, setDescending] = useState(true)
  const [period, setPeriod] = useState('')
  const [indexed, setIndexed] = useState(false)
  const [screens, setScreens] = useState<Record<string, { min: string; max: string }>>({})
  const screen = screens[metric] ?? { min: '', max: '' }
  const screening = screen.min !== '' || screen.max !== ''
  const lower = screen.min === '' ? -Infinity : Number(screen.min)
  const upper = screen.max === '' ? Infinity : Number(screen.max)
  const invalidScreen = lower > upper
  const screenUnit = dollars ? 'USD billions' : metric.includes('(%)') ? '%' : '×'
  const setScreenBound = (bound: keyof typeof screen, value: string) =>
    setScreens(previous => ({ ...previous, [metric]: { ...screen, [bound]: value } }))
  const result = useApi<Row[]>(selected.length ? '/api/benchmark?years=10&tickers=' + selected.join(',') : null)
  const latest = new Map<string, Row>()
  const annual = new Map<string, Row>()
  for (const row of result.data ?? []) {
    const ticker = String(row.Ticker)
    if ((!period || String(row[DATE]).slice(0, 4) === period) &&
      (!latest.has(ticker) || String(row[DATE]) > String(latest.get(ticker)?.[DATE]))) latest.set(ticker, row)
    if (!row[DATE]) continue
    const year = String(row[DATE]).slice(0, 4)
    const point = annual.get(year) ?? { Year: year }
    point[ticker] = row[metric]
    annual.set(year, point)
  }
  const years = [...annual.values()].sort((a, b) => String(a.Year).localeCompare(String(b.Year)))
  const sorted = selected.map(ticker => latest.get(ticker) ?? { Ticker: ticker }).sort((a, b) => {
    const x = a[metric], y = b[metric]
    if (typeof x !== 'number') return typeof y === 'number' ? 1 : 0
    if (typeof y !== 'number') return -1
    return descending ? y - x : x - y
  })
  const screened = screening ? sorted.filter(row => {
    const raw = row[metric]
    if (typeof raw !== 'number') return false
    const value = dollars ? raw / 1e9 : raw
    return value >= lower && value <= upper
  }) : sorted
  const chartKeys = screening ? screened.map(row => String(row.Ticker)) : selected
  const baseIndex = years.findIndex(row => chartKeys.every(key => typeof row[key] === 'number' && Number(row[key]) > 0))
  const indexedRows = baseIndex < 0 ? [] : years.slice(baseIndex).map(row => ({
    Year: row.Year, ...Object.fromEntries(chartKeys.map(key => [key, typeof row[key] === 'number' ? Number(row[key]) / Number(years[baseIndex][key]) * 100 : null])),
  }))
  return <Panel title="Peer comparison" className="peer-ledger" action={<button onClick={() => setDescending(!descending)} aria-label={'Value · sorted ' + (descending ? 'descending' : 'ascending') + '. Reverse order'}>Value {descending ? '↓' : '↑'}</button>}>
    <RefreshNotice result={result} label="Peer comparison" />
    {!selected.length ? <Status empty="Select at least one peer." /> : result.data ? <>
      {comparePeriods && <div className="controls">
        <label>Fiscal comparison <select value={period} onChange={event => setPeriod(event.target.value)}><option value="">Latest reported</option>{[...years].reverse().map(row => <option key={row.Year} value={String(row.Year)}>{row.Year}</option>)}</select></label>
        {dollars && <label><input type="checkbox" checked={indexed} onChange={event => setIndexed(event.target.checked)} /> Rebase to 100</label>}
        {dollars && indexed && chartKeys.length > 0 && baseIndex >= 0 && <span className="muted">Base year {years[baseIndex].Year}</span>}
      </div>}
      {comparePeriods && <details><summary>Screen selected issuers</summary>
        <div className="controls">
          <label>Minimum ({screenUnit}) <input type="number" step="any" value={screen.min} onChange={e => setScreenBound('min', e.target.value)} /></label>
          <label>Maximum ({screenUnit}) <input type="number" step="any" value={screen.max} onChange={e => setScreenBound('max', e.target.value)} /></label>
          {screening && <button type="button" onClick={() => setScreens(previous => ({ ...previous, [metric]: { min: '', max: '' } }))}>Clear screen</button>}
        </div>
        {invalidScreen ? <p role="alert">Minimum must be at most the maximum.</p>
          : screening && <p role="status">{screened.length} of {selected.length} selected issuers match. Missing values are excluded.</p>}
      </details>}
      {!invalidScreen && screened.length > 0 && <DataTable rows={screened} columns={[
        { key: 'Ticker', label: 'Company', render: value => String(value) + ' · ' + (companies.find(c => c.ticker === value)?.name ?? '') },
        dateColumn, { key: metric, render: value => valueFor(value, metric, dollars) }, { key: 'Source', render: (value, row) => row.Availability ?? value },
      ]} />}
      {!invalidScreen && (screened.length === 0 ? <Status empty="No selected issuers match this screen." />
        : dollars && indexed && baseIndex < 0 ? <Status empty="No shared fiscal closing year has a positive value for the issuers shown." />
        : <Chart data={dollars && indexed ? indexedRows : years} keys={chartKeys}
          x="Year" unit={dollars && indexed ? 'index' : dollars ? 'USD B' : metric.includes('(%)') ? '%' : '×'} />)}
      <p className="note">Trend points are grouped by fiscal closing year. The table shows actual closing dates. User-selected issuers may operate in different industries and use different revenue definitions. Incompatible measures are N/A.</p>
    </> : <Status {...result} />}
  </Panel>
}

export function RatioPage({ ticker, peers }: { ticker: string; peers: PeerOptions }) {
  const result = useApi<Ratios>(companyPath(ticker, 'ratios'))
  const [metric, setMetric] = useState('Net Profit Margin (%)')
  if (!result.data) return <Status {...result} />
  const { definitions, history } = result.data
  const category = Object.keys(definitions).find(group => metric in definitions[group])
  const current = history.at(-1)?.[metric], previous = history.at(-2)?.[metric]
  const change = typeof current === 'number' && typeof previous === 'number' ? current - previous : null
  return <div className="stack ratios-workspace">
    <RefreshNotice result={result} label="Ratio history" />
    <Panel title="Ratio history" action={<DownloadLink href={reportPath(ticker, 'ratios')} />}>
      <div className="ratio-categories" aria-label="Ratio categories">{Object.entries(definitions).map(([group, metrics]) =>
        <button key={group} aria-pressed={category === group} onClick={() => setMetric(Object.keys(metrics)[0])}>{group}</button>)}</div>
      <div className="controls"><label>Metric <select aria-label="Metric" value={metric} onChange={event => setMetric(event.target.value)}>
        {Object.entries(definitions).map(([group, metrics]) => <optgroup key={group} label={group}>
          {Object.keys(metrics).map(name => <option key={name}>{name}</option>)}</optgroup>)}
      </select></label></div>
      <p className="note">{Object.assign({}, ...Object.values(definitions))[metric]}</p>
      {current == null && <p className="note">N/A when the source fields are missing or this measure is unsuitable for the issuer.</p>}
      <dl className="forecast-readout ratio-readout">
        <div><dt>Latest period</dt><dd>{valueFor(current, metric, false)}</dd></div>
        <div><dt>Change from previous period</dt><dd>{change === null ? '—' : (change > 0 ? '+' : '') + number(change) + (metric.includes('(%)') ? ' pp' : '×')}</dd></div>
      </dl>
      <Chart data={toYears(history)} keys={[metric]} x="Year" unit={metric.includes('(%)') ? '%' : '×'} />
      <DataTable rows={[...history].reverse()} columns={[dateColumn, { key: metric, render: value => valueFor(value, metric, false) }]} />
    </Panel>
    <PeerPicker peers={peers} />
    <PeerComparison companies={peers.companies} selected={peers.selected.map(c => c.ticker)} metric={metric} dollars={false} />
  </div>
}

type PeerOptions = {
  companies: Company[]; selected: Company[]; limit: number
  add: (company: Company) => void; toggle: (company: Company) => void
}

function PeerPicker({ peers }: { peers: PeerOptions }) {
  const [query, setQuery] = useState('')
  const search = useCompanySearch(query, true)
  const full = peers.selected.length >= peers.limit
  const options = (search.data ?? []).filter(candidate => peers.selected.every(peer => peer.cik !== candidate.cik))
  function add(company: Company) {
    peers.add(company)
    setQuery('')
  }
  return <div className="controls">
    {peers.companies.map(company => {
      const selected = peers.selected.some(peer => peer.cik === company.cik)
      return <label key={company.ticker}><input type="checkbox" checked={selected} disabled={!selected && full}
        onChange={() => peers.toggle(company)} /> {company.ticker}</label>
    })}
    <form className="peer-search" role="search" aria-label="Add peer" onSubmit={event => { event.preventDefault(); if (!full && options[0]) add(options[0]) }}>
      <label>Add peer <input aria-label="Add peer · Find a comparison company" placeholder="Ticker or name" value={query} maxLength={80} disabled={full}
        autoComplete="off" onKeyDown={event => { if (event.key === 'Escape') setQuery('') }}
        onChange={event => setQuery(event.target.value)} /></label>
    </form>
    {full ? <span className="muted">Up to {peers.limit} issuers. Remove a peer to add another.</span>
      : query.trim() && <div role="group" aria-label="Peer search results">
        {options.map(company => <button key={company.ticker} onClick={() => add(company)}>{company.ticker} · {company.name}</button>)}
        <RefreshNotice result={search} label="Peer search" />
        {!options.length && <Status {...search} loadingText="Searching the SEC directory…" empty="No matching new issuers." />}
      </div>}
  </div>
}

export function Benchmark({ peers }: { peers: PeerOptions }) {
  const [metric, setMetric] = useState('Revenue')
  const metrics = [...headline, 'Gross Margin (%)', 'Net Profit Margin (%)', 'Revenue Growth (%)', 'Current Ratio']
  return <div className="stack benchmark-workspace">
    <div className="controls panel">
      <label>Comparison metric <select aria-label="Comparison metric" value={metric} onChange={event => setMetric(event.target.value)}>{metrics.map(key => <option key={key}>{key}</option>)}</select></label>
      <PeerPicker peers={peers} />
    </div>
    <PeerComparison companies={peers.companies} selected={peers.selected.map(company => company.ticker)}
      metric={metric} dollars={headline.includes(metric)} comparePeriods />
  </div>
}

export function ForecastPage({ ticker }: { ticker: string }) {
  const [horizon, setHorizon] = useState(3)
  const [model, setModel] = useState('')
  const history = useApi<Row[]>(companyPath(ticker, 'financials'))
  const result = useApi<Forecast>(companyPath(ticker, 'forecast?horizon=' + horizon + (model ? '&model=' + encodeURIComponent(model) : '')))
  const years = toYears(history.data ?? []).sort((a, b) => String(a.Year).localeCompare(String(b.Year)))
  const points = years.map(row => ({ Year: String(row.Year), Actual: row.Revenue, Projected: null as Row[string] }))
  if (points.length && result.data) points[points.length - 1].Projected = points[points.length - 1].Actual
  for (const row of result.data?.forecasts ?? []) points.push({ Year: String(row['Fiscal Year']), Actual: null, Projected: row['Forecast Revenue'] })
  const scores = [{ key: 'Model' }, { key: 'MAPE (%)', label: 'MAPE', render: percent },
    { key: 'MAE', render: money }, { key: 'RMSE', render: money }, { key: 'Test Observations', label: 'Observations' }]
  const evaluationModel = model || String(result.data?.forecasts[0]?.Model ?? '')
  const evaluationRows = (result.data?.details ?? []).filter(row => row.Model === evaluationModel)
  const selectedScore = result.data?.backtesting.find(row => row.Model === evaluationModel)
  const holdoutScore = result.data?.holdout.find(row => row.Model === evaluationModel)
  return <div className="stack">
    <RefreshNotice result={history} label="Annual history" />
    <RefreshNotice result={result} label="Forecast" />
    <Panel title="Annual revenue forecast" action={<span className="muted">USD</span>}>
      <div className="controls">
        <label>Model <select aria-label="Model" value={model} onChange={event => setModel(event.target.value)}>
          <option value="">Automatic selection</option>{['Linear Regression', 'CAGR', 'Average Growth', 'Naive'].map(name => <option key={name}>{name}</option>)}
        </select></label>
        <label>Horizon <select aria-label="Horizon" value={horizon} onChange={event => setHorizon(+event.target.value)}>{[1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n} years</option>)}</select></label>
      </div>
      {evaluationModel && <dl className="forecast-readout">
        <div><dt>{model ? 'Manual model' : 'Selected model'}</dt><dd>{evaluationModel}</dd></div>
        <div><dt>Selection MAPE</dt><dd>{percent(selectedScore?.['MAPE (%)'])}</dd></div>
        <div><dt>Holdout MAPE</dt><dd>{percent(holdoutScore?.['MAPE (%)'])}</dd></div>
      </dl>}
      {evaluationModel && !model && <p className="note">{typeof selectedScore?.['MAPE (%)'] === 'number'
        ? 'Automatic selection ranks eligible models by one-year expanding-window MAPE.'
        : 'Selection error is unavailable for this history.'}</p>}
      {history.data && result.data
        ? <Chart data={points} keys={['Actual', 'Projected']} x="Year" dashed={['Projected']} lastObserved={String(years.at(-1)?.Year ?? '')} />
        : <div className="chart-placeholder forecast-placeholder">
          <Status {...(!history.data ? history : result)} />
        </div>}
      {result.data ? <DataTable rows={result.data.forecasts} columns={[
        { key: 'Fiscal Year' }, { key: 'Forecast Revenue', render: money }, { key: 'Model' },
      ]} /> : null}
    </Panel>
    {result.data && <>
      <div className="split-grid forecast-evaluation">
        <Panel title="Expanding-window model selection"><DataTable rows={result.data.backtesting} columns={scores} /></Panel>
        <Panel title="Independent holdout"><DataTable rows={result.data.holdout} columns={scores} /></Panel>
      </div>
      <Panel title={'Historical actual vs. predicted · ' + evaluationModel}>
        <Chart data={evaluationRows} keys={['Actual', 'Predicted']} x="Fiscal Year" dashed={['Predicted']} />
        <DataTable rows={evaluationRows} columns={[
          { key: 'Fiscal Year' }, { key: 'Actual', render: money }, { key: 'Predicted', render: money },
          { key: 'Absolute Error', render: money }, { key: 'Sample' }, { key: 'Training Filed Through' },
        ]} />
      </Panel>
      {evaluationRows.length > 1 && <Panel title="Observed one-year forecast errors">
        <Chart data={evaluationRows} keys={['Absolute Error']} bars={['Absolute Error']} x="Fiscal Year" height={190} />
      </Panel>}
    </>}
    <Panel title="Forecast methodology"><p className="note">Linear regression fits a time trend. CAGR extends start-to-end growth. Average growth extends the arithmetic mean of annual changes. The naive baseline carries forward the latest revenue. Automatic selection minimizes one-year selection MAPE. With sufficient history, the final annual observation is held out of selection.</p>
      <p className="note">The independent holdout tests a single one-year prediction when eligible. No calibrated prediction intervals are available.</p>
      {result.data && <p className="note">{result.data.point_in_time
        ? 'Historical folds use revenue facts available by the prior annual filing date. Realized values use the target year’s first available annual filing.'
        : 'This evaluation uses retrospective values. Filing vintages are unavailable and restatements may affect the results.'}</p>}
    </Panel>
  </div>
}

export function ScenarioPage({ ticker }: { ticker: string }) {
  const [horizon, setHorizon] = useState(3)
  const [scenario, setScenario] = useState('Base Case')
  const [draft, setDraft] = useState<Record<string, string>>({ growth: '8', profit_margin: '20', fcf_margin: '15' })
  const [custom, setCustom] = useState<Record<string, number>>()
  const isCustom = scenario === 'Custom'
  const presets = useApi<Row[]>(companyPath(ticker, 'scenarios?horizon=' + horizon))
  const customResult = useCalculation<Row[]>(companyPath(ticker, 'scenarios'),
    isCustom && custom ? JSON.stringify({ horizon, ...custom }) : null)
  const result = isCustom ? customResult : presets
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setCustom(Object.fromEntries(Object.entries(draft).map(([key, value]) => [key, Number(value)])))
  }
  const rows = result.data?.filter(row => row.Scenario === scenario) ?? []
  const comparison = new Map<string, Row>()
  const scenarios = [...(presets.data ?? []), ...(customResult.data ?? [])]
  for (const row of scenarios) {
    const year = String(row['Fiscal Year'])
    const point = comparison.get(year) ?? { 'Fiscal Year': year }
    point[String(row.Scenario)] = row.Revenue
    comparison.set(year, point)
  }
  const firstYear = [...comparison.keys()].sort()[0]
  const finalYear = [...comparison.keys()].sort().at(-1)
  const finalRows = scenarios.filter(row => String(row['Fiscal Year']) === finalYear)
  const baseRevenue = finalRows.find(row => row.Scenario === 'Base Case')?.Revenue
  return <div className="stack"><Panel title="Scenario assumptions">
    <RefreshNotice result={presets} label="Scenario assumptions" />
    {isCustom && presets.error && !presets.data && <Status {...presets} />}
    <div className="controls">
      {['Pessimistic', 'Base Case', 'Optimistic', 'Custom'].map(name => <button key={name} aria-pressed={name === scenario} onClick={() => setScenario(name)}>{name}</button>)}
      <label>Horizon <select aria-label="Horizon" value={horizon} onChange={event => setHorizon(+event.target.value)}>{[1, 2, 3, 4, 5].map(n => <option key={n} value={n}>{n} years</option>)}</select></label>
    </div>
    {isCustom && <form className="controls assumptions" onSubmit={apply}>
      {[['growth', 'Revenue growth (%)', 200], ['profit_margin', 'Net profit margin (%)', 100], ['fcf_margin', 'Free cash flow margin (%)', 100]].map(([key, name, max]) =>
        <label key={key}>{name} <input type="number" name={String(key)} min={-100} max={max} step="any" required value={draft[String(key)]}
          onChange={event => { setDraft({ ...draft, [key]: event.target.value }); setCustom(undefined) }} /></label>)}
      <button type="submit">Apply assumptions</button>
    </form>}
    {isCustom && <p className="note">Only applied assumptions are sent for calculation. Avoid confidential details on a shared service.</p>}
    <h3 className="subhead">First-year assumptions {firstYear}</h3>
    {scenarios.length > 0 && <DataTable rows={scenarios.filter(row => String(row['Fiscal Year']) === firstYear)} columns={[
      { key: 'Scenario' }, ...['Revenue Growth (%)', 'Net Profit Margin (%)', 'Free Cash Flow Margin (%)'].map(key => ({ key, render: percent })),
    ]} />}
    <p className="note">Preset revenue growth can vary by year. The annual projections below show the selected assumptions. Scenario labels carry no probability estimates.</p>
    {result.data ? <>
      <div className="split-grid scenario-charts">
        <div><h3>Revenue by scenario</h3><Chart data={[...comparison.values()]} keys={['Pessimistic', 'Base Case', 'Optimistic', 'Custom']} x="Fiscal Year" dashed={['Custom']} /></div>
        <div><h3>{scenario} earnings and cash flow</h3><Chart data={rows} keys={['Net Income', 'Free Cash Flow']} x="Fiscal Year" zero /></div>
      </div>
      <h3 className="subhead">Final-year comparison {finalYear}</h3>
      <DataTable rows={finalRows} columns={[
        { key: 'Scenario' }, { key: 'Revenue', render: money }, { key: 'Net Income', render: money }, { key: 'Free Cash Flow', render: money },
        { key: 'Revenue delta', label: 'Revenue vs. base', render: (_, row) => money(typeof row.Revenue === 'number' && typeof baseRevenue === 'number' ? row.Revenue - baseRevenue : null) },
      ]} />
      <h3 className="subhead">{scenario} annual projections</h3>
      <DataTable rows={rows} columns={[{ key: 'Fiscal Year' }, ...['Revenue', 'Net Income', 'Free Cash Flow'].map(key => ({ key, render: money })),
        ...['Revenue Growth (%)', 'Net Profit Margin (%)', 'Free Cash Flow Margin (%)'].map(key => ({ key, render: percent }))]} />
    </> : <Status {...result} empty={isCustom ? 'Apply the assumptions to calculate a custom scenario.' : undefined} />}
  </Panel></div>
}

type ModelingChecks = {
  notice: string | null
  rows: { end: string; checks: { name: string; status: string; detail: string }[] }[]
}

function ModelingQuality({ ticker }: { ticker: string }) {
  const [period, setPeriod] = useState('')
  const result = useApi<ModelingChecks>(period ? companyPath(ticker, 'validation/modeling?period=' + period) : null)
  return <Panel title="Modeling input validation">
    <RefreshNotice result={result} label="Modeling validation" />
    <label>Validation period <select value={period} onChange={event => setPeriod(event.target.value)}>
      <option value="">Select a period</option><option value="annual">Annual</option><option value="quarter">Quarterly</option>
    </select></label>
    {period && (result.data?.rows.length ? [...result.data.rows].reverse().map(row =>
      <details key={row.end}><summary>{row.end} · {row.checks.filter(check => check.status === 'failed').length} failed</summary>
        <DataTable columns={[{ key: 'name', label: 'Check' }, { key: 'status', label: 'Status' },
          { key: 'detail', label: 'Evidence' }]} rows={row.checks} />
      </details>) : <Status {...result} empty={result.data?.notice ?? undefined} />)}
  </Panel>
}

export function DataQuality({ ticker }: { ticker: string }) {
  const result = useApi<Quality>(companyPath(ticker, 'validation'))
  const data = result.data
  if (!data) return <Status {...result} />
  return <div className="content-grid quality-workspace">
    <RefreshNotice result={result} label="Filing evidence" />
    <Panel title="Statement data coverage">
      <dl className="metrics">
        <div><dt>Financial source</dt><dd>{data.source_mode === 'snapshot' ? data.source_origin : <a href={data.source_url}>{data.source_origin}</a>}</dd></div>
        <div><dt>Served from</dt><dd>{data.source}</dd></div>
        <div><dt>Statement field coverage</dt><dd>{percent(data.completeness)} over {data.periods} fiscal periods</dd></div>
        <div><dt>Coverage basis</dt><dd><CoverageBasis quality={data} /></dd></div>
        <div><dt>Missing statement values</dt><dd>{data.missing_values}</dd></div>
        <div><dt>Accounting equation</dt><dd>{data.accounting_checks_passed} pass · {data.accounting_checks_failed} fail · {data.accounting_checks_unknown} unavailable</dd></div>
        <div><dt>Independent verification</dt><dd>{data.has_archived_reconciliation ? "Archived extraction only" : "No independent reconciliation"}</dd></div>
      </dl>
      <details><summary>Source and refresh history</summary><dl className="metrics">
        <div><dt>Source status</dt><dd>{data.freshness?.state ?? data.source_mode}</dd></div>
        <div><dt>Latest source filing</dt><dd>{data.freshness?.latest_filing ?? 'Unknown'}</dd></div>
        <div><dt>Last successful SEC retrieval</dt><dd>{data.fetched_at ?? 'Unknown'}</dd></div>
        <div><dt>Cache created</dt><dd>{data.freshness?.cache_created_at ?? 'Unknown'}</dd></div>
        <div><dt>Latest SEC refresh attempt</dt><dd>{data.freshness?.refresh_attempt_at ?? 'No recorded attempt'}</dd></div>
        <div><dt>Refresh failure</dt><dd>{data.freshness?.refresh_failure?.replaceAll('_', ' ') ?? 'None recorded'}</dd></div>
        <div><dt>Cache expiration</dt><dd>{data.freshness?.expires_at ?? 'Offline source'}</dd></div>
      </dl></details>
      {data.predecessor && <p className="note">Annual figures in this view are from {data.predecessor.name}
        {' '}before the {data.predecessor.effective} succession. <a href={data.predecessor.filing_url}>SEC succession filing</a></p>}
      <div className="controls">
        {data.has_archived_reconciliation && <DownloadLink href={companyPath(ticker, 'reconciliation.csv')}>Archived reconciliation</DownloadLink>}
        {data.has_archived_reconciliation && <span className="muted">{data.archived_reconciliation.matched} matched · {data.archived_reconciliation.differences} differences · {data.archived_reconciliation.missing_baseline} missing baseline</span>}
      </div>
      <p className="note">{data.coverage === "partial" ? "Partially supported. " : "Extracted. "}Coverage measures the presence of statement values. Financial accuracy requires separate filing checks.</p>
      {data.captured_reconciliation && <>
        <h3 className="subhead">Captured filing comparisons</h3>
        <dl className="metrics">
          <div><dt>Reported-line matches</dt><dd>{data.captured_reconciliation.reported_matches}</dd></div>
          <div><dt>Matches to summed filing lines</dt><dd>{data.captured_reconciliation.derived_matches}</dd></div>
          <div><dt>Discrepancies</dt><dd>{data.captured_reconciliation.differences.length}</dd></div>
          <div><dt>Missing extraction baselines</dt><dd>{data.captured_reconciliation.missing_baseline}</dd></div>
        </dl>
        {data.captured_reconciliation.differences.map(row => <p className="note" key={String(row.period_end) + row.metric}>
          {row.period_end} · {row.metric}. Extraction {money(row.extracted_usd)}, filing {money(row.official_usd)}. Difference {number(row.absolute_difference_usd == null ? null : Number(row.absolute_difference_usd) / 1e6, 0)} million USD. <a href={String(row.filing_url)}>Filing</a>
          {ticker === 'META' && row.period_end === '2022-12-31' && ' The extraction equals net purchases after $245 million in proceeds. The filing baseline uses gross purchases.'}
        </p>)}
      </>}
    </Panel>
    <Panel title="Fiscal periods and XBRL provenance" className="filing-panel">
      {data.period_details.map(period => <details key={period.date}>
        <summary>{period.date} · Equation {period.equation.toLowerCase()} · {period.missing.length} missing</summary>
        {!!period.missing.length && <p>Missing fields include {period.missing.join(', ')}.</p>}
        <DataTable rows={Object.entries(period.provenance).map(([metric, fact]) => ({
          metric, source: fact.derived ? fact.formula : fact.reason || fact.tag || 'Reported statement value', url: fact.filing_url, filed: fact.filed, start: fact.start, accession: fact.accession,
        }))} columns={[{ key: 'metric', label: 'Metric' }, { key: 'source', label: 'SEC tag or derivation' },
          { key: 'start', label: 'Period start' }, { key: 'filed', label: 'Filed' },
          { key: 'accession', label: 'Filing', render: (value, row) => row.url ? <a href={String(row.url)}>Annual filing</a> : value ? <a href={'https://www.sec.gov/Archives/edgar/data/' + Number(data.cik) + '/' + String(value).replaceAll('-', '') + '/' + value + '-index.html'}>{value}</a> : '—' }]} />
      </details>)}
    </Panel>
    <ModelingQuality ticker={ticker} />
    <Panel title="Methodology and limitations">
      <ul className="method">
        <li>Annual USD values use actual fiscal closing dates and come from SEC Company Facts or archived annual statements. Historical tables can reflect later restatements.</li>
        <li>Gross profit and total liabilities can be derived from available statement fields. Free cash flow is operating cash flow minus cash capital expenditures.</li>
        <li>Accounting checks require independently reported assets, liabilities and equity, with a 0.1% tolerance relative to assets.</li>
        <li>Forecasts use up to ten consecutive years. Filing-date cutoffs constrain expanding-window tests when fact history is available.</li>
        <li>Peer fiscal calendars and capex treatment can differ. Offline filing snapshots contain ten revenue periods. Coverage of other statement fields varies by period.</li>
      </ul>
    </Panel>
  </div>
}
