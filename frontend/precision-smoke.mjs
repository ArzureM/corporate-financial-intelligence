import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { base, capture, channel, fillDiscount, fillModel } from './model-fixture.mjs'

const browser = await chromium.launch({ channel, headless: true })
try {
  const page = await browser.newPage({ viewport: { width: 320, height: 740 } })
  page.setDefaultTimeout(20000)
  await page.goto(base + '/#modeling')
  await fillModel(page)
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
  for (const method of ['growth', 'ev_ebitda']) {
    if (method !== 'growth') {
      await page.getByLabel('Terminal methodology').selectOption(method)
      await page.getByLabel('Exit multiple (×)').fill('8')
      await page.getByLabel('Multiple increment (×)').fill('.000001')
    }
    await page.getByRole('button', { name: 'Calculate valuation' }).press('Enter')
    const grid = page.locator('.sensitivity-table')
    await grid.waitFor()
    for (const cells of ['thead th:not(:first-child)', 'tbody th']) {
      const labels = await grid.locator(cells).allTextContents()
      assert.equal(new Set(labels).size, 5, labels.join(', '))
    }
    assert.equal(await grid.locator('td[title^="USD "]').count(), 25)
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    if (method === 'growth') await capture(page, '08b-grid-precision', 1024, 768, page.getByRole('heading', { name: 'Enterprise value sensitivity' }))
    await page.setViewportSize({ width: 320, height: 740 })
  }
  console.log('$1M FCFF, exact USD values, five distinct WACC, growth and multiple headers, 320px fit passed.')
} finally {
  await browser.close()
}
