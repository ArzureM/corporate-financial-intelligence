import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const base = process.env.CFI_TEST_URL || 'http://127.0.0.1:5173'
const browser = await chromium.launch({ channel: process.env.CFI_BROWSER_CHANNEL || 'chrome', headless: true })
try {
  const context = await browser.newContext()
  const pages = await Promise.all([context.newPage(), context.newPage()])
  const downloads = []
  let revision
  for (const page of pages) {
    page.setDefaultTimeout(15000)
    page.on('download', item => downloads.push(item.suggestedFilename()))
    await page.goto(base + '/#statements')
    const link = page.getByRole('link', { name: 'CSV', exact: true })
    await page.locator('.statement-sheet table').first().waitFor()
    const current = new URL(await link.getAttribute('href'), base).searchParams.get('revision')
    assert.match(current, /^[a-f0-9]{64}$/)
    if (revision) assert.equal(current, revision)
    revision = current
  }
  const [stale, current] = pages
  const wrong = 'f'.repeat(64)
  const csv = '**/api/company/AAPL/reports/income.csv*'
  let attempts = 0
  await stale.route(csv, route => {
    attempts++
    assert.equal(route.request().headers()['x-cfie-revision'], revision)
    return route.fulfill({ status: 409, headers: { 'X-CFIE-Revision': wrong }, json: { detail: 'Changed' } })
  })
  await stale.getByRole('link', { name: 'CSV', exact: true }).press('Enter')
  const refresh = stale.getByRole('button', { name: 'Refresh company' })
  await refresh.waitFor()
  assert.equal(attempts, 1)
  assert.equal(await stale.locator('.statement-sheet, .context time').count(), 0)
  assert.equal(downloads.length, 0)
  const [download] = await Promise.all([current.waitForEvent('download'),
    current.getByRole('link', { name: 'CSV', exact: true }).click()])
  const chunks = []
  for await (const chunk of await download.createReadStream()) chunks.push(chunk)
  assert(Buffer.concat(chunks).toString().includes(revision))
  await stale.unroute(csv)
  await refresh.press('Enter')
  await stale.locator('.statement-sheet table').first().waitFor()
  const projections = '**/api/company/AAPL/projections'
  await stale.route(projections, route => route.fulfill({
    headers: { 'X-CFIE-Revision': wrong }, json: { anchor_end: '2025-12-31' },
  }))
  await stale.getByRole('navigation').getByRole('link', { name: /Financial modeling/i }).click()
  await refresh.waitFor()
  assert.equal(await stale.locator('.financial-modeling form').count(), 0)
  await stale.unroute(projections)
  await refresh.press('Enter')
  await stale.getByRole('button', { name: 'Calculate scenarios' }).waitFor()
  await stale.route(projections, route => {
    assert.equal(route.request().method(), 'POST')
    assert.equal(route.request().headers()['x-cfie-revision'], revision)
    return route.fulfill({ status: 409, headers: { 'X-CFIE-Revision': wrong }, json: { detail: 'Source changed' } })
  })
  await stale.getByRole('button', { name: 'Calculate scenarios' }).click()
  await refresh.waitFor()
  assert.equal(downloads.length, 1)
  console.log('Two-tab revision protection, CSV contents, mismatched data, blocked calculation and refresh passed.')
} finally {
  await browser.close()
}
