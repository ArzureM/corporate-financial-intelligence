import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright-core'
import { base, capture, channel } from './model-fixture.mjs'

const browser = await chromium.launch({ channel, headless: true })
try {
  for (const value of [null, 0, -3]) {
    const page = await browser.newPage({ viewport: { width: 320, height: 740 } })
    page.setDefaultTimeout(12000)
    await page.route('**/api/company/AAPL/overview?*', async route => {
      const response = await route.fetch()
      const json = await response.json()
      for (const key of ['Revenue Growth (%)', 'Net Profit Margin (%)', 'Free Cash Flow Margin (%)']) json[key] = value
      await route.fulfill({ response, json })
    })
    await page.goto(base + '/#reports')
    await page.getByRole('link', { name: 'Download research summary CSV' }).waitFor()
    await page.getByRole('button', { name: 'Print / PDF' }).waitFor()
    const summary = await page.locator('.report-body').innerText()
    if (value === null) {
      assert.equal(summary.split('No eligible growth or margin observations').length, 3)
      assert.doesNotMatch(summary, /No negative observations/)
    } else if (!value) assert.match(summary, /No negative observations/)
    else assert.match(summary, /Annual revenue growth −3/)
    assert.match(summary, /65 of 65 values present · 13 statement fields per year, including derived values/)
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    if (value === null) {
      await page.getByText('Analyst research', { exact: true }).press('Enter')
      const input = page.getByLabel('Attach local research JSON')
      const annual = { methodology_version: 'cfie-annual-research-1', mode: 'analyst-assisted', currency: 'USD',
        inputs: { ticker: 'AAPL', cik: '0000320193' }, years: [{ fiscal_close: '2024-09-28', dupont: { common_roe: .25 },
          capital_efficiency: { roic: .18, capital_turnover: 1 }, ratios: { quick_ratio: .9, interest_coverage: 12, net_debt_to_ebitda: 1.25 },
          health: { score: null } }] }
      const marketCase = { sample: 3, enterprise_usd: { median: 100 }, equity_usd: { median: 75 }, reason: null }
      const market = { methodology_version: 'cfie-comparables-1', mode: 'analyst-assisted', currency: 'USD', as_of: '2025-01-15',
        inputs: { subject: { ticker: 'AAPL', cik: '0000320193' } },
        implied: { ev_revenue: marketCase, ev_ebit: marketCase, ev_ebitda: marketCase,
          price_earnings: { ...marketCase, enterprise_usd: null } } }
      const fixture = data => ({ name: 'synthetic-research.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(data)) })
      await input.setInputFiles(fixture(annual))
      await page.getByRole('row', { name: /Return on invested capital.*18\.00%/ }).waitFor()
      await input.setInputFiles(fixture(market))
      await page.getByRole('heading', { name: /Comparable valuation.*2025-01-15/ }).waitFor()
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      await input.setInputFiles(fixture({ ...annual, inputs: { ticker: 'MSFT', cik: '0000789019' } }))
      await page.getByRole('alert').filter({ hasText: 'belongs to another listing' }).waitFor()
      const exported = page.waitForEvent('download')
      await page.getByRole('button', { name: 'Export research JSON' }).press('Enter')
      const file = await exported
      assert.equal(file.suggestedFilename(), 'AAPL-annual-research.json')
      const data = JSON.parse(await readFile(await file.path(), 'utf8'))
      assert.equal(data.methodology_version, 'cfie-annual-report-1')
      assert.equal(data.source_revision, data.quality.source_revision)
      assert.equal(data.source_revision, data.overview['Source Revision'])
      assert.equal(data.fiscal_close, data.overview['Fiscal Period End'])
      assert.equal(data.units.amounts, 'USD')
      assert.equal(data.units.percentages, 'percentage points')
      assert.equal(data.overview['Net Profit Margin (%)'], null)
      assert.equal(data.strengths.length + data.weaknesses.length, 0)
      assert(data.comparisons.eligible_issuers.every(peer => peer['Source Revision']))
      assert.deepEqual(data.analyst_research, [annual, market])
      await page.getByRole('button', { name: 'Remove annual metrics' }).press('Enter')
      assert.equal(await page.getByText('Return on invested capital', { exact: true }).count(), 0)
    }
    await page.close()
  }
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await page.goto(base + '/#statements')
  const download = page.getByRole('link', { name: 'CSV' })
  await download.waitFor()
  await page.getByLabel('Reporting period').selectOption('quarter')
  await page.getByText(/CSV unavailable/).waitFor()
  assert.equal(await download.count(), 0)
  await capture(page, '02b-quarter-unavailable')
  await page.getByLabel('Reporting period').selectOption('ttm')
  await page.getByText(/CSV unavailable/).waitFor()
  assert.equal(await download.count(), 0)
  await page.getByLabel('Reporting period').selectOption('annual')
  await download.waitFor()
  await page.setViewportSize({ width: 320, height: 740 })
  await page.getByLabel('Common size').check()
  async function exportAnalysis(method, metric, basis) {
    const exported = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Export analysis CSV' }).press('Enter')
    const file = await exported
    assert.equal(file.suggestedFilename(), `AAPL-income-${method}.csv`)
    const lines = (await readFile(await file.path(), 'utf8')).split('\r\n')
    const revenue = lines.find(line => line.includes(`"${method}","${metric}","${basis}"`))
    assert(revenue)
    const fields = revenue.split(',')
    assert.equal(fields[0], '"AAPL"')
    assert.equal(fields[1], '"0000320193"')
    assert.match(fields[2], /^"[a-f0-9]+"$/)
    const column = await page.getByRole('columnheader', { name: fields[3].replaceAll('"', ''), exact: true }).evaluate(node => node.cellIndex)
    const row = page.locator('.statement-sheet tr').filter({ has: page.getByRole('rowheader', { name: metric, exact: true }) })
    const value = await row.locator('td').nth(column - 1).getAttribute('title')
    assert.equal(Number(value.replaceAll(',', '').replace('Unscaled value ', '')), Number(fields.at(-1)))
    return Number(fields.at(-1))
  }
  assert.equal(await exportAnalysis('annual-common-size', 'Revenue', 'Revenue'), 100)
  await page.getByLabel('Show YoY growth').check()
  assert(Number.isFinite(await exportAnalysis('annual-yoy', 'Revenue', 'Prior consecutive fiscal year')))
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  console.log('Empty periods, report actions, coverage and revision-pinned annual common-size and YoY CSV parity passed.')
} finally {
  await browser.close()
}
