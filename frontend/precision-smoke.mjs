import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { chromium } from 'playwright-core'
import { base, capture, channel, fillDiscount, fillModel } from './model-fixture.mjs'

function readCsv(text) {
  const rows = text.trimEnd().split('\r\n').map(line => [...line.matchAll(/(?:^|,)(?:"((?:[^"]|"")*)"|([^,]*))/g)]
    .map(([, quoted, bare]) => quoted?.replaceAll('""', '"') ?? bare))
  const columns = rows.shift()
  return rows.map(row => Object.fromEntries(columns.map((name, i) => [name, row[i]])))
}

const browser = await chromium.launch({ channel, headless: true })
try {
  const page = await browser.newPage({ viewport: { width: 320, height: 740 } })
  page.setDefaultTimeout(20000)
  await page.goto(base + '/#modeling')
  await fillModel(page)
  await fillModel(page, 'Optimistic', '30')
  await page.getByRole('button', { name: 'Calculate scenarios' }).click()
  const comparison = page.locator('.panel').filter({ hasText: 'Scenario comparison' })
  await comparison.getByText('$1.00M', { exact: true }).waitFor()
  assert(!await comparison.getByText('$0.00B', { exact: true }).count())
  await page.getByText('Chart values', { exact: true }).first().press('Enter')
  await page.getByRole('cell', { name: '1,000,000', exact: true }).waitFor()
  await page.getByRole('link', { name: 'Open valuation' }).click()
  await fillDiscount(page)
  await page.getByText('Sensitivity ranges and increments', { exact: true }).click()
  await page.getByLabel('WACC increment (percentage points)').fill('.0001')
  await page.getByLabel('Growth increment (percentage points)').fill('.0001')
  for (const [method, scenario] of [['growth', 'base'], ['ev_ebitda', 'base'], ['growth', 'optimistic']]) {
    await page.getByLabel('FCFF scenario').selectOption(scenario)
    await page.getByLabel('Terminal methodology').selectOption(method)
    if (scenario === 'optimistic') {
      await fillDiscount(page, '10', '9.9999')
      const ranges = page.getByText('Sensitivity ranges and increments', { exact: true })
      if (!await page.getByLabel('WACC increment (percentage points)').isVisible()) await ranges.click()
      await page.getByLabel('WACC increment (percentage points)').fill('.0001')
      await page.getByLabel('Growth increment (percentage points)').fill('.0001')
      await page.getByLabel('WACC assumption source').fill('=Illustration with "quotes", comma and source')
    }
    if (method !== 'growth') {
      await page.getByLabel('Exit multiple (×)').fill('8')
      await page.getByLabel('Multiple increment (×)').fill('.000001')
    }
    const calculation = page.waitForResponse(response => response.url().endsWith('/valuation') && response.request().method() === 'POST')
    await page.getByRole('button', { name: 'Calculate valuation' }).press('Enter')
    const response = await calculation
    assert(response.ok())
    const result = await response.json()
    const grid = page.locator('.sensitivity-table')
    await grid.waitFor()
    for (const cells of ['thead th:not(:first-child)', 'tbody th']) {
      const labels = await grid.locator(cells).allTextContents()
      assert.equal(new Set(labels).size, 5, labels.join(', '))
    }
    const unavailable = result.sensitivity.filter(cell => cell.reason).length
    assert.equal(await grid.locator('td[title^="USD "]').count(), 25 - unavailable)
    assert.equal(await grid.getByText('Unavailable', { exact: true }).count(), unavailable)
    if (scenario === 'optimistic') assert(unavailable > 0)
    assert.match(await grid.locator('.grid-base').innerText(), /Base/)
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    const downloaded = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Export sensitivity CSV' }).press('Enter')
    const download = await downloaded
    assert.equal(download.suggestedFilename(), `AAPL-${scenario}-sensitivity.csv`)
    const rows = readCsv(await readFile(await download.path(), 'utf8'))
    assert.equal(rows.length, await grid.locator('td').count())
    for (const [i, row] of rows.entries()) {
      const cell = result.sensitivity[i]
      assert.deepEqual([row.ticker, row.fiscal_close, row.scenario, row.source_revision],
        [result.ticker, result.anchor_end, scenario, response.headers()['x-cfie-revision']])
      assert.equal(row.terminal_method, method)
      assert.equal(row.terminal_input_unit, method === 'growth' ? 'decimal fraction' : 'multiple (x)')
      assert.deepEqual([Number(row.wacc_decimal_fraction), Number(row.terminal_input),
        row.enterprise_value_usd === '' ? null : Number(row.enterprise_value_usd), row.base === 'true', row.unavailable_reason || null],
      [cell.wacc, cell.terminal_input, cell.enterprise_value, cell.base, cell.reason])
      assert.deepEqual(JSON.parse(row.assumptions_json), result.assumptions)
      assert.deepEqual(JSON.parse(row.freshness_json), result.freshness)
      assert.deepEqual(JSON.parse(row.model_provenance_json), result.model_provenance)
    }
    if (method === 'growth' && scenario === 'base') await capture(page, '08b-grid-precision', 1024, 768, page.getByRole('heading', { name: 'Enterprise value sensitivity' }))
    await page.setViewportSize({ width: 320, height: 740 })
  }
  console.log('$1M FCFF, exact USD values, narrow grid layout, and 75 CSV cells including invalid cells and two scenarios passed.')
} finally {
  await browser.close()
}
