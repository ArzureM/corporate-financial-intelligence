import assert from 'node:assert/strict'
import path from 'node:path'
import { chromium } from 'playwright-core'

const browser = await chromium.launch({ channel: process.env.CFI_BROWSER_CHANNEL || 'chrome', headless: true })
const base = process.env.CFI_TEST_URL || 'http://127.0.0.1:5173'
const screenshots = process.env.CFI_REVIEW_SCREENSHOTS
try {
  for (const [ageMinutes, status, retained] of [[2880, 503, false], [2, 429, true], [-10, 503, false]]) {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
    page.setDefaultTimeout(10000)
    const watchlist = page.locator('header details.watchlist')
    async function pick(ticker) {
      await watchlist.locator('summary').click()
      await watchlist.getByRole('button', { name: new RegExp('^' + ticker) }).click()
      await page.locator('.company-ticker', { hasText: ticker }).waitFor()
    }
    await page.goto(base)
    const apple = page.locator('.summary-table').getByText('$478.83B', { exact: true })
    await apple.waitFor()
    await pick('MSFT')
    await page.locator('.summary-table td').first().filter({ hasText: '$' }).waitFor()
    await page.clock.setFixedTime(new Date(Date.now() + ageMinutes * 60_000))
    const route = '**/api/company/AAPL/overview*'
    let failures = 0
    await page.route(route, request => {
      failures++
      return request.fulfill({ status, json: { detail: 'Synthetic refresh failed.' } })
    })
    const lastAttempt = page.waitForResponse(r => r.url().includes('/AAPL/overview') && failures === 3)
    await pick('AAPL')
    await lastAttempt
    const alert = page.getByRole('alert').first()
    await alert.waitFor({ timeout: 2500 }).catch(() => {})
    assert.equal(failures, 3)
    assert(await alert.isVisible(), 'Refresh failure hidden, cached revenue visible = ' + await apple.isVisible())
    assert.equal(await apple.isVisible(), retained)
    if (retained) assert.match(await alert.innerText(), /cached|last successful/i)
    if (screenshots && ageMinutes > 0) {
      await page.mouse.move(1, 1)
      await page.screenshot({ path: path.join(screenshots, retained ? '01e-refresh-recent.png' : '01e-refresh-retained.png') })
    }
    await page.unroute(route)
    await page.getByRole('button', { name: 'Retry request', exact: true }).first().press('Enter')
    await alert.waitFor({ state: 'hidden' })
    await apple.waitFor()
    await page.close()
  }
  const cold = await browser.newPage({ viewport: { width: 390, height: 844 } })
  await cold.route('**/api/company/AAPL/overview*', request =>
    request.fulfill({ status: 503, json: { detail: 'Synthetic refresh failed.' } }))
  await cold.goto(base)
  await cold.getByRole('alert').first().waitFor()
  assert(await cold.getByRole('button', { name: 'Retry request' }).first().isVisible())
  if (screenshots) await cold.screenshot({ path: path.join(screenshots, '01f-refresh-cold.png') })
  await cold.close()
  const page = await browser.newPage()
  page.setDefaultTimeout(12000)
  const now = Date.now()
  await page.clock.setFixedTime(new Date(now))
  await page.goto(base)
  const cases = [
    ['overview', 'Historical financials', '/financials?years=10'],
    ['statements', 'Statements', '/financials?section=income'],
    ['ratios', 'Ratio history', '/ratios'],
    ['benchmark', 'Peer comparison', '/benchmark?years=10'],
    ['forecast', 'Forecast', '/forecast?horizon=3'],
    ['scenarios', 'Scenario assumptions', '/scenarios?horizon=3'],
    ['modeling', 'Model inputs', '/projections'],
    ['valuation', 'Valuation inputs', '/projections'],
    ['reports', 'Commentary', '/insights'],
    ['quality', 'Filing evidence', '/validation'],
  ]
  const open = async name => {
    await page.evaluate(view => { location.hash = view }, name)
    await page.locator('.view-' + name).waitFor()
  }
  for (const [i, [name, context, pattern]] of cases.entries()) {
    const warm = page.waitForResponse(r => r.url().includes(pattern) && r.ok())
    await page.clock.setFixedTime(new Date(now + (i * 2 + 1) * 60_000))
    if (i === 0) await page.reload()
    else await open(name)
    await warm
    await page.waitForLoadState('networkidle')
    const away = name === 'overview' ? 'quality' : 'overview'
    await open(away)
    await page.clock.setFixedTime(new Date(now + (i * 2 + 2) * 60_000))
    const route = url => url.href.includes(pattern)
    await page.route(route, request => request.fulfill({ status: 502, json: { detail: 'Synthetic partial outage.' } }))
    await open(name)
    const alert = page.getByRole('alert').filter({ hasText: context + '.' }).first()
    await alert.waitFor()
    assert.match(await alert.innerText(), /cached results/i)
    await page.unroute(route)
    await alert.getByRole('button', { name: 'Retry request' }).press('Enter')
    await alert.waitFor({ state: 'hidden' })
    await page.waitForLoadState('networkidle')
    console.log('Recovered retained data in', name)
    if (i < cases.length - 1 && cases[i + 1][0] === name) await open(away)
  }
  await open('statements')
  await page.locator('.statement-sheet table').first().waitFor()
  await page.clock.setFixedTime(new Date(now + 48 * 3600_000))
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  await page.getByRole('alert').filter({ hasText: 'expired' }).first().waitFor()
  assert.equal(await page.locator('.statement-sheet table, .statement-sheet a[download]').count(), 0)
  await page.close()
  console.log('Refresh failures, retention, clock reversal, expiry and recovery passed.')
} finally {
  await browser.close()
}
