import { lazy, useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { clearIssuer, companyPath, DATE, SourceNotice, useApi, useCompanySearch } from './api'
import type { Company } from './api'
import type { AnnualOverview } from './contracts'
import { LazyArea } from './lazy-boundary'
import { useDraftBook } from './drafts'
import { RefreshNotice, Status } from './components'
import { SourceContext } from './source'
import { Benchmark, DataQuality, ForecastPage, Overview, RatioPage, ScenarioPage, Statements } from './research'
import './styles.css'

const Reports = lazy(() => import('./report'))
const FinancialModeling = lazy(() => import('./financial-modeling'))
const Valuation = lazy(() => import('./valuation'))

const pages = {
  overview: { label: 'Company overview', short: 'Overview' },
  statements: { label: 'Financial statements', short: 'Statements' },
  ratios: { label: 'Financial ratios', short: 'Ratios' },
  benchmark: { label: 'Peers · Peer benchmarking', short: 'Peers' },
  forecast: { label: 'Revenue forecasting', short: 'Forecast' },
  scenarios: { label: 'Scenarios · Scenario analysis', short: 'Scenarios' },
  modeling: { label: 'Financial modeling', short: 'Modeling' },
  valuation: { label: 'Valuation', short: 'Valuation' },
  reports: { label: 'Research reports', short: 'Reports' },
  quality: { label: 'Data quality', short: 'Quality' },
}
type Page = keyof typeof pages
const getPage = (): Page => {
  const hash = location.hash.slice(1)
  return Object.hasOwn(pages, hash) ? hash as Page : 'overview'
}

function initialWatchlist(): string[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem('cfi-watchlist') ?? '["AAPL","MSFT","GOOGL","AMZN","META"]')
    if (Array.isArray(value)) return [...new Set(value.filter((ticker): ticker is string => typeof ticker === 'string'))]
  } catch { /* Use the default watchlist when storage is unavailable. */ }
  return ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META']
}

function initialCompanyEntries(): Company[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem('cfi-company-entries') ?? '[]')
    if (Array.isArray(value)) return value.filter((entry): entry is Company =>
      entry && typeof entry.ticker === 'string' && typeof entry.name === 'string' && /^\d{10}$/.test(entry.cik))
  } catch { /* Start from the directory when local storage is unavailable. */ }
  return []
}

