import assert from 'node:assert/strict'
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
  console.log('Empty period exports, coverage explanation, report actions and null, zero and negative evidence passed.')
} finally {
  await browser.close()
}
