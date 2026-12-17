import { useEffect, useRef, useState, type FormEvent } from 'react'
import { companyPath, submitModel, useApi } from './api'
import { axisDigits, currency, distinctDigits, exact } from './format'
import { useSourceFetch } from './source'
import { DataTable, ExportButton, number, Panel, RefreshNotice, ScrollTable, Status } from './components'
import type { ModelDraft, ModelInputs } from './financial-modeling'

const methods = { growth: 'Perpetuity growth', ev_ebit: 'EV / EBIT', ev_ebitda: 'EV / EBITDA' }
type Method = keyof typeof methods
const bridgeFields = {
  cash: 'Excess cash and equivalents', nonoperating_assets: 'Other nonoperating assets',
  debt: 'Interest-bearing debt', preferred: 'Preferred equity', nci: 'Noncontrolling interests, including redeemable',
  other_claims: 'Other senior claims', shares: 'Period-end common shares',
}
type BridgeKey = keyof typeof bridgeFields
const componentFields = [
  ['risk_free', 'Risk-free rate (%)', -100, 100, 100], ['premium', 'Equity risk premium (%)', 0, 100, 100],
  ['beta', 'Equity beta', -5, 10, 1], ['debt_cost', 'Marginal pre-tax debt cost (%)', 0, 100, 100],
  ['tax', 'Applicable tax rate (%)', 0, 100, 100], ['equity', 'Equity market value (USD millions)', 0, 1e9, 1e-6],
  ['debt', 'Debt market value (USD millions)', 0, 1e9, 1e-6], ['preferred', 'Preferred market value (USD millions)', 0, 1e9, 1e-6],
  ['preferred_cost', 'Preferred cost (%)', 0, 100, 100],
] as const
type Case = 'base' | 'optimistic' | 'pessimistic'
type Evidence = { value: number | null; kind: string; source: string | null }
type SensitivityCell = { wacc: number; terminal_input: number; enterprise_value: number | null; reason: string | null; base: boolean }
type Result = {
  ticker: string; anchor_end: string; scenario: Case; mode: string; projection_mode: string;
  source_revision: string | null; freshness: Record<string, string | null>; methodology_version: string; projection_version: string;
  missing: string[]; warnings: string[]; equity_missing: BridgeKey[]; per_share_reason: string | null;
  per_share_reason_code: string | null;
  equity_value: number | null; per_share: number | null; bridge: Record<BridgeKey, Evidence>;
  model_provenance: { opening?: Record<string, Evidence | null>; drivers?: Record<string, Evidence | null>[] };
  assumptions: { terminal: { method: Method; source: string }; wacc: { source: string } };
  wacc: { rate: number; weights: Record<string, number> | null; cost_of_equity: number | null; after_tax_debt_cost: number | null };
  dcf: { schedule: { year: number; fcff: number; discount_factor: number; present_value: number }[]; terminal_metric: number;
    pv_fcff: number; terminal_value: number; pv_terminal: number; enterprise_value: number; terminal_share: number | null } | null;
  sensitivity: SensitivityCell[];
}
const usd = (n: number | null) => n === null ? 'Unavailable' : currency(n, 'M', 2, false)
const pct = (n: number | null) => n === null ? 'Unavailable' : number(n * 100, 3) + '%'
const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).replaceAll('_', ' ')
const labels = Object.entries(bridgeFields) as [BridgeKey, string][]

function csvField(value: string | number | boolean | null) {
  if (value === null) return ''
  if (typeof value !== 'string') return String(value)
  // Preserve text in spreadsheets without interpreting it as a formula.
  const safe = /^[\s]*[=+@-]/.test(value) ? "'" + value : value
  return '"' + safe.replaceAll('"', '""') + '"'
}

