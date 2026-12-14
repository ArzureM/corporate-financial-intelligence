import { lazy, useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { apiUrl, companyPath, useApi } from './api'
import { currency, scaleFor } from './format'
import { useSourceFetch } from './source'
import { DataTable, ExportButton, money, Panel, RefreshNotice, ScrollTable, Status } from './components'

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

type Evidence = { value: number | null; kind: string; source: string | null; verified?: boolean; filing_url?: string; fact?: { derived?: boolean } }
type Readiness = {
  anchor_end: string; source_revision: string; history: Record<string, Evidence>; defaults: Record<string, Evidence | null>;
  missing: string[]; blocked: string | null; mode: string; tax_notice: string;
}
type Draft = { revenue_method: 'manual' | 'statistical'; source: string; years: Record<string, string>[] }
type SavedCase = { revenue_method: Draft['revenue_method']; source: string | null; years: Record<string, number | null>[] }
type OpeningValue = { value: number; source: string } | null
export type ModelInputs = Record<Scenario, SavedCase> & {
  anchor_end: string; horizon: number; opening_revenue: OpeningValue; opening_working_capital: OpeningValue;
}
export type ModelDraft = {
  horizon: number; active: Scenario; drafts: Record<Scenario, Draft>
  opening: { revenue: string; workingCapital: string; revenueSource: string; workingCapitalSource: string }
  last?: Result; dirty: boolean; available: Scenario[]
}
type ModelProps = { ticker: string; saved?: ModelDraft; onModel: (draft: ModelDraft) => void }
type ApiIssue = { loc: (string | number)[]; msg: string; ctx?: { ge?: number; le?: number } }
type Result = {
  source_revision: string; anchor_end: string; ticker: string;
  assumptions: ModelInputs;
  scenarios: Record<Scenario, {
    mode: string; rows: (Record<typeof outputs[number][0], number> & { year: number })[];
    missing: string[]; warnings: string[]; revenue_forecast: { model: string } | null;
    drivers: Record<string, Evidence | null>[]; opening: Record<string, Evidence | null>;
  }>;
  formulas: Record<string, string>;
}

const label = (name: string) => name.charAt(0).toUpperCase() + name.slice(1)
const fieldName = (name: string) => drivers.find(([key]) => key === name)?.[1] || label(name.replaceAll('_', ' '))
const openingFields = [
  ['revenue', 'revenueSource', 'opening_revenue', 'Opening revenue'],
  ['workingCapital', 'workingCapitalSource', 'opening_working_capital', 'Opening operating working capital'],
] as const
const fieldId = (location: (string | number)[]) => 'model-' + location.join('-')
function focusModelInput(form: HTMLFormElement | null, id: string) {
  const field = document.getElementById(id)
  if (!field || !form?.contains(field)) return
  const section = field.closest('details')
  if (section) section.open = true
  field.focus()
}

function explainIssue(issue: ApiIssue) {
  const bound = issue.ctx?.ge ?? issue.ctx?.le
  if (bound === undefined) return issue.msg
  const direction = issue.ctx?.ge !== undefined ? 'or more' : 'or less'
  if (issue.loc.includes('years')) return `Enter a rate of ${bound * 100}% ${direction}.`
  if (issue.loc.at(-1) === 'value') return `Enter ${bound / 1e6} USD millions ${direction}.`
  return issue.msg
}

const describeInput = (item: Evidence | null | undefined) => {
  if (item?.value == null) return 'Missing'
  const kind = item.kind === 'analyst' ? 'Analyst override'
    : item.kind === 'derived_historical' || item.fact?.derived ? 'Derived historical'
    : item.fact?.derived === false ? 'Reported'
    : label(item.kind.replaceAll('_', ' '))
  return kind + (item.value === 0 ? ' · explicit zero' : '')
}
const emptyCase = (): Draft => ({ revenue_method: 'statistical', source: '', years: Array.from({ length: 5 }, () => ({})) })
const emptyDrafts = () => ({ base: emptyCase(), optimistic: emptyCase(), pessimistic: emptyCase() })
const serialize = (value: Draft, horizon: number) => ({
  revenue_method: value.revenue_method, source: value.source.trim() || null,
  years: value.years.slice(0, horizon).map(row => Object.fromEntries(
    Object.entries(row).filter(([name, input]) => input.trim() && (name !== 'growth' || value.revenue_method === 'manual'))
      .map(([name, input]) => [name, Number(input) / 100]),
  )),
})

function ModelingForm({ ticker, state, saved, onModel }: ModelProps & { state: Readiness }) {
  const send = useSourceFetch()
  const [horizon, setHorizon] = useState(saved?.horizon ?? 5)
  const [active, setActive] = useState<Scenario>(saved?.active ?? 'base')
  const [drafts, setDrafts] = useState(() => saved?.drafts ?? emptyDrafts())
  const [opening, setOpening] = useState(saved?.opening ?? {
    revenue: '', revenueSource: '', workingCapital: '', workingCapitalSource: '',
  })
  const [last, setLast] = useState(saved?.last)
  const [dirty, setDirty] = useState(!!saved?.dirty || (!!last && last.source_revision !== state.source_revision))
  const result = dirty ? undefined : last
  const available = useMemo(() => scenarios.filter(name => {
    const path = result?.scenarios[name]
    return path && path.mode !== 'unavailable' && !path.missing.length && path.rows.length === horizon &&
      path.rows.every(row => Number.isFinite(row.fcff))
  }), [result, horizon])
  useEffect(() => {
    onModel({ active, horizon, opening, drafts, dirty, last, available })
  }, [active, horizon, opening, drafts, dirty, last, available, onModel])

  const [error, setError] = useState('')
  const [issues, setIssues] = useState<Record<string, string>>({})
  const [pending, setPending] = useState(false)
  const current = useRef<AbortController | null>(null)
  const form = useRef<HTMLFormElement>(null)
  const focusTarget = useRef<string | null>(null)
  useEffect(() => () => current.current?.abort(), [])

  useEffect(() => {
    const id = focusTarget.current
    if (!id) return
    focusTarget.current = null
    focusModelInput(form.current, id)
  }, [active, issues])

  function resolveGap(gap: string) {
    if (openingFields.some(([, , key]) => key === gap)) return fieldId([gap, 'value'])
    const annual = /^Year (\d+): (\w+)$/.exec(gap)
    if (annual) return fieldId([active, 'years', Number(annual[1]) - 1, annual[2]])
    if (drivers.some(([key]) => key === gap)) {
      const draft = drafts[active]
      const missingYear = draft.years.slice(0, horizon).findIndex(year => !year[gap]?.trim())
      return missingYear < 0 ? undefined : fieldId([active, 'years', missingYear, gap])
    }
    return undefined
  }

  function showIssues(next: Record<string, string>) {
    const id = Object.keys(next)[0]
    focusTarget.current = id
    const scenario = scenarios.find(name => id.startsWith('model-' + name + '-'))
    if (scenario) setActive(scenario)
    setIssues(next)
  }

  function fieldFeedback(id: string, hint?: string) {
    return {
      id,
      'aria-invalid': issues[id] ? true : undefined,
      'aria-describedby': [hint, issues[id] && id + '-error'].filter(Boolean).join(' ') || undefined,
    }
  }

  function issueText(id: string) {
    return issues[id] && <span className="model-field-error" id={id + '-error'}>{issues[id]}</span>
  }

  function clearResult() {
    current.current?.abort()
    setDirty(true)
    setError('')
    setIssues({})
    setPending(false)
  }

  function changeDraft(change: Partial<Draft>) {
    clearResult()
    setDrafts(previous => ({ ...previous, [active]: { ...previous[active], ...change } }))
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    clearResult()
    const invalid: Record<string, string> = {}
    for (const input of form.current?.querySelectorAll<HTMLInputElement>('input[type="number"]:invalid') ?? []) {
      if (input.validity.badInput) invalid[input.id] = 'Enter a valid number.'
    }
    for (const [key, source, field] of openingFields) {
      if (key === 'revenue' && opening[key].trim() && Number(opening[key]) <= 0) {
        invalid[fieldId([field, 'value'])] = 'Enter an opening revenue greater than zero.'
      }
      if (opening[key].trim() && !opening[source].trim()) {
        invalid[fieldId([field, 'source'])] = 'Describe the filing or analyst source for this amount.'
      }
    }
    for (const name of scenarios) {
      const values = serialize(drafts[name], horizon)
      if (values.years.some(row => Object.keys(row).length) && !values.source) {
        invalid[fieldId([name, 'source'])] = 'Describe the source for these analyst rates.'
      }
      if (values.revenue_method === 'manual') {
        values.years.forEach((row, i) => {
          if (row.growth === undefined) invalid[fieldId([name, 'years', i, 'growth'])] = 'Enter a growth rate for this year.'
        })
      }
    }
    if (Object.keys(invalid).length) {
      showIssues(invalid)
      return
    }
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
      const response = await send(apiUrl(companyPath(ticker, 'projections')), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input),
        signal: controller.signal,
      })
      const payload = await response.json().catch(() => null)
      if (controller.signal.aborted) return
      if (!response.ok) {
        if (Array.isArray(payload?.detail)) {
          const messages: string[] = []
          const fields: Record<string, string> = {}
          for (const item of payload.detail as ApiIssue[]) {
            const location = item.loc.slice(1)
            const id = fieldId(location)
            if (location.length > 1 && (scenarios.some(name => name === location[0])
              || openingFields.some(([, , key]) => key === location[0]))) fields[id] = explainIssue(item)
            else messages.push(item.msg)
          }
          if (Object.keys(fields).length) showIssues(fields)
          if (messages.length) setError(messages.join(' '))
          return
        }
        throw new Error(typeof payload?.detail === 'string' ? payload.detail
          : 'Unable to calculate projections. Try again.')
      }
      if (payload?.blocked) throw new Error(payload.blocked)
      if (!scenarios.every(name => Array.isArray(payload?.scenarios?.[name]?.rows))) {
        throw new Error('The financial service returned an incomplete response. Try again.')
      }
      if (payload.ticker !== ticker || payload.anchor_end !== state.anchor_end || payload.source_revision !== state.source_revision) {
        throw new Error('Financial inputs changed. Refresh the company and recalculate.')
      }
      setLast(payload as Result)
      setDirty(false)
    } catch (failure) {
      if (controller.signal.reason === 'timeout') setError('The projection request timed out. Try again.')
      else if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Unable to calculate projections.')
    } finally {
      window.clearTimeout(timer)
      if (current.current === controller) setPending(false)
    }
  }

  const draft = drafts[active]
  const selected = result?.scenarios[active]
  const missing = state.missing.filter(gap => {
    const openingField = openingFields.find(([, , field]) => field === gap)
    if (openingField) return !opening[openingField[0]].trim()
    return !drivers.some(([key]) => key === gap) || !!resolveGap(gap)
  })
  const scale = scaleFor(scenarios.map(name => result?.scenarios[name].rows.at(-1)?.fcff))
  const scheduleScale = scaleFor(selected?.rows.flatMap(row => outputs.map(([key]) => row[key])) ?? [])
  const chart = Array.from({ length: horizon }, (_, index) => ({
    Year: String(Number(state.anchor_end.slice(0, 4)) + index + 1),
    ...Object.fromEntries(scenarios.map(name => [label(name), result?.scenarios[name]?.rows[index]?.fcff ?? null])),
  }))

  return <>
    <Panel title="Projection assumptions" className="statement-sheet" action={result && <ExportButton name={ticker + '-financial-model.json'} data={result}>Export model JSON</ExportButton>}>
      <form ref={form} onSubmit={calculate} noValidate>
        <p className="model-readiness">Historical fiscal close {state.anchor_end} · {state.mode === 'automated' ? 'Automated inputs available' : 'Analyst inputs required'}</p>
        {missing.length > 0 && <div className="model-gaps">
          <p>Supply values where verified inputs are unavailable.</p>
          <ul>{missing.map(gap => {
            const id = resolveGap(gap)
            return <li key={gap}>{id
              ? <button type="button" className="model-jump" onClick={() => focusModelInput(form.current, id)}>{fieldName(gap)}</button>
              : gap}</li>
          })}</ul>
        </div>}
        <div className="controls">
          <label>Forecast years <select value={horizon} onChange={event => { clearResult(); setHorizon(Number(event.target.value)) }}>
            {[1, 2, 3, 4, 5].map(year => <option key={year}>{year}</option>)}
          </select></label>
          <button type="button" onClick={() => {
            clearResult(); setOpening({ revenue: '', revenueSource: '', workingCapital: '', workingCapitalSource: '' })
            setDrafts(emptyDrafts()); setHorizon(5); setActive('base'); setLast(undefined); setDirty(false)
          }}>Reset model</button>
        </div>
        <details className="model-opening">
          <summary>Historical opening overrides</summary>
          <p className="muted" id="opening-hint">Enter amounts in USD millions. Each override needs a filing reference or an analyst source description.</p>
          <div className="model-opening-fields">{openingFields.map(([key, source, field, title]) => {
            const valueId = fieldId([field, 'value'])
            const sourceId = fieldId([field, 'source'])
            return <div key={key}>
              <label>{title} (USD millions)
                <input {...fieldFeedback(valueId, 'opening-hint')} type="number" step="any" value={opening[key]} onChange={event => {
                  clearResult(); setOpening({ ...opening, [key]: event.target.value })
                }} />
              </label>
              {issueText(valueId)}
              <label>{title} source
                <input {...fieldFeedback(sourceId, 'opening-hint')} required={opening[key].trim() !== ''} maxLength={280} value={opening[source]} onChange={event => {
                  clearResult(); setOpening({ ...opening, [source]: event.target.value })
                }} />
              </label>
              {issueText(sourceId)}
            </div>
          })}</div>
        </details>
        <div className="controls" role="group" aria-label="Model scenarios">
          {scenarios.map(name => <button key={name} type="button" aria-pressed={active === name} onClick={() => setActive(name)}>{label(name)}</button>)}
        </div>
        <div className="controls">
          <label>Revenue method <select value={draft.revenue_method} onChange={event => changeDraft({ revenue_method: event.target.value as Draft['revenue_method'] })}>
            <option value="statistical">CFIE statistical forecast</option><option value="manual">Analyst annual growth</option>
          </select></label>
          <label>{label(active)} assumption source <input {...fieldFeedback(fieldId([active, 'source']), 'rates-hint')} maxLength={280} value={draft.source} onChange={event => changeDraft({ source: event.target.value })} /></label>
        </div>
        {issueText(fieldId([active, 'source']))}
        <p className="note" id="rates-hint">Enter rates as percentages and describe their source. Blank cells use a verified historical ratio when available. Enter 0 for an explicit zero.</p>
        <ScrollTable label="Projection assumptions by year">
          <table><thead><tr><th scope="col">Assumption (%)</th>{draft.years.slice(0, horizon).map((_, i) =>
            <th scope="col" key={i}>Year {i + 1}</th>)}</tr></thead>
            <tbody>{drivers.filter(([key]) => key !== 'growth' || draft.revenue_method === 'manual').map(([key, title]) =>
              <tr key={key}><th scope="row">{title}</th>{draft.years.slice(0, horizon).map((row, index) => {
                const historical = state.defaults[key]
                const id = fieldId([active, 'years', index, key])
                return <td key={index}><input {...fieldFeedback(id, 'rates-hint')} aria-label={title + ' year ' + (index + 1)}
                  type="number" step="any" value={row[key] ?? ''} placeholder={historical?.value == null ? '' : String(Math.round(historical.value * 10000) / 100)}
                  onChange={event => changeDraft({ years: draft.years.map((year, i) =>
                    i === index ? { ...year, [key]: event.target.value } : year) })} />{issueText(id)}</td>
              })}</tr>)}</tbody>
          </table>
        </ScrollTable>
        <details><summary>Tax assumptions and limitations</summary><p className="note">{state.tax_notice}</p></details>
        <div className="model-actions">
          <button type="submit" aria-disabled={pending}>Calculate scenarios</button>
          {available.length > 0 && <a className="button" href="#valuation">Open valuation</a>}
          {error && <Status error={error} />}
          <span role="status">{pending ? 'Calculating scenarios…' : result
            ? `${scenarios.filter(name => result.scenarios[name].rows.length).length} of ${scenarios.length} scenarios calculated.`
            : Object.keys(issues).length ? 'Review the highlighted inputs.' : dirty ? 'Draft edited. Recalculate before valuation.' : ''}</span>
        </div>
      </form>
    </Panel>
    {result && <Panel title="Scenario comparison">
      {!available.length && <p className="note">No scenario has complete FCFF. Review the missing inputs below.</p>}
      <DataTable rows={scenarios.map(name => ({
        name: label(name), mode: result.scenarios[name].mode,
        final: result.scenarios[name].rows.at(-1)?.fcff ?? null,
      }))} columns={[{ key: 'name', label: 'Scenario' }, { key: 'mode', label: 'Input mode' },
        { key: 'final', label: 'Final year FCFF', render: value => currency(value, scale) }]} />
      {chart.some(row => Object.values(row).slice(1).some(value => value !== null)) && <Chart data={chart} keys={scenarios.map(label)} x="Year" />}
    </Panel>}
    {selected && <Panel title={label(active) + ' projected operating financials'}>
      <p>{label(selected.mode)} · {selected.revenue_forecast ? 'Statistical revenue forecast: ' + selected.revenue_forecast.model : 'Analyst annual growth where supplied'}</p>
      {selected.missing.length > 0 && <ul className="model-result-gaps">{selected.missing.map(gap => {
        const id = resolveGap(gap)
        return <li key={gap}>{id
          ? <button type="button" className="model-jump" onClick={() => focusModelInput(form.current, id)}>{gap.replace(/\w+$/, fieldName(gap.split(' ').at(-1)!))}</button>
          : gap}</li>
      })}</ul>}
      {selected.warnings.map(warning => <p key={warning}>{warning}</p>)}
      <DataTable rows={selected.rows} columns={[{ key: 'year', label: 'Fiscal year' },
        ...outputs.map(([key, name]) => ({ key, label: name, render: (value: number | string | null | undefined) => currency(value, scheduleScale) }))]} />
      <details><summary>Input provenance and formulas</summary>
        <DataTable rows={[
          ...Object.entries(selected.opening).map(([name, item]) => ({ year: 'Opening', name: fieldName(name), kind: describeInput(item), source: item?.source })),
          ...selected.drivers.flatMap((drivers, i) => Object.entries(drivers).map(([name, item]) =>
            ({ year: String(i + 1), name: fieldName(name), kind: describeInput(item), source: item?.source }))),
        ]} columns={[{ key: 'year', label: 'Year' }, { key: 'name', label: 'Input' },
          { key: 'kind', label: 'Input type' }, { key: 'source', label: 'Source or method' }]} />
        <ul>{Object.entries(result.formulas).map(([name, formula]) => <li key={name}>{fieldName(name)} = {formula}</li>)}</ul>
      </details>
    </Panel>}
  </>
}

export default function FinancialModeling({ ticker, saved, onModel }: ModelProps) {
  const status = useApi<Readiness>(companyPath(ticker, 'projections'))
  const state = status.data
  return <div className="content-grid financial-modeling">
    <Panel title="Financial modeling">
      <RefreshNotice result={status} label="Model inputs" />
      {!state ? <Status {...status} /> : <>
        {state.blocked && <p>Historical fiscal close {state.anchor_end} · {state.blocked}</p>}
        <details><summary>Historical financial inputs</summary>
          <DataTable rows={Object.entries(state.history).map(([name, item]) => ({
            name, amount: item.value, kind: describeInput(item) + (item.verified ? ' · independently matched' : ''),
            source: item.source, url: item.filing_url,
          }))} columns={[{ key: 'name', label: 'Historical line item' }, { key: 'amount', label: 'USD', render: money },
            { key: 'kind', label: 'Evidence status' },
            { key: 'source', label: 'Source', render: (value, row) => row.url ? <a href={String(row.url)}>{value}</a> : value }]} />
        </details>
      </>}
    </Panel>
    {state && !state.blocked && <ModelingForm key={ticker + state.anchor_end} ticker={ticker} state={state}
      saved={saved} onModel={onModel} />}
  </div>
}