function App() {
  const [ticker, setTicker] = useState(() => {
    try { return localStorage.getItem('cfi-company') || 'AAPL' } catch { return 'AAPL' }
  })
  const [page, setPage] = useState(getPage)
  const [watchlist, setWatchlist] = useState(initialWatchlist)
  const [known, setKnown] = useState(initialCompanyEntries)
  const [addedPeers, setAddedPeers] = useState<Company[]>([])
  const [excludedPeers, setExcludedPeers] = useState<string[]>([])
  const [query, setQuery] = useState('')
  const [searchOpen, setSearchOpen] = useState(false)
  const [watchlistOpened, setWatchlistOpened] = useState(false)
  const [retry, setRetry] = useState(0)
  const searchInput = useRef<HTMLInputElement>(null)
  const researchNav = useRef<HTMLElement>(null)
  const [navOverflow, setNavOverflow] = useState({ left: false, right: false })
  const showNavControls = navOverflow.left || navOverflow.right
  useEffect(() => {
    const nav = researchNav.current
    if (!nav || !nav.parentElement) return
    const container = nav.parentElement
    function measure() {
      if (!nav) return
      const overflow = nav.scrollWidth > container.clientWidth + 1
      const left = overflow && nav.scrollLeft > 1
      const right = overflow && nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 1
      setNavOverflow(previous => previous.left === left && previous.right === right ? previous : { left, right })
    }
    const observer = new ResizeObserver(measure)
    observer.observe(container)
    nav.addEventListener('scroll', measure)
    measure()
    return () => { observer.disconnect(); nav.removeEventListener('scroll', measure) }
  }, [page])
  useEffect(() => {
    const nav = researchNav.current
    const active = nav?.querySelector('[aria-current="page"]')
    if (!nav || !active) return
    const frame = nav.getBoundingClientRect()
    const item = active.getBoundingClientRect()
    if (item.right > frame.right) nav.scrollLeft += item.right - frame.right
    else if (item.left < frame.left) nav.scrollLeft -= frame.left - item.left
  }, [page, showNavControls])
  const isPeerPage = page === 'benchmark' || page === 'ratios'
  const companies = useApi<Company[]>(isPeerPage || watchlistOpened || (searchOpen && !query.trim())
    ? '/api/companies' : null)
  const search = useCompanySearch(query, searchOpen)
  const directory = useApi<{ max_peers: number }>(isPeerPage ? '/api/directory' : null)
  const [changed, setChanged] = useState('')
  const response = useApi<AnnualOverview>(companyPath(ticker, 'overview?retry=' + retry), 2)
  const overview = changed === ticker ? { ...response, data: undefined } : response
  const revision = String(overview.data?.['Source Revision'] ?? '')
  const cik = String(overview.data?.CIK ?? '')
  const { session, saveModel, saveValuation } = useDraftBook([cik, ticker, overview.data?.[DATE]].join('/'))
  const source = useMemo(() => revision && cik ? {
    ticker, cik, revision,
    changed: () => {
      clearIssuer(ticker)
      setChanged(ticker)
    },
  } : null, [ticker, cik, revision])
  const overviewCompany = overview.data?.CIK
    ? { ticker, cik: String(overview.data.CIK), name: String(overview.data['Directory Name'] ?? overview.data.Company ?? ticker) } : undefined
  const listedCompany = overviewCompany ?? companies.data?.find(item => item.ticker === ticker)
    ?? known.find(item => item.ticker === ticker)
  const identity = useApi<Company>(overview.error && !listedCompany ? companyPath(ticker, '') : null, 0)
  const company = listedCompany ?? identity.data
  const results = query.trim() ? search.data ?? [] : companies.data ?? []
  const peerLimit = directory.data?.max_peers ?? 8
  const peers = [...(companies.data ?? []), ...addedPeers]
  const selectedPeers = peers.filter(entry => !excludedPeers.includes(entry.ticker)).slice(0, peerLimit)
  const aliases = new Set([ticker, ...String(overview.data?.['Issuer Listings'] ?? '').split(',').filter(Boolean)])
  const issuer = (symbol: string) => (aliases.has(symbol) ? company : undefined)
    ?? companies.data?.find(entry => entry.ticker === symbol) ?? known.find(entry => entry.ticker === symbol)
  const matches = watchlist.filter(symbol => aliases.has(symbol))
  const watched = matches.length > 0
  // Merge only directory-confirmed matches. A saved name or CIK can predate a ticker change.
  if (matches.length > 1) {
    const keep = matches.includes(ticker) ? ticker : matches[0]
    setWatchlist(watchlist.filter(symbol => !aliases.has(symbol) || symbol === keep))
  }
  useEffect(() => {
    try { localStorage.setItem('cfi-watchlist', JSON.stringify(watchlist)) } catch { /* In-session only. */ }
  }, [watchlist])
  const peerOptions = { companies: peers, selected: selectedPeers, limit: peerLimit, add: addPeer, toggle: togglePeer }
  useEffect(() => {
    const update = () => {
      setPage(getPage())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        searchInput.current?.focus()
        searchInput.current?.select()
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])

  function addPeer(entry: Company) {
    if (selectedPeers.length >= peerLimit) return
    const existing = peers.find(peer => peer.cik === entry.cik)
    if (existing) setExcludedPeers(list => list.filter(symbol => symbol !== existing.ticker))
    else setAddedPeers(list => [...list, entry])
  }

  function togglePeer(entry: Company) {
    if (selectedPeers.some(peer => peer.ticker === entry.ticker)) {
      if (addedPeers.some(peer => peer.ticker === entry.ticker)) setAddedPeers(list => list.filter(peer => peer.ticker !== entry.ticker))
      else setExcludedPeers(list => [...list, entry.ticker])
    } else if (selectedPeers.length < peerLimit) {
      setExcludedPeers(list => list.filter(symbol => symbol !== entry.ticker))
    }
  }

  function select(next: string, fromSearch = false) {
    const entry = results.find(item => item.ticker === next)
    if (entry && !known.some(item => item.ticker === next)) setKnown(list => [...list, entry])
    if (next !== ticker) setChanged('')
    setTicker(next)
    try { localStorage.setItem('cfi-company', next) } catch { /* Keep the in-session selection. */ }
    if (fromSearch) {
      if (getPage() !== 'overview') location.hash = 'overview'
      searchInput.current?.focus()
    }
    setSearchOpen(false)
    setQuery('')
  }

  function toggleWatch() {
    const next = watched
      ? watchlist.filter(item => !aliases.has(item))
      : [...watchlist, ticker]
    const details = (company ? [...known.filter(entry => entry.ticker !== company.ticker), company] : known)
      .filter(entry => next.includes(entry.ticker))
    setKnown(details)
    try { localStorage.setItem('cfi-company-entries', JSON.stringify(details)) } catch { /* In-session metadata remains available. */ }
    setWatchlist(next)
  }

  function content() {
    if (changed === ticker) return <div role="alert" className="status status-error">
      Financial source changed. Refresh the company to load consistent figures and recalculate the model.
      <button type="button" className="retry" onClick={() => { setChanged(''); setRetry(value => value + 1) }}>Refresh company</button>
    </div>
    if (page === 'benchmark') return <Benchmark peers={peerOptions} />
    if (!overview.data) return <Status {...overview} retry={() => setRetry(value => value + 1)} />
    switch (page) {
      case 'overview': return <Overview ticker={ticker} data={overview.data} />
      case 'statements': return <Statements ticker={ticker} />
      case 'ratios': return <RatioPage ticker={ticker} peers={peerOptions} />
      case 'forecast': return <ForecastPage ticker={ticker} />
      case 'scenarios': return <ScenarioPage ticker={ticker} />
      case 'modeling': return <LazyArea name="modeling workspace">
        <FinancialModeling ticker={ticker} saved={session?.model} onModel={saveModel} />
      </LazyArea>
      case 'valuation': return <LazyArea name="valuation workspace">
        <Valuation ticker={ticker} modelDraft={session?.model} saved={session?.valuation} onSave={saveValuation} />
      </LazyArea>
      case 'reports': return <LazyArea name="report"><Reports ticker={ticker} latest={overview.data} /></LazyArea>
      case 'quality': return <DataQuality ticker={ticker} />
    }
  }

  return <>
    <a href="#workspace" className="skip" onClick={event => { event.preventDefault(); document.getElementById('workspace')?.focus() }}>Skip to research</a>
    <header className="topbar practical-topbar">
      <div className="topbar-content">
      <div className="brand"><strong>CFIE</strong></div>
      <div className="search" onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setSearchOpen(false) }}>
        <form role="search" onSubmit={event => { event.preventDefault(); if (results[0]) select(results[0].ticker, true) }}>
          <input ref={searchInput} aria-label="Find company by name or ticker" aria-controls={searchOpen ? 'company-results' : undefined} placeholder="Search company or ticker"
            value={query} maxLength={80} onFocus={() => setSearchOpen(true)} onChange={event => { setQuery(event.target.value); setSearchOpen(true) }}
            onKeyDown={event => { if (event.key === 'Escape') setSearchOpen(false); else if (event.key === 'ArrowDown') { event.preventDefault(); document.querySelector<HTMLButtonElement>('#company-results button')?.focus() } }} />
          <kbd>Ctrl / ⌘ K</kbd>
        </form>
        {searchOpen && <div className="search-results" id="company-results" onKeyDown={event => {
          const buttons = Array.from(event.currentTarget.querySelectorAll('button'))
          const index = buttons.indexOf(document.activeElement as HTMLButtonElement)
          if (event.key === 'Escape') {
            searchInput.current?.focus()
            setSearchOpen(false)
          } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault()
            const next = index + (event.key === 'ArrowDown' ? 1 : -1)
            if (next < 0) searchInput.current?.focus()
            else buttons[Math.min(next, buttons.length - 1)]?.focus()
          }
        }}>
          {results.map(result => <button key={result.ticker} onClick={() => select(result.ticker, true)}><strong>{result.ticker}</strong>{result.name}</button>)}
          <RefreshNotice result={query.trim() ? search : companies} label="Company search" />
          {!results.length && <Status loading={query.trim() ? search.loading : companies.loading} error={query.trim() ? search.error : companies.error} loadingText="Searching the SEC directory…" empty="No matching companies." />}
        </div>}
      </div>
      <details className="watchlist" onToggle={event => {
        if (event.currentTarget.open) setWatchlistOpened(true)
      }} onKeyDown={event => {
        if (event.key === 'Escape') {
          event.currentTarget.open = false
          event.currentTarget.querySelector('summary')?.focus()
        }
      }}>
        <summary>Watchlist</summary>
        <div className="watchlist-menu">
          {watchlist.map(item => <button key={item} aria-pressed={aliases.has(item)} onClick={event => {
            select(item)
            const menu = event.currentTarget.closest('details')
            if (menu) {
              menu.open = false
              menu.querySelector('summary')?.focus()
            }
          }}>
            <strong>{item}</strong><span>{issuer(item)?.name}</span>
          </button>)}
          {!watchlist.length && <p>Your watchlist is empty.</p>}
        </div>
      </details>
      </div>
    </header>
    <div className="practical-layout">
      <main id="workspace" tabIndex={-1} className={'workspace view-' + page}>
        <div className="workspace-header company-header">
          <div>
            <div className="company-name"><h1>{company?.name ?? overview.data?.Company ?? ticker}</h1><span className="company-ticker">{ticker}</span></div>
            <div className="context">
              <span>Fiscal close {overview.data?.[DATE] ? <time>{overview.data[DATE]}</time> : '—'}</span>
              <span className="source-context">{overview.data?.['Source Origin'] ? <a href="#quality">{overview.data['Source Origin']}</a> : 'Source pending'}</span>
              <span>{overview.data?.['Fetched At']
                ? 'Retrieved ' + String(overview.data['Fetched At']).replace('T', ' ').replace('+00:00', ' UTC')
                : overview.loading ? 'Retrieval time pending' : 'Retrieval time unavailable'}</span>
            </div>
            {overview.data?.['Filing conflicts'] && <p className="note" role="status">
              Conflicting filings for {overview.data['Filing conflicts']}. Affected results are unavailable. <a href="#quality">Review filing evidence</a>
            </p>}
            {overview.data?.['Industry Profile'] && overview.data['Industry Profile'] !== 'general' &&
              <p className="note">Industry profile: {overview.data['Industry Profile']}. Incompatible measures are shown as N/A.</p>}
          </div>
          {page !== 'benchmark' && <button className="button star" aria-label={watched ? 'Remove from watchlist' : 'Add to watchlist'}
            aria-pressed={watched} disabled={!overview.data && !watched} onClick={toggleWatch}>{watched ? 'Remove from watchlist' : 'Add to watchlist'}</button>}
        </div>
        <div className="research-navigation">
        <nav ref={researchNav} id="research-tabs" className="research-nav" aria-label="Research pages">
          {Object.entries(pages).map(([key, { label, short }]) => (
            <a key={key} href={'#' + key} aria-label={label} aria-current={page === key ? 'page' : undefined}>{short}</a>
          ))}
        </nav>
        {showNavControls && <div className="nav-scroll-controls">
          <button type="button" aria-controls="research-tabs" aria-disabled={!navOverflow.left}
            onClick={() => { if (navOverflow.left) researchNav.current?.scrollBy({ left: -180 }) }}>← <span className="sr-only">Earlier research tabs</span></button>
          <button type="button" aria-controls="research-tabs" aria-disabled={!navOverflow.right}
            onClick={() => { if (navOverflow.right) researchNav.current?.scrollBy({ left: 180 }) }}><span className="sr-only">More research tabs</span> →</button>
        </div>}
        </div>
        <RefreshNotice result={overview} label="Company overview" />
        <SourceNotice.Provider value={overview.notice}>
          <SourceContext.Provider value={source}>
            <div key={page + ':' + ticker + ':' + retry + ':' + revision}>{content()}</div>
          </SourceContext.Provider>
        </SourceNotice.Provider>
      </main>
    </div>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
