import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { base, capture, channel } from './model-fixture.mjs'

const browser = await chromium.launch({ channel, headless: true })
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
  page.setDefaultTimeout(15000)
  const list = () => page.evaluate(() => JSON.parse(localStorage.getItem('cfi-watchlist')))
  async function find(symbol) {
    const search = page.getByLabel('Find company by name or ticker')
    await search.fill(symbol)
    await page.locator('#company-results button').filter({ has: page.getByText(symbol, { exact: true }) }).first().press('Enter')
    await page.locator('.company-ticker', { hasText: new RegExp('^' + symbol + '$') }).waitFor()
    await page.locator('.summary-table').first().waitFor()
  }
  const remove = page.getByRole('button', { name: 'Remove from watchlist' })
  const add = page.getByRole('button', { name: 'Add to watchlist' })
  await page.goto(base)
  await page.locator('.summary-table').first().waitFor()
  await find('GOOG')
  await remove.waitFor()
  assert.equal((await list()).length, 5)
  await remove.press('Enter')
  assert(!(await list()).includes('GOOGL'))
  await add.press('Enter')
  assert((await list()).includes('GOOG'))
  await find('GOOGL')
  await remove.waitFor()
  await page.evaluate(() => {
    localStorage.setItem('cfi-company', 'GOOG')
    localStorage.setItem('cfi-watchlist', JSON.stringify(['MSFT', 'GOOGL', 'GOOG', 'UNVERIFIED']))
    localStorage.setItem('cfi-company-entries', JSON.stringify([
      { ticker: 'MSFT', cik: '0001652044', name: 'Stale directory association' },
    ]))
  })
  await page.reload()
  await page.locator('.summary-table').first().waitFor()
  assert.deepEqual(await list(), ['MSFT', 'GOOG', 'UNVERIFIED'])
  await page.locator('.watchlist summary').click()
  await page.getByText('Microsoft Corporation', { exact: true }).first().waitFor()
  await capture(page, '01d-watchlist-aliases')
  await page.locator('.watchlist summary').press('Escape')
  await page.locator('#research-tabs a[href="#benchmark"]').press('Enter')
  await page.getByLabel('GOOGL', { exact: true }).uncheck()
  await page.locator('#research-tabs a[href="#reports"]').press('Enter')
  const positioning = page.locator('.report-body section').filter({ hasText: 'Competitive positioning' })
  await positioning.getByText(/Revenue ranks/).waitFor()
  const report = await positioning.innerText()
  assert.match(report, /Default benchmark for fiscal closing year \d{4} · AAPL, MSFT, GOOGL, AMZN, META/)
  const rank = report.match(/Revenue ranks \d+ of \d+/)[0]
  await find('GOOGL')
  await page.locator('#research-tabs a[href="#reports"]').press('Enter')
  await positioning.getByText(/Revenue ranks/).waitFor()
  assert((await positioning.innerText()).includes(rank))
  console.log('Watchlist before menu, removal, re-add, stale metadata, listing reload and issuer-level default report rank passed.')
} finally {
  await browser.close()
}
