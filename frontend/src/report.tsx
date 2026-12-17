import { useContext, useRef, useState, type ChangeEvent } from 'react'
import { companyPath, DATE, reportPath, useApi } from './api'
import type { Forecast, Quality, Row } from './api'
import { analystEvidence, type AnalystEvidence } from './analyst-evidence'
import { CoverageBasis, DataTable, DownloadLink, ExportButton, money, number, percent, RefreshNotice, Status, valueFor } from './components'
import { SourceContext } from './source'

export default function Reports({ ticker, latest }: { ticker: string; latest: Row }) {
  const source = useContext(SourceContext)
  const [evidence, setEvidence] = useState<AnalystEvidence[]>([])
  const [evidenceError, setEvidenceError] = useState('')
  const selection = useRef(0)
  const insights = useApi<Record<string, string>>(companyPath(ticker, 'insights'))
  const forecast = useApi<Forecast>(companyPath(ticker, 'forecast?horizon=3'))
  const quality = useApi<Quality>(companyPath(ticker, 'validation'))
  const peers = useApi<Row[]>('/api/benchmark?years=10')
  const ready = [quality, insights, forecast, peers].every(item => !item.loading && !item.error)
  const year = String(latest[DATE]).slice(0, 4)
  const universe = [...new Set((peers.data ?? []).map(row => row.Ticker))].join(', ')
  const byIssuer = new Map<string, Row>()
  for (const row of peers.data ?? []) {
    if (!row.CIK || String(row[DATE]).slice(0, 4) !== year || typeof row.Revenue !== 'number') continue
    const cik = String(row.CIK)
    if (String(row[DATE]) > String(byIssuer.get(cik)?.[DATE] ?? '')) byIssuer.set(cik, row)
  }
  const comparables = [...byIssuer.values()]
  const rank = typeof latest.Revenue === 'number' && byIssuer.has(String(latest.CIK))
    ? 1 + comparables.filter(row => Number(row.Revenue) > Number(latest.Revenue)).length : null
  const projection = forecast.data?.forecasts.at(-1)
  const observations = [
    typeof latest['Revenue Growth (%)'] === 'number' && { label: 'Annual revenue growth', value: latest['Revenue Growth (%)'] },
    typeof latest['Net Profit Margin (%)'] === 'number' && { label: 'Net profit margin', value: latest['Net Profit Margin (%)'] },
    typeof latest['Free Cash Flow Margin (%)'] === 'number' && { label: 'Free cash flow margin', value: latest['Free Cash Flow Margin (%)'] },
  ].filter(item => typeof item === 'object')
  const missingEvidence = 'No eligible growth or margin observations for this fiscal year.'
  const strengths = observations.filter(item => Number(item.value) > 0)
  const weaknesses = observations.filter(item => Number(item.value) < 0)
  const sections = [
    ['Historical growth', insights.data?.['Revenue Growth']],
    ['Profitability', insights.data?.Profitability],
    ['Liquidity and leverage', [insights.data?.Liquidity, insights.data?.['Financial Leverage']].filter(Boolean).join(' ')],
    ['Cash flow', insights.data?.['Cash Flow']],
  ]
  const selectedEvidence = evidence.filter(item => item.ticker === ticker && item.cik === source?.cik)

  async function attach(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget
    const file = input.files?.[0]
    input.value = ''
    if (!file || !source) return
    const currentSelection = ++selection.current
    setEvidenceError('')
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error('Choose a research JSON file of at most 2 MiB.')
      const attached = analystEvidence(JSON.parse(await file.text()), ticker, source.cik)
      if (currentSelection === selection.current) {
        setEvidence(previous => [...previous.filter(item => item.kind !== attached.kind), attached])
      }
    } catch (error) {
      if (currentSelection === selection.current) setEvidenceError(error instanceof SyntaxError || !(error instanceof Error)
        ? 'Choose a valid CFIE research JSON file.' : error.message)
    }
  }

  const bundle = ready && source && quality.data && insights.data && forecast.data && peers.data ? {
    methodology_version: 'cfie-annual-report-1', ticker, cik: source.cik, fiscal_close: latest[DATE],
    source_revision: source.revision, units: { amounts: 'USD', percentages: 'percentage points', ratios: 'multiples' },
    overview: latest, commentary: insights.data, forecast: forecast.data, quality: quality.data,
    comparisons: { fiscal_closing_year: year, eligible_issuers: comparables, rows: peers.data, revenue_rank: rank },
    strengths, weaknesses, analyst_research: selectedEvidence.map(item => item.payload),
  } : null
  return <article className="research-document">
    <header className="report-title">
      <div><p className="report-imprint">CFIE Research · {ticker}</p><h2>Annual research report</h2><p>{latest.Company ?? ticker} · Fiscal close {latest[DATE]}</p></div>
      {ready && <div className="report-actions"><DownloadLink href={reportPath(ticker, 'research')}>Download research summary CSV</DownloadLink>
        {bundle && <ExportButton name={`${ticker}-annual-research.json`} data={bundle}>Export research JSON</ExportButton>}
        <button onClick={() => window.print()}>Print / PDF</button></div>}
    </header>
    <div className="report-body">
      <RefreshNotice result={insights} label="Commentary" />
      <RefreshNotice result={forecast} label="Forecast" />
      <RefreshNotice result={quality} label="Filing evidence" />
      <RefreshNotice result={peers} label="Peer comparison" />
      <section className="report-lead"><h3>Executive summary</h3><p>Annual revenue was {money(latest.Revenue)}, with net income of {money(latest['Net Income'])} and free cash flow of {money(latest['Free Cash Flow'])}.</p></section>
      <section><h3>Financial performance</h3><dl className="report-financials">
        <div><dt>Revenue growth</dt><dd>{percent(latest['Revenue Growth (%)'])}</dd></div>
        <div><dt>Operating margin</dt><dd>{percent(latest['Operating Margin (%)'])}</dd></div>
        <div><dt>Current ratio</dt><dd>{valueFor(latest['Current Ratio'], 'Current Ratio', false)}</dd></div>
      </dl></section>
      {insights.data ? sections.map(([title, copy]) => <section key={title}><h3>{title}</h3><p>{copy || 'No eligible annual comparisons.'}</p></section>) : <Status {...insights} />}
      <section><h3>Competitive positioning</h3>
        {peers.data ? <>
          <p>Default benchmark for fiscal closing year {year} · {universe || 'No issuers'}. Peer selections elsewhere do not change this report.</p>
          <p>{rank === null ? 'Comparable revenue is unavailable.' : `Revenue ranks ${rank} of ${comparables.length} issuers with values. Fiscal closing dates and business mixes differ.`}</p>
        </> : <Status {...peers} />}
      </section>
      <section><h3>Forecast outlook</h3>{projection
        ? <p>The {projection.Model} model projects {money(projection['Forecast Revenue'])} in fiscal {projection['Fiscal Year']}. Historical one-year errors provide context for this projection. Calibrated prediction intervals are unavailable.</p>
        : <Status {...forecast} />}</section>
      <section><h3>Financial strengths</h3><p>{!observations.length ? missingEvidence : strengths.length ? strengths.map(item => item.label + ' ' + percent(item.value)).join(' · ') : 'No positive observations among the reviewed growth and margin metrics.'}</p></section>
      <section><h3>Potential weaknesses</h3><p>{!observations.length ? missingEvidence : weaknesses.length ? weaknesses.map(item => item.label + ' ' + percent(item.value)).join(' · ') : 'No negative observations among the reviewed growth and margin metrics.'}</p></section>
      <section><details open={selectedEvidence.length ? true : undefined}><summary>Analyst research</summary>
        <div className="report-actions"><label>Attach local research JSON <input type="file" accept=".json,application/json" onChange={attach} /></label></div>
        <p className="note report-actions">Attach a CFIE annual metrics or comparable valuation result for this issuer. Files stay in this report tab and are included when you export research JSON.</p>
        {evidenceError && <p className="report-actions" role="alert">{evidenceError}</p>}
        {selectedEvidence.map(item => <section key={item.kind}>
          <h4>{item.kind === 'market' ? 'Comparable valuation' : 'Annual capital efficiency and financial health'} · {item.date}</h4>
          <p>Analyst-assisted · supplied local evidence</p>
          <DataTable rows={item.rows} columns={item.kind === 'market' ? [
            { key: 'metric', label: 'Multiple' }, { key: 'sample', label: 'Eligible peers' },
            { key: 'enterprise', label: 'Median enterprise · USD', render: money },
            { key: 'equity', label: 'Median equity · USD', render: money }, { key: 'reason', label: 'Availability' },
          ] : [{ key: 'metric', label: 'Metric' }, { key: 'value', label: 'Result', render: (value, row) => {
            if (typeof value !== 'number') return 'N/A'
            if (row.unit === 'rate') return percent(value * 100)
            return row.unit === 'score' ? number(value, 0) + ' / 9' : number(value) + '×'
          } }]} />
          <button className="report-actions" type="button" onClick={() => {
            selection.current++
            setEvidence(previous => previous.filter(entry => entry.kind !== item.kind))
          }}>Remove {item.kind === 'market' ? 'comparable valuation' : 'annual metrics'}</button>
        </section>)}
      </details></section>
      <section><h3>Data quality and limitations</h3>
        {quality.data ? <p>Statement field coverage is {percent(quality.data.completeness)} across {quality.data.periods} periods. {quality.data.accounting_checks_passed} periods passed the accounting equation check. <CoverageBasis quality={quality.data} />. Annual figures may reflect later restatements.</p> : <Status {...quality} />}
      </section>
      <section><h3>Source references</h3><p>{latest.Source} · {latest['Fetched At'] ?? 'Retrieval time unavailable'}</p>
        <p>Latest source filing {latest['Last Filing Date'] ?? 'unknown'} · {latest.Freshness ?? 'Status unavailable'}
          {latest['Refresh Failure'] && ' · Refresh failed at ' + latest['Refresh Attempt At']}</p>
        <p><a href={quality.data?.source_url}>SEC Company Facts</a> · <a href="#quality">Filing provenance</a></p>
        <div className="report-actions"><DownloadLink href={reportPath(ticker, 'financials')}>Financial statements</DownloadLink><DownloadLink href={reportPath(ticker, 'ratios')}>Financial ratios</DownloadLink></div>
      </section>
    </div>
  </article>
}
