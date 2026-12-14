import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { base, capture, channel } from './model-fixture.mjs'

const browser = await chromium.launch({ channel, headless: true })
async function setup(view, pattern) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  page.setDefaultTimeout(12000)
  await page.addInitScript(() => {
    window.layoutShift = 0
    new PerformanceObserver(list => {
      for (const entry of list.getEntries()) if (!entry.hadRecentInput) window.layoutShift += entry.value
    }).observe({ type: 'layout-shift', buffered: true })
  })
  const stalled = Promise.withResolvers()
  const unblock = Promise.withResolvers()
  await page.route(pattern, async route => {
    stalled.resolve()
    if (await unblock.promise === 'fail') {
      if (route.request().resourceType() === 'script') await route.abort()
      else await route.fulfill({ status: 502, json: { detail: 'Controlled request failure.' } })
    } else await route.continue()
  })
  await page.goto(base + '/#' + view, { waitUntil: 'domcontentloaded' })
  await page.locator('#research-tabs').waitFor()
  await Promise.race([stalled.promise, page.waitForTimeout(8000).then(() => { throw new Error('Missed ' + pattern) })])
  return { page, release: unblock.resolve }
}

try {
  for (const [file, view, name] of [
    ['chart', 'overview', 'chart'], ['report', 'reports', 'report'],
    ['valuation', 'valuation', 'valuation workspace'], ['financial-modeling', 'modeling', 'modeling workspace'],
  ]) {
    const pattern = new RegExp('/(?:src/' + file + '\\.tsx|assets/' + file + '-[^/]+\\.js)(?:\\?|$)')
    const { page, release } = await setup(view, pattern)
    await page.getByText('Loading ' + name + '…', { exact: true }).first().waitFor()
    const values = page.locator('details.chart-data').first()
    const summary = page.locator('.summary-table').first()
    const y = view === 'overview' ? (await values.boundingBox()).y : null
    if (view === 'overview') {
      await page.waitForTimeout(650)
      assert((await summary.innerText()).includes('$478.83B'))
      await capture(page, '01g-delayed-chart', 1440, 1000)
    }
    release('fail')
    await page.getByText('Unable to display this ' + name, { exact: false }).first().waitFor()
    if (view === 'overview') {
      assert((await summary.innerText()).includes('$478.83B'))
      assert(Math.abs((await values.boundingBox()).y - y) <= 1)
      await values.locator('summary').press('Enter')
      await values.locator('table tbody td').first().waitFor()
      assert.match(await values.innerText(), /[0-9],[0-9]{3},[0-9]{3},[0-9]{3}/)
      await capture(page, '01h-failed-chart', 1440, 1000)
      console.log('Delayed and failed chart total layout shift', await page.evaluate(() => window.layoutShift))
    }
    const reload = page.getByRole('button', { name: 'Reload page' }).first()
    const dialog = page.waitForEvent('dialog')
    const click = reload.press('Enter')
    const warning = await dialog
    assert.match(warning.message(), /drafts/)
    await warning.dismiss()
    await click
    await page.locator('#research-tabs a[href="#statements"]').press('Enter')
    await page.locator('.statement-sheet table').first().waitFor()
    await page.close()
  }

  for (const [view, endpoint] of [
    ['overview', 'overview'], ['overview', 'financials'], ['overview', 'validation'],
    ['overview', 'forecast'], ['overview', 'insights'], ['ratios', 'ratios'],
    ['modeling', 'projections'], ['valuation', 'projections'], ['scenarios', 'scenarios'],
    ['benchmark', 'benchmark'],
  ]) {
    const pattern = new RegExp('/api/(?:company/AAPL/)?' + endpoint + '(?:\\?|$)')
    const { page, release } = await setup(view, pattern)
    await page.getByText('Loading financial data…', { exact: true }).first().waitFor()
    if (view === 'overview') {
      if (endpoint === 'overview') {
        assert.equal(await page.locator('.summary-table').count(), 0)
        await capture(page, '01i-pending-overview', 390, 844)
      } else assert(await page.locator('.summary-table').first().isVisible())
    }
    assert.doesNotMatch(await page.locator('main').innerText(), /No data available\./, endpoint)
    release('fail')
    const alert = page.getByRole('alert').filter({ hasText: 'Controlled request failure.' }).first()
    await alert.waitFor()
    await page.unroute(pattern)
    const retry = alert.getByRole('button', { name: 'Retry request' })
    const response = page.waitForResponse(r => pattern.test(r.url()) && r.ok())
    await retry.press('Enter')
    await response
    await alert.waitFor({ state: 'detached' })
    assert.equal(await page.locator('#research-tabs a').count(), 10)
    await page.close()
  }
  console.log('Pending, failure, keyboard recovery and accessible fallback passed for four lazy modules and ten API workflows.')
} finally {
  await browser.close()
}
