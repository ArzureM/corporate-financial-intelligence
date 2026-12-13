import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const base = process.env.CFI_TEST_URL || 'http://127.0.0.1:5173'
const browser = await chromium.launch({ channel: process.env.CFI_BROWSER_CHANNEL || 'chrome', headless: true })
try {
  for (const ticker of ['GOOGM', 'GOOGN', 'METAM', 'GOOGL', 'GOOG', 'META', 'AAPL']) {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
    page.setDefaultTimeout(10000)
    await page.addInitScript(symbol => {
      localStorage.setItem('cfi-company', symbol)
      localStorage.setItem('cfi-company-entries', JSON.stringify([{ ticker: symbol, cik: '0000320193', name: 'Outdated name' }]))
    }, ticker)
    await page.goto(base + '/#valuation')
    await page.getByRole('link', { name: 'Open financial modeling' }).waitFor()
    const notice = page.getByText(/Per-share value unavailable.*reviewed economic basis/)
    assert.equal(await notice.isVisible(), ticker !== 'AAPL')
    assert.doesNotMatch(await page.locator('h1').innerText(), /Outdated/)
    if (ticker === 'GOOGM' || ticker === 'METAM') {
      await page.getByRole('link', { name: 'Open financial modeling' }).press('Enter')
      await page.getByLabel('Forecast years').selectOption('1')
      await page.getByRole('button', { name: 'Opening revenue', exact: true }).click()
      await page.getByLabel('Opening revenue (USD millions)').fill('100')
      await page.getByLabel('Opening revenue source').fill('Synthetic filing')
      await page.getByLabel('Opening operating working capital (USD millions)').fill('0')
      await page.getByLabel('Opening operating working capital source').fill('Synthetic zero')
      await page.getByLabel('Revenue method').selectOption('manual')
      await page.getByLabel('Base assumption source').fill('Synthetic rates')
      for (const [label, value] of [
        ['Revenue growth', '0'], ['Operating margin', '20'], ['Tax rate', '25'],
        ['D&A / revenue', '5'], ['Gross CapEx / revenue', '10'], ['Operating working capital / revenue', '0'],
      ]) await page.getByLabel(label + ' year 1', { exact: true }).fill(value)
      await page.getByRole('button', { name: 'Calculate scenarios' }).click()
      await page.getByRole('link', { name: 'Open valuation' }).press('Enter')
      await page.getByText('Equity bridge inputs', { exact: true }).click()
      assert(await notice.isVisible())
      assert.equal(await page.locator('#value-bridge_shares').count(), 0)
      assert(await page.locator('#value-bridge_cash').isVisible())
    }
    await page.close()
  }
  console.log('Listing policy, stale directory metadata and restricted model handoffs passed.')
} finally {
  await browser.close()
}
