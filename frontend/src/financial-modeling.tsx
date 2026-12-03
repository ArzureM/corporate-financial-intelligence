import { lazy, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { apiUrl, companyPath, useApi } from './api'
import { DataTable, money, Panel, Status } from './components'

const Chart = lazy(() => import('./chart'))
const scenarios = ['base', 'optimistic', 'pessimistic'] as const
type Scenario = typeof scenarios[number]
const drivers = [
  ['growth', 'Revenue growth'], ['operating_margin', 'Operating margin'], ['tax_rate', 'Tax rate'],
  ['da_ratio', 'D&A / revenue'], ['capex_ratio', 'Gross CapEx / revenue'],
  ['working_capital_ratio', 'Operating working capital / revenue'],
] as const

const outputs = [
  ['revenue', 'Revenue'], ['ebit', 'EBIT'], ['operating_tax', 'Operating tax'], ['nopat', 'NOPAT'],
  ['da', 'D&A'], ['gross_capex', 'Gross CapEx'], ['working_capital', 'Operating working capital'],
  ['change_working_capital', 'Change in working capital'], ['fcff', 'Unlevered FCFF'],
] as const

type Evidence = { value: number | null; kind: string; source: string | null; verified?: boolean; filing_url?: string }
type Readiness = {
  anchor_end: string; history: Record<string, Evidence>; defaults: Record<string, Evidence | null>;
  missing: string[]; blocked: string | null; mode: string; tax_notice: string;
}
type Draft = { revenue_method: 'manual' | 'statistical'; source: string; years: Record<string, string>[] }
type Result = {
  scenarios: Record<Scenario, {
    mode: string; rows: (Record<typeof outputs[number][0], number> & { year: number })[];
    missing: string[]; warnings: string[]; revenue_forecast: { model: string } | null;
    drivers: Record<string, Evidence | null>[]; opening: Record<string, Evidence | null>;
  }>;
  formulas: Record<string, string>;
}

const label = (name: string) => name.charAt(0).toUpperCase() + name.slice(1)
const fieldName = (name: string) => drivers.find(([key]) => key === name)?.[1] || label(name.replaceAll('_', ' '))
const emptyCase = (): Draft => ({ revenue_method: 'statistical', source: '', years: Array.from({ length: 5 }, () => ({})) })
const emptyDrafts = () => ({ base: emptyCase(), optimistic: emptyCase(), pessimistic: emptyCase() })
const serialize = (value: Draft, horizon: number) => ({
  revenue_method: value.revenue_method, source: value.source.trim() || null,
  years: value.years.slice(0, horizon).map(row => Object.fromEntries(
    Object.entries(row).filter(([name, input]) => input.trim() && (name !== 'growth' || value.revenue_method === 'manual'))
      .map(([name, input]) => [name, Number(input) / 100]),
  )),
})

function ModelingForm({ ticker, state }: { ticker: string; state: Readiness }) {
  const [horizon, setHorizon] = useState(5)
  const [active, setActive] = useState<Scenario>('base')
  const [drafts, setDrafts] = useState(emptyDrafts)
  const [opening, setOpening] = useState({ revenue: '', revenueSource: '', workingCapital: '', workingCapitalSource: '' })
  const [result, setResult] = useState<Result>()
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])

  function clearResult() {
    current.current?.abort()
    setResult(undefined)
    setError('')
    setPending(false)
  }

  function changeDraft(change: Partial<Draft>) {
    clearResult()
    setDrafts(previous => ({ ...previous, [active]: { ...previous[active], ...change } }))
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    clearResult()
    const controller = new AbortController()
    current.current = controller
    setPending(true)
    const timer = window.setTimeout(() => controller.abort('timeout'), 80_000)
    const input = {
      anchor_end: state.anchor_end, horizon,
      opening_revenue: opening.revenue.trim() ? { value: Number(opening.revenue) * 1e6, source: opening.revenueSource.trim() } : null,
      opening_working_capital: opening.workingCapital.trim() ? { value: Number(opening.workingCapital) * 1e6, source: opening.workingCapitalSource.trim() } : null,
      ...Object.fromEntries(scenarios.map(name => [name, serialize(drafts[name], horizon)])),
    }
    try {
      const response = await fetch(apiUrl(companyPath(ticker, 'projections')), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input),
        signal: controller.signal,
      })
      const payload = await response.json()
      if (!response.ok) {
        const detail = typeof payload.detail === 'string' ? payload.detail
          : Array.isArray(payload.detail) ? payload.detail.map((item: { loc: string[]; msg: string }) =>
            item.loc.slice(1).join(' · ') + ' ' + item.msg).join(' ') : 'Unable to calculate projections.'
        throw new Error(detail)
      }
      if (!controller.signal.aborted) setResult(payload as Result)
    } catch (failure) {
      if (controller.signal.reason === 'timeout') setError('The projection request timed out.')
      else if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Unable to calculate projections.')
    } finally {
      window.clearTimeout(timer)
      if (!controller.signal.aborted || controller.signal.reason === 'timeout') setPending(false)
    }
  }

  function exportModel() {
    if (!result) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a')
    link.href = url; link.download = ticker + '-financial-model.json'; link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const draft = drafts[active]
  const selected = result?.scenarios[active]
  const chart = Array.from({ length: horizon }, (_, index) => ({
    Year: String(Number(state.anchor_end.slice(0, 4)) + index + 1),
    ...Object.fromEntries(scenarios.map(name => [label(name), result?.scenarios[name]?.rows[index]?.fcff ?? null])),
  }))

  return <>
    <Panel title="Projection assumptions" className="statement-sheet" action={result && <button type="button" onClick={exportModel}>Export model JSON</button>}>
      <form onSubmit={calculate}>
        <div className="controls">
          <label>Forecast years <select value={horizon} onChange={event => { clearResult(); setHorizon(Number(event.target.value)) }}>
            {[1, 2, 3, 4, 5].map(year => <option key={year}>{year}</option>)}
          </select></label>
          <button type="button" onClick={() => {
            clearResult(); setOpening({ revenue: '', revenueSource: '', workingCapital: '', workingCapitalSource: '' })
            setDrafts(emptyDrafts()); setHorizon(5); setActive('base')
          }}>Reset model</button>
        </div>
        <details>
          <summary>Historical opening overrides</summary>
          <div className="controls">{([
            ['revenue', 'revenueSource', 'Opening revenue'],
            ['workingCapital', 'workingCapitalSource', 'Opening operating working capital'],
          ] as const).map(([key, source, title]) => <div key={key}>
            <label>{title} (USD millions) <input type="number" step="any" value={opening[key]} onChange={event => {
              clearResult(); setOpening({ ...opening, [key]: event.target.value })
            }} /></label>
            <label>{title} source <input required={opening[key] !== ''} maxLength={280} value={opening[source]} onChange={event => {
              clearResult(); setOpening({ ...opening, [source]: event.target.value })
            }} /></label>
          </div>)}</div>
        </details>
        <div className="controls" role="group" aria-label="Model scenarios">
          {scenarios.map(name => <button key={name} type="button" aria-pressed={active === name} onClick={() => setActive(name)}>{label(name)}</button>)}
        </div>
        <div className="controls">
          <label>Revenue method <select value={draft.revenue_method} onChange={event => changeDraft({ revenue_method: event.target.value as Draft['revenue_method'] })}>
            <option value="statistical">CFIE statistical forecast</option><option value="manual">Analyst annual growth</option>
          </select></label>
          <label>{label(active)} assumption source <input maxLength={280} value={draft.source} onChange={event => changeDraft({ source: event.target.value })} /></label>
        </div>
        <p className="note">Rates are percentages. Leave a rate blank to use a verified historical ratio when available. Enter 0 to use an explicit zero.</p>
        <div className="table-scroll" tabIndex={0} aria-label="Scrollable projection assumptions">
          <table><thead><tr><th scope="col">Assumption (%)</th>{draft.years.slice(0, horizon).map((_, i) =>
            <th scope="col" key={i}>Year {i + 1}</th>)}</tr></thead>
            <tbody>{drivers.filter(([key]) => key !== 'growth' || draft.revenue_method === 'manual').map(([key, title]) =>
              <tr key={key}><th scope="row">{title}</th>{draft.years.slice(0, horizon).map((row, index) => {
                const historical = state.defaults[key]
                return <td key={index}><input aria-label={title + ' year ' + (index + 1)}
                  type="number" step="any" value={row[key] ?? ''} placeholder={historical?.value == null ? '' : String(Math.round(historical.value * 10000) / 100)}
                  onChange={event => changeDraft({ years: draft.years.map((year, i) =>
                    i === index ? { ...year, [key]: event.target.value } : year) })} /></td>
              })}</tr>)}</tbody>
          </table>
        </div>
        <div className="controls"><button type="submit" disabled={pending}>Calculate scenarios</button></div>
      </form>
      {(pending || error) && <Status loading={pending} error={error} loadingText="Calculating scenarios…" />}
    </Panel>
    {result && <Panel title="Scenario comparison">
      <DataTable rows={scenarios.map(name => ({
        name: label(name), mode: result.scenarios[name].mode,
        final: result.scenarios[name].rows.at(-1)?.fcff ?? null,
      }))} columns={[{ key: 'name', label: 'Scenario' }, { key: 'mode', label: 'Input mode' },
        { key: 'final', label: 'Final year FCFF', render: money }]} />
      {chart.some(row => Object.values(row).slice(1).some(value => value !== null)) && <Chart data={chart} keys={scenarios.map(label)} x="Year" />}
    </Panel>}
    {selected && <Panel title={label(active) + ' projected operating financials'}>
      <p>{label(selected.mode)} · {selected.revenue_forecast ? 'Statistical revenue forecast: ' + selected.revenue_forecast.model : 'Analyst annual growth where supplied'}</p>
      {selected.missing.length > 0 && <ul>{selected.missing.map((gap, i) => <li key={i}>{fieldName(gap)}</li>)}</ul>}
      {selected.warnings.map(warning => <p key={warning}>{warning}</p>)}
      <DataTable rows={selected.rows} columns={[{ key: 'year', label: 'Fiscal year' },
        ...outputs.map(([key, name]) => ({ key, label: name, render: money }))]} />
      <details><summary>Input provenance and formulas</summary>
        <DataTable rows={[
          ...Object.entries(selected.opening).map(([name, item]) => ({ year: 'Opening', name: fieldName(name), kind: item?.kind, source: item?.source })),
          ...selected.drivers.flatMap((drivers, i) => Object.entries(drivers).map(([name, item]) =>
            ({ year: String(i + 1), name: fieldName(name), kind: item?.kind, source: item?.source }))),
        ]} columns={[{ key: 'year', label: 'Year' }, { key: 'name', label: 'Input' },
          { key: 'kind', label: 'Input type' }, { key: 'source', label: 'Source or method' }]} />
        <ul>{Object.entries(result.formulas).map(([name, formula]) => <li key={name}>{fieldName(name)} = {formula}</li>)}</ul>
      </details>
    </Panel>}
  </>
}

