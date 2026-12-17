import assert from 'node:assert/strict'
import path from 'node:path'
import { chromium } from 'playwright-core'
import { capture } from './model-fixture.mjs'

const browser = await chromium.launch({
  channel: process.env.CFI_BROWSER_CHANNEL || 'chrome',
  headless: true,
})
try {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 }, acceptDownloads: true,
    ignoreHTTPSErrors: process.env.CFI_BROWSER_LOCAL_TLS === '1',
  })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  const base = process.env.CFI_TEST_URL || 'http://127.0.0.1:5173'
  const screenshots = process.env.CFI_SCREENSHOTS
  const review = process.env.CFI_REVIEW_SCREENSHOTS
  const nav = (name) => page.getByRole('navigation').getByRole('link', { name })
  const watchlist = page.locator('header details.watchlist')
  async function selectWatchlist(ticker) {
    await watchlist.locator('summary').click()
    await watchlist.getByRole('button', { name: new RegExp('^' + ticker) }).click()
    assert.equal(await watchlist.getAttribute('open'), null)
  }
  const text = (value) => page.getByText(value, { exact: true }).first().waitFor()
  async function overviewReady() {
    await text('$478.83B')
    await page.getByRole('img', { name: /Revenue.*by Year/ }).first().waitFor()
    await text('Independent verification')
    await text('2028')
  }
  const startup = []
  const collect = request => {
    const url = new URL(request.url())
    if (url.pathname.startsWith('/api/')) startup.push(url.pathname)
  }
  page.on('request', collect)
  await page.goto(base)
  await overviewReady()
  await page.locator('.commentary').waitFor()
  page.off('request', collect)
  assert.equal(startup[0], '/api/company/AAPL/overview')
  assert.deepEqual(startup.sort(), ['financials', 'forecast', 'insights', 'overview', 'validation']
    .map(resource => '/api/company/AAPL/' + resource))
  await page.getByRole('columnheader', { name: 'Forecasting model' }).waitFor()
  assert.equal(await page.getByRole('navigation', { name: 'Research pages' }).getByRole('link').count(), 10)
  const overviewSections = await page.locator('.overview-content h2').allTextContents()
  assert.deepEqual(overviewSections, ['Financial summary', 'Historical financials', 'Financial performance commentary', 'Revenue forecast preview', 'Filing coverage and verification'])
  await page.getByLabel('Annual history').selectOption('3')
  await page.getByRole('img', { name: /Revenue.*by Year/ }).first().waitFor()
  await page.getByLabel('Annual history').selectOption('10')

  await nav('Financial statements').click()
  await page.getByLabel('Units').selectOption('M')
  await text('Metric · USD millions')
  await page.getByLabel('Common size').check()
  await text('Metric · % of revenue')
  await page.getByLabel('Historical trend').selectOption('Revenue')
  await page.getByRole('img', { name: /Revenue by Year · %/ }).waitFor()
  await page.getByRole('button', { name: 'Balance sheet' }).click()
  await text('Total Assets')
  await page.getByLabel('Show YoY growth').check()
  await text('Metric · YoY %')
  await page.getByRole('button', { name: 'Cash flow statement' }).click()
  await text('Capital Expenditures')
  const [csv] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'CSV' }).click()])
  assert.equal(csv.suggestedFilename(), 'AAPL-cash.csv')

  const frequency = page.getByLabel('Reporting period')
  await frequency.selectOption('quarter')
  await text('Quarterly filing contexts are unavailable for this source.')
  await text('CSV unavailable because the selected period has no records.')
  assert.equal(await page.getByRole('link', { name: 'CSV' }).count(), 0)
  const fixture = '**/period-statements?section=cash&period=ttm&limit=5'
  await page.route(fixture, route => route.fulfill({ headers: {
    'X-CFIE-Revision': route.request().headers()['x-cfie-revision'],
  }, json: {
    period: 'ttm', source: 'Synthetic browser fixture', notice: null,
    rows: [{ start: '2024-09-29', end: '2025-09-27', quarter: 4, cells: {
      'Operating Cash Flow': { value: 10000000, status: 'derived', formula: 'Sum of four standalone quarters' },
      'Capital Expenditures': { value: null, status: 'missing' },
      'Free Cash Flow': { value: null, status: 'inapplicable' },
    } }],
  } }))
  await frequency.selectOption('ttm')
  await text('10 · derived')
  await text('N/A · missing')
  await text('N/A · inapplicable')
  await page.getByText('10 · derived', { exact: true }).click()
  await text('Sum of four standalone quarters')
  assert.match(await page.getByRole('link', { name: 'CSV' }).getAttribute('href'), /period=ttm.*format=csv/)
  await frequency.selectOption('annual')
  await text('Capital Expenditures')
  await page.unroute(fixture)
  const modeling = page.getByLabel('Modeling inputs')
  await modeling.check()
  await text('Modeling filing contexts are unavailable for this source.')
  const modelingFixture = '**/period-statements?section=income&period=annual&limit=5&scope=modeling'
  await page.route(modelingFixture, route => route.fulfill({ headers: {
    'X-CFIE-Revision': route.request().headers()['x-cfie-revision'],
  }, json: {
    period: 'annual', source: 'Synthetic modeling fixture', notice: null,
    definitions: { 'Basic Weighted-Average Shares': 'Reported basic EPS denominator.' },
    rows: [{ start: '2024-09-29', end: '2025-09-27', quarter: 4, cells: {
      'Basic Weighted-Average Shares': { value: 1234567, status: 'reported', unit: 'shares', tag: 'WeightedAverageNumberOfSharesOutstandingBasic' },
    } }],
  } }))
  await page.getByRole('button', { name: 'Income statement' }).click()
  await text('1,234,567 shares · reported')
  await page.getByText('1,234,567 shares · reported', { exact: true }).click()
  await text('Reported basic EPS denominator.')
  await modeling.uncheck()
  await page.unroute(modelingFixture)

  await nav('Financial ratios').click()
  await page.getByLabel('Metric', { exact: true }).selectOption('Current Ratio')
  await text('Current assets / current liabilities')
  await page.getByRole('heading', { name: 'Peer comparison' }).waitFor()

  await nav('Peer benchmarking').click()
  await text('MSFT · Microsoft Corporation')
  await page.getByRole('button', { name: /Value · sorted descending/ }).click()
  await page.getByLabel('Fiscal comparison').selectOption('2025')
  await page.getByLabel('Rebase to 100').check()
  await page.getByRole('img', { name: /by Year · index/ }).waitFor()
  await page.getByLabel('MSFT', { exact: true }).uncheck()
  await page.getByText('MSFT · Microsoft Corporation', { exact: true }).waitFor({ state: 'hidden' })

  await nav('Revenue forecasting').click()
  await page.getByLabel('Model', { exact: true }).selectOption('Naive')
  await page.getByLabel('Horizon').selectOption('5')
  await text('2031')
  await page.getByRole('heading', { name: 'Independent holdout' }).waitFor()
  await page.getByRole('heading', { name: 'Observed one-year forecast errors' }).waitFor()

  const customRequests = []
  const trackScenarios = request => {
    const target = new URL(request.url())
    if (target.pathname.endsWith('/scenarios')) customRequests.push(request)
  }
  page.on('request', trackScenarios)
  await nav('Scenario analysis').click()
  await page.getByRole('button', { name: 'Custom', exact: true }).click()
  await page.getByLabel('Revenue growth (%)').fill('10')
  await page.getByRole('button', { name: 'Apply assumptions' }).click()
  await text('$526.72B')
  page.off('request', trackScenarios)
  assert(customRequests.every(request => !/growth|margin/.test(request.url())))
  const customPosts = customRequests.filter(request => request.method() === 'POST')
  assert.equal(customPosts.length, 1)
  assert.deepEqual(customPosts[0].postDataJSON(), { horizon: 3, growth: 10, profit_margin: 20, fcf_margin: 15 })
  await page.getByRole('img', { name: /Pessimistic.*Base Case.*Optimistic.*Custom/ }).waitFor()

  await nav('Research reports').click()
  await page.getByRole('heading', { name: 'Executive summary' }).waitFor()
  await page.emulateMedia({ media: 'print' })
  assert(!(await page.locator('.practical-topbar').isVisible()))
  assert(!(await page.getByRole('navigation', { name: 'Research pages' }).isVisible()))
  assert(await page.getByRole('heading', { name: 'Annual research report' }).isVisible())
  await capture(page, '09-report-print', 1440, 1000)
  await page.emulateMedia({ media: 'screen' })
  const [report] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('link', { name: 'Download research summary CSV' }).click(),
  ])
  assert.equal(report.suggestedFilename(), 'AAPL-research.csv')

  await nav('Data quality').click()
  await page.getByLabel('Validation period').selectOption('annual')
  await text('Filing contexts are unavailable for these checks.')
  await page.getByLabel('Validation period').selectOption('')
  await page.getByText(/2026-09-26 · Equation/).click()
  await page.getByRole('link', { name: 'Archived reconciliation' }).waitFor()
  await page.getByRole('link', { name: /Annual filing|0000320193/ }).first().waitFor()
  await capture(page, '10b-filing-provenance', 390, 844,
    page.getByRole('heading', { name: 'Fiscal periods and XBRL provenance' }))
  if (review) await page.setViewportSize({ width: 1440, height: 1000 })

  const search = page.getByRole('textbox', { name: 'Find company by name or ticker' })
  await search.fill('Microsoft')
  await page.getByRole('button', { name: /MSFT.*Microsoft Corporation/ }).first().waitFor()
  await search.press('ArrowDown')
  await capture(page, '01b-search-keyboard', 320, 740)
  if (review) await page.setViewportSize({ width: 1440, height: 1000 })
  await page.keyboard.press('Enter')
  await page.getByRole('heading', { level: 1, name: 'Microsoft Corporation' }).waitFor()
  await nav('Revenue forecasting').click()
  await text('2029')
  await page.getByRole('heading', { name: 'Independent holdout' }).waitFor()
  await page.getByRole('button', { name: 'Remove from watchlist' }).click()
  await page.reload()
  assert.equal(await page.locator('.watchlist').getByText('MSFT', { exact: true }).count(), 0)
  await page.evaluate(() => {
    localStorage.removeItem('cfi-watchlist')
    localStorage.removeItem('cfi-company')
  })
  await page.reload()

  for (const viewport of [{ width: 820, height: 1000 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport)
    await nav('Company overview').click()
    await overviewReady()
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    if (viewport.width === 390) {
      const more = page.getByRole('button', { name: /More research tabs/ })
      await more.focus()
      await more.press('Enter')
      await page.waitForFunction(() => document.getElementById('research-tabs').scrollLeft > 0)
      await page.getByRole('button', { name: /Earlier research tabs/ }).press('Enter')
    }
  }
  await nav('Peer benchmarking').click()
  await text('AAPL · Apple Inc.')
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))

  const attempts = []
  const overviewUrl = '**/api/company/AAPL/overview?*'
  await page.route(overviewUrl, async route => {
    attempts.push(Date.now())
    if (attempts.length > 2) return route.continue()
    return route.fulfill({
      status: attempts.length === 1 ? 503 : 429,
      headers: { 'retry-after': '1', 'access-control-allow-origin': new URL(base).origin, 'access-control-expose-headers': 'Retry-After' },
      json: { detail: 'Temporary fixture failure.' },
    })
  })
  await nav('Company overview').click()
  await page.reload()
  await text('$478.83B')
  assert.equal(attempts.length, 3)
  assert(attempts[1] - attempts[0] >= 950 && attempts[2] - attempts[1] >= 950)
  await page.unroute(overviewUrl)

  await page.route(overviewUrl, route => route.fulfill({
    status: 503, json: { detail: 'Financial data temporarily unavailable.' },
  }))
  await nav('Company overview').click()
  await page.reload()
  await page.getByRole('alert').getByText('Financial data temporarily unavailable.').waitFor()
  await page.unroute('**/api/company/AAPL/overview?*')
  await page.getByRole('button', { name: 'Retry request' }).click()
  await text('$478.83B')
  await nav('Financial modeling').click()
  const projectionRoute = '**/api/company/AAPL/projections'
  const calculate = page.getByRole('button', { name: 'Calculate scenarios' })
  const exportModel = page.getByRole('button', { name: 'Export model JSON' })
  for (const width of [320, 390, 820, 1440]) {
    await page.setViewportSize({ width, height: width < 680 ? 844 : 1000 })
    await page.evaluate(() => window.scrollTo(0, 0))
    if (width <= 390) {
      const action = await calculate.boundingBox()
      assert(action.y >= 0 && action.y + action.height <= 844, 'Calculate should be visible before scrolling.')
      const scrollable = page.getByRole('region', { name: 'Projection assumptions by year' })
      await scrollable.focus()
      await scrollable.press('End')
      await scrollable.press('ArrowRight')
      await page.waitForFunction(() => document.querySelector('.financial-modeling form .table-scroll').scrollLeft > 0)
      const pinned = scrollable.locator('tbody th').first()
      assert(Math.abs((await pinned.boundingBox()).x - (await scrollable.boundingBox()).x) <= 2)
    }
    await page.getByLabel('Forecast years').selectOption('1')
    await page.getByRole('button', { name: 'Opening revenue', exact: true }).press('Enter')
    const revenue = page.getByLabel('Opening revenue (USD millions)')
    assert(await revenue.evaluate(input => input === document.activeElement && input.closest('details').open))
    await revenue.fill('100')
    await calculate.click()
    const source = page.getByLabel('Opening revenue source')
    await page.getByText('Describe the filing or analyst source for this amount.').waitFor()
    assert(await source.evaluate(input => input === document.activeElement && input.getAttribute('aria-invalid') === 'true'))
    await source.fill('Synthetic browser revenue')
    await page.getByLabel('Opening operating working capital (USD millions)').fill('0')
    await page.getByLabel('Opening operating working capital source').fill('Synthetic browser opening zero')
    await page.getByLabel('Revenue method').selectOption('manual')
    await page.getByLabel('Base assumption source').fill('Synthetic browser rates')
    for (const [input, value] of [
      ['Revenue growth', '0'], ['Operating margin', '20'], ['Tax rate', '101'],
      ['D&A / revenue', '5'], ['Gross CapEx / revenue', '10'], ['Operating working capital / revenue', '0'],
    ]) await page.getByLabel(input + ' year 1', { exact: true }).fill(value)
    await calculate.click()
    const tax = page.getByLabel('Tax rate year 1', { exact: true })
    await page.waitForFunction(() => document.activeElement?.getAttribute('aria-label') === 'Tax rate year 1'
      && document.activeElement?.getAttribute('aria-invalid') === 'true')
    await page.getByText('Enter a rate of 100% or less.', { exact: true }).waitFor()
    await tax.fill('25')
    await page.route(projectionRoute, route => route.fulfill({ status: 503, json: { detail: 'Temporarily unavailable. Try again.' } }))
    await calculate.click()
    await page.getByRole('alert').filter({ hasText: 'Temporarily unavailable. Try again.' }).waitFor()
    assert.equal(await revenue.inputValue(), '100')
    assert.equal(await tax.inputValue(), '25')
    await page.unroute(projectionRoute)
    await calculate.press('Enter')
    await page.getByRole('heading', { name: 'Base projected operating financials' }).waitFor()
    await page.getByText('Analyst-assisted · Analyst annual growth where supplied', { exact: true }).waitFor()
    await page.getByRole('status').filter({ hasText: '1 of 3 scenarios calculated.' }).waitFor()
    const projectionChart = page.getByRole('img', { name: /Base by Year/ })
    const labels = projectionChart.locator('text').filter({ hasText: /M$/ })
    await labels.nth(1).waitFor()
    const ticks = await labels.allTextContents()
    assert(new Set(ticks).size > 1, 'Small FCFF amounts must have distinct axis labels: ' + ticks.join(', '))
    await page.getByText('Chart values', { exact: true }).press('Enter')
    await page.getByRole('cell', { name: '10,000,000', exact: true }).waitFor()
    const [modelDownload] = await Promise.all([page.waitForEvent('download'), exportModel.click()])
    assert.equal(modelDownload.suggestedFilename(), 'AAPL-financial-model.json')
    const stream = await modelDownload.createReadStream()
    const chunks = []
    for await (const bytes of stream) chunks.push(bytes)
    const exported = JSON.parse(Buffer.concat(chunks).toString('utf8'))
    assert.equal(exported.scenarios.base.rows[0].fcff, 10_000_000)
    assert.equal(exported.scenarios.base.opening.opening_working_capital.value, 0)
    assert.equal(exported.scenarios.base.drivers[0].growth.source, 'Synthetic browser rates')
    assert.match(exported.formulas.fcff, /NOPAT/)
    if (review && (width === 390 || width === 1440)) {
      await page.getByRole('heading', { name: 'Scenario comparison' }).evaluate(element => element.scrollIntoView())
      await page.screenshot({ path: path.join(review, width + '-modeling-result.png'), animations: 'disabled' })
    }
    await page.getByRole('link', { name: 'Open valuation' }).press('Enter')
    const estimate = page.getByRole('button', { name: 'Calculate valuation' })
    const waccField = page.getByLabel('Assumed WACC (%)')
    await waccField.fill('10')
    await page.getByLabel('WACC assumption source').fill('Synthetic browser WACC')
    await page.getByLabel('Terminal growth (%)').fill('2')
    await page.getByLabel('Terminal assumption source').fill('Synthetic browser growth')
    const valuationRoute = '**/api/company/AAPL/valuation'
    await page.route(valuationRoute, route => route.fulfill({ status: 503, json: { detail: 'Retry the same valuation.' } }))
    await estimate.press('Enter')
    await page.getByRole('alert').filter({ hasText: 'Retry the same valuation.' }).waitFor()
    assert.equal(await waccField.inputValue(), '10')
    await page.unroute(valuationRoute)
    await page.getByRole('button', { name: 'Retry valuation' }).press('Enter')
    await page.getByRole('heading', { name: 'Base valuation estimate' }).waitFor()
    await page.getByRole('button', { name: 'Excess cash and equivalents', exact: true }).press('Enter')
    const cash = page.getByLabel('Excess cash and equivalents (USD millions)')
    assert(await cash.evaluate(input => input === document.activeElement && input.closest('details').open))
    for (const key of ['cash', 'nonoperating_assets', 'debt', 'preferred', 'nci', 'other_claims', 'shares']) {
      await page.locator('#value-bridge_' + key).fill(key === 'shares' ? '1000000' : '0')
    }
    await page.getByLabel('Bridge source and share basis').fill('Synthetic single common class at the fiscal close')
    await estimate.press('Enter')
    await page.getByRole('heading', { name: 'Enterprise value sensitivity' }).waitFor()
    assert.equal(await page.locator('.sensitivity-table td').count(), 25)
    assert.match(await page.locator('.grid-base').innerText(), /125.00.*Base/)
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'Valuation results overflow at ' + width)
    const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Export valuation JSON' }).click()])
    assert.equal(download.suggestedFilename(), 'AAPL-base-valuation.json')
    const valuationBytes = []
    for await (const chunk of await download.createReadStream()) valuationBytes.push(chunk)
    const output = JSON.parse(Buffer.concat(valuationBytes).toString('utf8'))
    assert(Math.abs(output.per_share - 125) < 1e-8)
    assert.equal(output.bridge.other_claims.value, 0)
    assert.equal(output.sensitivity.length, 25)
    assert.equal(output.model_provenance.drivers[0].growth.source, 'Synthetic browser rates')
    if (review) {
      await page.getByRole('heading', { name: 'Base valuation estimate' }).evaluate(el => el.scrollIntoView())
      await page.screenshot({ path: path.join(review, width + '-valuation-result.png'), animations: 'disabled' })
      await page.getByRole('heading', { name: 'Enterprise value sensitivity' }).evaluate(el => el.scrollIntoView())
      await page.screenshot({ path: path.join(review, width + '-valuation-grid.png'), animations: 'disabled' })
    }
    if (width === 1440) {
      await capture(page, '08a-valuation-result', 1440, 1000, page.getByRole('heading', { name: 'Base valuation estimate' }))
      await page.getByLabel('WACC method').selectOption('components')
      for (const [key, value] of Object.entries({ risk_free: 4, premium: 5, beta: 1.2, debt_cost: 6, tax: 25,
        equity: 750, debt: 200, preferred: 50, preferred_cost: 7.5 })) await page.locator('#value-' + key).fill(String(value))
      await page.getByLabel('Terminal methodology').selectOption('ev_ebitda')
      await page.getByLabel('Exit multiple (×)').fill('8')
      await estimate.click()
      await page.getByText(/CAPM equity cost 10.000%/).waitFor()
      assert.deepEqual(await page.getByLabel('FCFF scenario').locator('option').allTextContents(), ['Base'])
    }
    await page.getByRole('button', { name: 'Reset valuation' }).click()
    assert.equal(await waccField.inputValue(), '')
    await page.getByRole('link', { name: 'Review financial model', exact: true }).click()
    await page.getByRole('button', { name: 'Reset model' }).click()
    assert.equal(await page.getByLabel('Forecast years').inputValue(), '5')
    assert.equal(await exportModel.count(), 0)
  }
  console.log('Analyst-assisted modeling, API retry, keyboard focus, validation, exact chart values and JSON export passed at 320, 390, 820 and 1440 px.')

  const views = {
    overview: 'Revenue and earnings',
    statements: 'Income statement',
    ratios: 'Ratio history',
    benchmark: 'Peer comparison',
    forecast: 'Annual revenue forecast',
    scenarios: 'Scenario assumptions',
    modeling: 'Financial modeling',
    valuation: 'Valuation readiness',
    reports: 'Annual research report',
    quality: 'Fiscal periods and XBRL provenance',
  }
  await page.keyboard.press('Control+k')
  assert(await search.evaluate(input => input === document.activeElement))
  await search.press('Escape')
  const captures = []
  for (const ticker of ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META']) {
    await selectWatchlist(ticker)
    await page.locator('.context time').waitFor()
    assert.match(await page.locator('.context').innerText(), /Retrieved|Retrieval time unavailable/)
    for (const [view, heading] of Object.entries(views)) {
      await page.evaluate(hash => { location.hash = hash }, view)
      await page.getByRole('heading', { name: heading, exact: true }).waitFor()
      await page.locator('main [role=status]').filter({ hasText: 'Loading financial data' }).first().waitFor({ state: 'hidden' })
      assert.equal(await page.locator('main [role=alert]').count(), 0, ticker + ' ' + view)
    }
  }
  await selectWatchlist('AAPL')
  const auditViews = { '1440-overview': '01a-overview-desktop', '820-statements': '02a-statements-tablet',
    '390-ratios': '03-ratio-history', '820-forecast': '05-forecast-tablet', '390-scenarios': '06-scenarios',
    '320-quality': '10a-quality-mobile' }
  for (const viewport of [{ width: 1440, height: 1000 }, { width: 1280, height: 900 }, { width: 1024, height: 768 }, { width: 820, height: 1000 }, { width: 390, height: 844 }, { width: 320, height: 740 }]) {
    await page.setViewportSize(viewport)
    for (const [view, heading] of Object.entries(views)) {
      await page.evaluate(hash => { location.hash = hash; window.scrollTo(0, 0) }, view)
      await page.getByRole('heading', { name: heading, exact: true }).waitFor()
      await page.waitForFunction(() => ![...document.querySelectorAll('main [role=status]')]
        .some(status => status.textContent.includes('Loading financial data')))
      assert.equal(await page.locator('main [role=alert]').count(), 0, view + ' at ' + viewport.width)
      if (view === 'forecast') await page.getByRole('img', { name: /Actual, Projected by Year/ }).waitFor()
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), view + ' at ' + viewport.width)
      if (review) await page.screenshot({ path: path.join(review, viewport.width + '-' + view + '.png'), animations: 'disabled' })
      const auditName = auditViews[viewport.width + '-' + view]
      if (auditName) await capture(page, auditName, viewport.width, viewport.height)
      if (screenshots && (viewport.width === 1440 || viewport.width === 390)) {
        const filename = (view === 'quality' ? 'provenance' : view) + (viewport.width === 390 ? '-mobile' : '') + '.png'
        if (view === 'quality') await page.locator('.filing-panel summary').first().click()
        await page.screenshot({ path: path.join(screenshots, filename), fullPage: true, animations: 'disabled' })
        captures.push(filename)
      }
    }
  }
  await page.setViewportSize({ width: 1440, height: 1000 })
  await nav('Financial statements').click()
  await search.fill('no-company-matches-test-string')
  await text('No matching companies.')
  await capture(page, '01c-search-empty')
  if (review) await page.setViewportSize({ width: 1440, height: 1000 })
  await search.fill('nvda')
  await page.locator('#company-results button').filter({ hasText: /NVDA/ }).first().waitFor()
  await search.press('ArrowDown')
  await page.keyboard.press('Enter')
  await page.getByRole('heading', { level: 1 }).filter({ hasText: /Nvidia/i }).waitFor()
  assert.equal(new URL(page.url()).hash, '#overview')
  if (process.env.CFI_BROWSER_DYNAMIC_DATA === '1') {
    await page.getByRole('button', { name: 'Add to watchlist' }).click()
    await page.reload()
    await page.getByRole('button', { name: 'Remove from watchlist' }).waitFor()
    for (const [view, heading] of Object.entries(views)) {
      await nav(({ overview: 'Company overview', statements: 'Financial statements', ratios: 'Financial ratios',
        benchmark: 'Peer benchmarking', forecast: 'Revenue forecasting', scenarios: 'Scenario analysis', modeling: 'Financial modeling',
        valuation: 'Valuation', reports: 'Research reports', quality: 'Data quality' })[view]).click()
      await page.getByRole('heading', { name: heading, exact: true }).first().waitFor()
      assert.equal(await page.locator('main [role=alert]').count(), 0, 'NVDA ' + view)
    }
    await text('No independent reconciliation')
    await nav('Peer benchmarking').click()
    const peer = page.getByRole('textbox', { name: 'Find a comparison company' })
    await peer.fill('NVDA')
    await page.getByRole('group', { name: 'Peer search results' }).getByRole('button', { name: /^NVDA/ }).click()
    await page.getByText(/^NVDA · /).waitFor()
    await page.getByLabel('NVDA', { exact: true }).click()
    await page.getByLabel('NVDA', { exact: true }).waitFor({ state: 'detached' })
    await page.getByText(/^NVDA · /).waitFor({ state: 'hidden' })
  } else {
    const unavailable = process.env.CFI_BROWSER_PUBLIC === '1'
      ? 'Financial data temporarily unavailable. Try again shortly.'
      : /No local financial data for this issuer/
    await page.getByRole('alert').getByText(unavailable).waitFor()
  }
  console.log('Dynamic directory search, keyboard selection and ' +
    (process.env.CFI_BROWSER_DYNAMIC_DATA === '1' ? 'cached issuer watchlist and peer selection' : 'offline unavailable-data state') + ' passed.')
  assert.deepEqual(errors, [])
  console.log('Browser smoke passed: ten views × five companies, six widths, model and valuation inputs, sensitivity, exports, keyboard actions, error recovery and resets.')
  if (captures.length) console.log('Captured ' + captures.join(', '))
} finally {
  await browser.close()
}