function sensitivityCsv(result: Result) {
  const method = result.assumptions.terminal.method
  const header = ['ticker', 'fiscal_close', 'scenario', 'valuation_mode', 'projection_mode', 'source_revision',
    'valuation_methodology', 'projection_methodology', 'terminal_method', 'terminal_input_unit', 'wacc_decimal_fraction',
    'terminal_input', 'enterprise_value_usd', 'base', 'unavailable_reason', 'assumptions_json', 'freshness_json', 'model_provenance_json']
  const context = [result.ticker, result.anchor_end, result.scenario, result.mode, result.projection_mode, result.source_revision,
    result.methodology_version, result.projection_version, method, method === 'growth' ? 'decimal fraction' : 'multiple (x)']
  const evidence = [JSON.stringify(result.assumptions), JSON.stringify(result.freshness), JSON.stringify(result.model_provenance)]
  const rows = result.sensitivity.map(cell => [...context, cell.wacc, cell.terminal_input, cell.enterprise_value, cell.base,
    cell.reason, ...evidence])
  return new Blob([[header, ...rows].map(row => row.map(csvField).join(',')).join('\r\n') + '\r\n'],
    { type: 'text/csv;charset=utf-8' })
}

function GridTable({ result }: { result: Result }) {
  const { sensitivity: cells, assumptions: { terminal: { method } } } = result
  const rates = [...new Set(cells.map(cell => cell.wacc))]
  const groups = rates.map(rate => cells.filter(cell => cell.wacc === rate))
  const rateDigits = axisDigits(rates.map(rate => rate * 100), 3)
  const growth = method === 'growth'
  const columnDigits = axisDigits(groups[0].map(cell => cell.terminal_input * (growth ? 100 : 1)), growth ? 3 : 2)
  const amountDigits = distinctDigits(cells.flatMap(item => item.enterprise_value == null ? [] : [item.enterprise_value / 1e6]))
  const base = cells.find(cell => cell.base)?.enterprise_value
  return <Panel title="Enterprise value sensitivity" action={<ExportButton name={`${result.ticker}-${result.scenario}-sensitivity.csv`}
    data={sensitivityCsv(result)}>Export sensitivity CSV</ExportButton>}>
    <p>USD millions by WACC and {method === 'growth' ? 'terminal growth' : 'exit multiple'}. Each cell is a separate assumption set.</p>
    <ScrollTable label="Enterprise value sensitivity"><table className="sensitivity-table">
      <thead><tr><th scope="col">WACC</th>{groups[0].map(cell =>
        <th scope="col" key={cell.terminal_input}>{number(cell.terminal_input * (growth ? 100 : 1), columnDigits) + (growth ? '%' : '×')}</th>)}</tr></thead>
      <tbody>{groups.map(row => <tr key={row[0].wacc}><th scope="row">{number(row[0].wacc * 100, rateDigits)}%</th>
        {row.map(cell => <td key={cell.terminal_input} title={cell.enterprise_value === null ? undefined : 'USD ' + exact(cell.enterprise_value)} className={cell.base ? 'grid-base'
          : cell.enterprise_value === null || base == null ? '' : cell.enterprise_value > base ? 'grid-higher' : 'grid-lower'}>
          {cell.reason ? <details><summary>Unavailable</summary>{cell.reason}</details> : currency(cell.enterprise_value, 'M', amountDigits, false)}
          {cell.base && <strong> · Base</strong>}
        </td>)}</tr>)}</tbody>
    </table></ScrollTable>
  </Panel>
}