export default function FinancialModeling({ ticker }: { ticker: string }) {
  const status = useApi<Readiness>(companyPath(ticker, 'projections'))
  const state = status.data
  return <div className="content-grid financial-modeling">
    <Panel title="Financial modeling">
      {!state ? <Status {...status} /> : <>
        <p>Historical fiscal close {state.anchor_end} · {state.blocked || (state.mode === 'automated' ? 'Automated inputs available' : 'Analyst inputs required')}</p>
        {state.missing.length > 0 && <p className="note">Missing automated inputs: {state.missing.map(fieldName).join(', ')}.</p>}
        <p className="note">{state.tax_notice}</p>
        <details><summary>Historical financial inputs</summary>
          <DataTable rows={Object.entries(state.history).map(([name, item]) => ({
            name, amount: item.value, kind: item.verified ? 'Independently matched' : label(item.kind),
            source: item.source, url: item.filing_url,
          }))} columns={[{ key: 'name', label: 'Historical line item' }, { key: 'amount', label: 'USD', render: money },
            { key: 'kind', label: 'Evidence status' },
            { key: 'source', label: 'Source', render: (value, row) => row.url ? <a href={String(row.url)}>{value}</a> : value }]} />
        </details>
      </>}
    </Panel>
    {state && !state.blocked && <ModelingForm key={ticker + state.anchor_end} ticker={ticker} state={state} />}
  </div>
}
