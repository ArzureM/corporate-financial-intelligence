import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { base, channel, fillModel } from './model-fixture.mjs'

const browser = await chromium.launch({ channel, headless: true })
try {
  for (const [view, endpoint, key, mutate] of [
    ['overview', 'overview?*', 'overview.Revenue', data => { data.Revenue = true }],
    ['quality', 'validation', 'validation.coverage_basis.total', data => { data.coverage_basis.total++ }],
    ['modeling', 'projections', 'projections.history.Revenue.value', data => { data.history.Revenue.value = '10' }],
  ]) {
    const page = await browser.newPage()
    page.setDefaultTimeout(15000)
    const route = '**/api/company/AAPL/' + endpoint
    await page.route(route, async request => {
      const response = await request.fetch()
      const json = await response.json()
      mutate(json)
      await request.fulfill({ response, json })
    })
    await page.goto(base + '/#' + view)
    const alert = page.getByRole('alert').filter({ hasText: key })
    await alert.waitFor()
    assert.equal(await page.locator('.summary-table, .financial-modeling form').count(), 0)
    await page.unroute(route)
    await alert.getByRole('button', { name: 'Retry request' }).press('Enter')
    await alert.waitFor({ state: 'detached' })
    if (view === 'modeling') {
      await fillModel(page)
      await page.route(route, async request => {
        const response = await request.fetch()
        const json = await response.json()
        json.scenarios.base.rows[0].fcff = false
        await request.fulfill({ response, json })
      })
      await page.getByRole('button', { name: 'Calculate scenarios' }).press('Enter')
      await page.getByRole('alert').filter({ hasText: 'base.row.fcff' }).waitFor()
      assert.equal(await page.getByRole('link', { name: 'Open valuation' }).count(), 0)
      await page.unroute(route)
      await page.getByRole('button', { name: 'Calculate scenarios' }).press('Enter')
      await page.getByRole('link', { name: 'Open valuation' }).waitFor()
    }
    await page.close()
  }
  console.log('Malformed overview, quality, readiness and FCFF responses were rejected and valid retries succeeded.')
} finally {
  await browser.close()
}