function Results({ result, focusBridge }: { result: Result; focusBridge: (key: BridgeKey) => void }) {
  const { dcf, wacc } = result
  const sourceRows = Object.entries(result.model_provenance.opening ?? {}).map(([name, item]) =>
    ({ name: title(name), kind: item?.kind ?? 'missing', source: item?.source }))
  const rates = result.model_provenance.drivers ?? []
  const sources = [...new Set(rates.flatMap(row => Object.values(row).map(item => item?.source).filter(Boolean)))]
  return <>
    <Panel title={title(result.scenario) + ' valuation estimate'} action={<ExportButton name={result.ticker + '-' + result.scenario + '-valuation.json'} data={result}>Export valuation JSON</ExportButton>}>
      <p role="status">{title(result.mode)} · FCFF model {result.projection_mode} · Fiscal close {result.anchor_end}</p>
      {result.missing.length > 0 && <><ul>{result.missing.map(item => <li key={item}>{item}</li>)}</ul>
        <a href="#modeling">Review financial model inputs</a></>}
      {dcf && <dl className="valuation-totals">
        <div><dt>Enterprise value · USD millions</dt><dd>{usd(dcf.enterprise_value)}</dd></div>
        <div><dt>Common equity · USD millions</dt><dd>{usd(result.equity_value)}</dd></div>
        <div><dt>Implied value · USD per share</dt><dd>{result.per_share == null ? 'Unavailable' : currency(result.per_share, '')}</dd></div>
      </dl>}
      {result.warnings.map(message => <p className="note" key={message}>{message}</p>)}
      {result.per_share_reason && <p>{result.per_share_reason}</p>}
    </Panel>
    {dcf && <Panel title="Discounted cash flow schedule">
      <DataTable rows={dcf.schedule.map(row => ({ year: row.year, fcff: usd(row.fcff), factor: number(row.discount_factor, 6),
        pv: usd(row.present_value) }))} columns={[{ key: 'year', label: 'Fiscal year' }, { key: 'fcff', label: 'FCFF · USD millions' },
        { key: 'factor', label: 'Discount factor' }, { key: 'pv', label: 'PV · USD millions' }]} />
      <DataTable rows={[
        ['Present value of annual FCFF', usd(dcf.pv_fcff)], ['Final ' + ({ growth: 'FCFF', ev_ebit: 'EBIT', ev_ebitda: 'EBITDA' }[result.assumptions.terminal.method]), usd(dcf.terminal_metric)],
        ['Terminal value', usd(dcf.terminal_value)], ['Present value of terminal value', usd(dcf.pv_terminal)],
        ['Discounted terminal value / enterprise value', pct(dcf.terminal_share)],
      ].map(([item, amount]) => ({ item, amount }))} columns={[{ key: 'item', label: 'Reconciliation' }, { key: 'amount', label: 'USD millions or %' }]} />
    </Panel>}
    {dcf && <Panel title="Enterprise-to-equity reconciliation">
      <DataTable rows={labels.map(([key, label]) => ({ item: (key === 'shares' ? '÷ ' : ['cash', 'nonoperating_assets'].includes(key) ? '+ ' : '− ') + label,
        amount: key === 'shares' && result.bridge[key].value != null ? number(result.bridge[key].value, 0) : usd(result.bridge[key].value),
        kind: result.bridge[key].kind, source: result.bridge[key].source ?? '—' }))}
        columns={[{ key: 'item', label: 'Bridge line' }, { key: 'amount', label: 'USD millions or shares' },
          { key: 'kind', label: 'Evidence' }, { key: 'source', label: 'Source' }]} />
      {(result.equity_missing.length > 0 || result.per_share_reason_code === 'missing_shares') && <div className="model-gaps">
        <p>Supply the missing bridge inputs.</p>
        <ul>{[...result.equity_missing, ...(result.bridge.shares.value === null && ['missing_shares', 'incomplete_bridge'].includes(result.per_share_reason_code ?? '') ? ['shares' as const] : [])].map(key =>
          <li key={key}><button className="model-jump" onClick={() => focusBridge(key)}>{bridgeFields[key]}</button></li>)}</ul>
      </div>}
    </Panel>}
    {result.sensitivity.length > 0 && <GridTable result={result} />}
    <Panel title="Assumptions and provenance">
      <p>WACC {pct(wacc.rate)} · {result.assumptions.wacc.source}</p>
      {wacc.weights && <p>CAPM equity cost {pct(wacc.cost_of_equity)} · After-tax debt cost {pct(wacc.after_tax_debt_cost)}<br />
        Market weights · Equity {pct(wacc.weights.equity)} · Debt {pct(wacc.weights.debt)} · Preferred {pct(wacc.weights.preferred)}</p>}
      <p>{methods[result.assumptions.terminal.method]} · {result.assumptions.terminal.source}</p>
      {sourceRows.length > 0 && <DataTable rows={sourceRows} columns={[{ key: 'name', label: 'Projection input' },
        { key: 'kind', label: 'Evidence' }, { key: 'source', label: 'Source or derivation' }]} />}
      {sources.length > 0 && <p>Annual driver sources · {sources.join(' · ')}</p>}
    </Panel>
  </>
}

type Eligibility = { eligible: boolean; reason_code: string | null; reason: string | null }

type ScenarioDraft = { mode: string; method: Method; draft: Record<string, string> }
export type ValuationDraft = { active: Case; cases: Partial<Record<Case, ScenarioDraft>> }
type DraftProps = { saved?: ValuationDraft; onSave: (state: ValuationDraft) => void }

function Calculator({ model, ticker, shares, available, saved, onSave }: DraftProps & {
  model: ModelInputs; ticker: string; shares: boolean; available: Case[]
}) {
  const bridgeFields = labels.filter(([key]) => key !== 'shares' || shares)
  const send = useSourceFetch()
  const [scenario, setScenario] = useState<Case>(saved && available.includes(saved.active) ? saved.active : available[0])
  const [cases, setCases] = useState<ValuationDraft['cases']>(saved?.cases ?? {})
  const { mode, method, draft } = cases[scenario] ?? { mode: 'direct', method: 'growth' as Method, draft: {} }
  useEffect(() => { onSave({ active: scenario, cases }) }, [cases, scenario, onSave])
  function edit(values: Partial<ScenarioDraft>) {
    invalidate()
    setCases(old => ({ ...old, [scenario]: { mode, method, draft, ...values } }))
  }
  const [result, setResult] = useState<Result>()
  const [error, setError] = useState('')
  const [retryable, setRetryable] = useState(false)
  const [issues, setIssues] = useState<Record<string, string>>({})
  const target = useRef<string | null>(null)
  const [pending, setPending] = useState(false)
  const current = useRef<AbortController | null>(null)
  const form = useRef<HTMLFormElement>(null)
  useEffect(() => () => current.current?.abort(), [])
  function invalidate() {
    current.current?.abort()
    setPending(false)
    setResult(undefined)
    setError('')
    setRetryable(false)
    setIssues({})
  }
  function change(key: string, value: string) {
    edit({ draft: { ...draft, [key]: value } })
  }
  function feedback(key: string) {
    return {
      id: 'value-' + key,
      'aria-invalid': issues[key] ? true : undefined,
      'aria-describedby': issues[key] ? 'value-' + key + '-error' : undefined,
    }
  }
  function issue(key: string) {
    return issues[key] && <span id={'value-' + key + '-error'} className="model-field-error">{issues[key]}</span>
  }
  function numeric(key: string, label: string, min: number, max: number, required = true, fallback = '', step = 'any') {
    return <div key={key}><label>{label}<input {...feedback(key)} type="number" min={min} max={max} step={step}
      required={required} value={draft[key] ?? fallback} onChange={event => change(key, event.target.value)} /></label>
      {issue(key)}</div>
  }
  function source(key: string, label: string, required = true) {
    return <div><label>{label}<input {...feedback(key)} value={draft[key] ?? ''} onChange={event => change(key, event.target.value)}
      required={required} maxLength={280} pattern=".*\S.*" /></label>{issue(key)}</div>
  }
  function focusField(key: string) {
    const field = document.getElementById('value-' + key)
    if (!field || !form.current?.contains(field)) return
    const details = field.closest('details')
    if (details) details.open = true
    field.focus({ preventScroll: true })
    field.scrollIntoView({ block: 'center' })
  }
  function focusBridge(key: BridgeKey) {
    focusField('bridge_' + key)
  }
  function showIssues(fields: Record<string, string>) {
    target.current = Object.keys(fields)[0]
    setIssues(fields)
  }
  useEffect(() => {
    if (!target.current) return
    focusField(target.current)
    target.current = null
  }, [issues])

  async function calculate(event: FormEvent) {
    event.preventDefault()
    if (pending) return
    invalidate()
    const invalid: Record<string, string> = {}
    for (const input of form.current?.querySelectorAll<HTMLInputElement>('input') ?? []) {
      const key = input.id.slice('value-'.length)
      if (!input.validity.valid) invalid[key] = input.validationMessage
      if (input.required && !input.value.trim()) invalid[key] = input.type === 'number'
        ? 'Enter an amount or rate. Use zero only when intended.' : 'Describe the source of this assumption.'
    }
    if (mode === 'direct' && method === 'growth' && draft.rate && draft.growth &&
        Number(draft.rate) - Number(draft.growth) < 1e-10) {
      invalid.growth ??= 'Terminal growth must be below WACC.'
      invalid.rate ??= 'WACC must exceed terminal growth.'
    }
    if (mode === 'components' && ['equity', 'debt', 'preferred'].every(key => draft[key] && Number(draft[key]) === 0)) {
      invalid.equity = 'Total market capital must be greater than zero.'
    }
    if (Object.keys(invalid).length) {
      showIssues(invalid)
      return
    }
    const controller = new AbortController()
    current.current = controller
    setPending(true)
    const timer = window.setTimeout(() => controller.abort('timeout'), 80000)
    const growth = method === 'growth'
    const bridge = Object.fromEntries(bridgeFields.flatMap(([key]) => draft['bridge_' + key]?.trim()
      ? [[key, Number(draft['bridge_' + key]) * (key === 'shares' ? 1 : 1e6)]] : []))
    const body = {
      projection: model, scenario,
      wacc: { mode, source: draft.wacc_source, ...(mode === 'direct' ? { rate: Number(draft.rate) / 100 }
        : Object.fromEntries(componentFields.filter(([key]) => !!draft[key]).map(([key, , , , divisor]) =>
          [key, Number(draft[key]) / divisor]))) },
      terminal: { method, value: Number(draft[method]) / (growth ? 100 : 1), source: draft.terminal_source },
      grid: { wacc_steps: Number(draft.wacc_steps ?? 2), terminal_steps: Number(draft.terminal_steps ?? 2),
        wacc_increment: Number(draft.wacc_increment ?? 1) / 100,
        terminal_increment: Number(draft[growth ? 'growth_increment' : 'multiple_increment'] ?? (growth ? .5 : 1)) / (growth ? 100 : 1) },
      bridge: Object.keys(bridge).length ? { ...bridge, ticker, anchor_end: model.anchor_end, currency: 'USD',
        share_basis: 'period_end_common', source: draft.bridge_source } : null,
    }
    try {
      const { response, payload: data } = await submitModel(send, companyPath(ticker, 'valuation'), body, controller.signal)
      if (controller.signal.aborted) return
      if (!response.ok && response.status < 500 && response.status !== 429 && response.status !== 408) {
        if (Array.isArray(data?.detail)) {
          const fields: Record<string, string> = {}
          for (const issue of data.detail) {
            const group = issue.loc[1]
            const leaf = issue.loc.at(-1)
            const key = group === 'bridge' ? 'bridge_' + leaf : leaf === 'source' ? group + '_source'
              : group === 'terminal' ? method : leaf === 'terminal_increment'
                ? (growth ? 'growth_increment' : 'multiple_increment') : leaf
            if (form.current?.elements.namedItem('value-' + key)) fields[key] = issue.msg
          }
          if (Object.keys(fields).length) showIssues(fields)
          else showIssues({ summary: data.detail[0]?.msg ?? 'Review the assumptions.' })
        } else {
          const message = typeof data?.detail === 'string' ? data.detail : 'Review the assumptions.'
          showIssues({ [response.status === 422 && growth ? 'growth' : 'summary']: message })
        }
        return
      }
      if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Valuation unavailable. Try again.')
      if (!data || !Array.isArray(data.sensitivity) || !data.wacc || !data.bridge) throw new Error('Incomplete valuation response. Try again.')
      if (data.ticker !== ticker || data.anchor_end !== model.anchor_end || data.scenario !== scenario ||
          data.assumptions?.terminal?.method !== method) throw new Error('Unexpected valuation inputs. Recalculate to continue.')
      if (!controller.signal.aborted) setResult(data)
    } catch (failure) {
      if (!controller.signal.aborted || controller.signal.reason === 'timeout') setRetryable(true)
      if (controller.signal.reason === 'timeout') setError('Valuation timed out. Try again.')
      else if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Unable to calculate. Try again.')
    } finally {
      window.clearTimeout(timer)
      if (current.current === controller) setPending(false)
    }
  }
  return <>
    <Panel title="Valuation assumptions"><form ref={form} onSubmit={calculate} noValidate>
      {Object.keys(issues).length > 0 && <div id="value-summary" className="model-gaps" role="alert" tabIndex={-1}>
        <p>Review the highlighted assumptions.</p>
        {Object.entries(issues).map(([key, message]) => key === 'summary' ? <p key={key}>{message}</p>
          : <button type="button" key={key} className="model-jump" onClick={() => focusField(key)}>{title(key)} · {message}</button>)}
      </div>}
      <div className="controls"><label>FCFF scenario <select value={scenario} onChange={e => { invalidate(); setScenario(e.target.value as Case) }}>
        {available.map(name => <option key={name} value={name}>{title(name)}</option>)}</select></label></div>
      <fieldset><legend>Weighted average cost of capital</legend>
        <div className="model-opening-fields"><label>WACC method<select value={mode} onChange={e => edit({ mode: e.target.value })}>
          <option value="direct">Direct analyst assumption</option><option value="components">Market-weighted components</option></select></label>
          {mode === 'direct' ? numeric('rate', 'Assumed WACC (%)', .0000000001, 100)
            : componentFields.map(([key, label, min, max]) => numeric(key, label, min, max, key !== 'preferred_cost' || Number(draft.preferred) > 0))}
          {source('wacc_source', 'WACC assumption source')}</div>
      </fieldset>
      <fieldset><legend>Terminal value</legend><div className="model-opening-fields">
        <label>Terminal methodology<select value={method} onChange={e => edit({ method: e.target.value as Method })}>
          {Object.entries(methods).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        {method === 'growth' ? numeric(method, 'Terminal growth (%)', -99.9999999999, 99.9999999999)
          : numeric(method, 'Exit multiple (×)', .0000000001, 100)}
        {source('terminal_source', 'Terminal assumption source')}</div>
      </fieldset>
      <details><summary>Equity bridge inputs</summary>
        <p>Enter values at {model.anchor_end} in USD millions. Include only cash and assets outside the FCFF forecast.
          Enter each senior claim once, using its settlement or market value. Zero records an explicit assumption.</p>
        <div className="model-opening-fields">{bridgeFields.map(([key, label]) => numeric('bridge_' + key,
          label + (key === 'shares' ? ' (count)' : ' (USD millions)'), key === 'shares' ? 1 : 0,
          key === 'shares' ? 1e15 : 1e9, false, '', key === 'shares' ? '1' : 'any'))}
          {source('bridge_source', shares ? 'Bridge source and share basis' : 'Bridge source', bridgeFields.some(([key]) => !!draft['bridge_' + key]))}</div>
        <p className="note">{shares && 'Document the economic basis for common shares at the fiscal close. '}Describe the treatment of leases and nonoperating cash in the source.</p>
      </details>
      <details><summary>Sensitivity ranges and increments</summary><p>Choose the number of steps on each side of the selected assumptions.</p>
        <div className="model-opening-fields">
          {numeric('wacc_steps', 'WACC steps per side', 0, 5, true, '2', '1')}
          {numeric('wacc_increment', 'WACC increment (percentage points)', .0001, 100, true, '1')}
          {numeric('terminal_steps', 'Terminal steps per side', 0, 5, true, '2', '1')}
          {method === 'growth' ? numeric('growth_increment', 'Growth increment (percentage points)', .0001, 100, true, '0.5')
            : numeric('multiple_increment', 'Multiple increment (×)', .000001, 100, true, '1')}
        </div></details>
      <div className="model-actions"><button type="submit" aria-disabled={pending}>{retryable ? 'Retry valuation' : 'Calculate valuation'}</button>
        <button type="button" onClick={() => { invalidate(); setCases({}); setScenario(available[0]) }}>Reset valuation</button>
        <span role="status">{pending ? 'Calculating valuation…' : ''}</span>
      </div>{error && <Status error={error} />}
    </form></Panel>
    {result && <Results result={result} focusBridge={focusBridge} />}
  </>
}

export default function Valuation({ ticker, modelDraft, saved, onSave }: DraftProps & { ticker: string; modelDraft?: ModelDraft }) {
  const ready = useApi<{ anchor_end: string; source_revision: string; blocked: string | null; missing: string[]; mode: string; share_eligibility: Eligibility }>(companyPath(ticker, 'projections'))
  const last = modelDraft?.last
  const model = last?.assumptions
  const available = modelDraft?.available ?? []
  const dirty = modelDraft?.dirty || (last && ready.data && last.source_revision !== ready.data.source_revision)
  const compatible = model && !dirty && available.length > 0 && last?.ticker === ticker &&
    ready.data?.anchor_end === model.anchor_end && !ready.data.blocked
  return <div className="content-grid financial-modeling valuation-workspace">
    <Panel title="Valuation readiness">
      <RefreshNotice result={ready} label="Valuation inputs" />
      {!ready.data ? <Status {...ready} /> : <>
        <p>{ticker} · Fiscal close {ready.data.anchor_end}{compatible ? ' · ' + model.horizon + '-year FCFF model' : ''}</p>
        {ready.data.blocked ? <p>{ready.data.blocked}</p> : <p>{compatible ? 'Using the last calculated financial model. '
          : 'Calculate the operating scenarios to supply projected FCFF. '}<a href="#modeling">{compatible ? 'Review financial model' : 'Open financial modeling'}</a></p>}
        {dirty && <p role="status">The draft or source has changed. Recalculate the financial model before valuation.</p>}
        {last && !dirty && !available.length && <p role="status">No scenario has complete FCFF. Review the missing model inputs.</p>}
        {compatible && available.length < 3 && <p className="note">Only scenarios with a complete FCFF schedule are available.</p>}
        {!ready.data.blocked && !ready.data.share_eligibility?.eligible && <p className="note">
          Per-share value unavailable. {ready.data.share_eligibility?.reason ?? 'Security review unavailable.'}
        </p>}
        {!compatible && !ready.data.blocked && <details><summary>Financial model readiness</summary>
          {ready.data.missing.length > 0 ? <><p>These inputs need review at the selected fiscal close.</p>
            <ul>{ready.data.missing.map(gap => <li key={gap}>{title(gap)}</li>)}</ul></> : <p>Verified operating inputs are available.</p>}
          <p>Enterprise value also requires a discount rate and terminal assumption. Common equity and per-share estimates require additional bridge evidence.</p>
        </details>}
        <p className="note">Estimates depend on the selected forecasts, capital costs and terminal assumptions.</p>
      </>}
    </Panel>
    {compatible && <Calculator ticker={ticker} model={model} shares={ready.data?.share_eligibility?.eligible === true}
      available={available} saved={saved} onSave={onSave} />}
  </div>
}
