import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { base, capture, channel } from './model-fixture.mjs'

function contrast(a, b) {
  function luminance(rgb) {
    const [r, g, b] = rgb.match(/\d+/g).map(value => Number(value) / 255)
      .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    return .2126 * r + .7152 * g + .0722 * b
  }
  const values = [a, b].map(luminance)
  const ratio = (Math.max(...values) + .05) / (Math.min(...values) + .05)
  assert(ratio >= 3, JSON.stringify({ a, b, ratio }))
  return ratio.toFixed(2)
}

const browser = await chromium.launch({ channel, headless: true })
try {
  for (const width of [320, 390, 820, 1440]) {
    const page = await browser.newPage({ viewport: { width, height: width < 390 ? 740 : 844 }, hasTouch: true })
    page.setDefaultTimeout(15000)
    await page.route('**/api/companies/search?*', route => route.fulfill({ json: [
      { ticker: 'TST', name: 'Synthetic Company', cik: '0000000001' },
    ] }))
    await page.route('**/api/benchmark?*TST*', async route => {
      const original = await route.fetch({ url: route.request().url().replace(/,TST$/, '') })
      const rows = await original.json()
      const synthetic = [2024, 2025].map(year => ({ Ticker: 'TST', Company: 'Synthetic Company',
        CIK: '0000000001', 'Fiscal Period End': year + '-12-31', Revenue: (year - 2023) * 1e11, Source: 'Synthetic' }))
      await route.fulfill({ json: rows.concat(synthetic) })
    })
    await page.goto(base + '/#benchmark')
    await page.getByText('MSFT · Microsoft Corporation', { exact: true }).waitFor()
    await page.locator('.peer-ledger [role="img"]').waitFor()
    for (const name of ['Peers', 'Scenarios']) {
      assert.equal(await page.getByRole('navigation').getByRole('link', { name: new RegExp('^' + name) }).count(), 1)
    }
    const field = page.getByRole('textbox', { name: /^Add peer/ })
    const [border, fill, bg] = await field.evaluate(input => [
      getComputedStyle(input).borderColor, getComputedStyle(input).backgroundColor,
      getComputedStyle(input.closest('.panel')).backgroundColor,
    ])
    const box = await field.boundingBox()
    assert(box.height >= 44 && box.width >= 150)
    const edge = contrast(border, bg)
    contrast(border, fill)
    if (width === 390) await capture(page, '04a-peers')
    await page.getByRole('button', { name: /^Value · sorted descending/ }).press('Enter')
    await page.getByRole('button', { name: /^Value · sorted ascending/ }).waitFor()
    await field.focus()
    await field.press('Tab')
    await page.keyboard.press('Shift+Tab')
    const focus = await field.evaluate(el => getComputedStyle(el).outlineColor)
    assert.equal(await field.evaluate(el => document.activeElement === el && el.matches(':focus-visible')), true)
    const cue = contrast(focus, bg)
    await field.fill('Test')
    const result = page.getByRole('button', { name: /TST · Synthetic Company/ })
    await result.waitFor()
    if (width === 390) await capture(page, '04b-peer-search')
    assert((await result.boundingBox()).height >= 44)
    await field.press('Escape')
    assert.equal(await field.inputValue(), '')
    await field.fill('TST')
    await result.waitFor()
    if (width === 320) await result.tap()
    else await field.press('Enter')
    const lines = page.locator('.peer-ledger .chart-key svg line')
    await page.locator('.peer-ledger .chart-key svg').nth(5).waitFor()
    const patterns = await lines.evaluateAll(elements => elements.map(el => el.getAttribute('stroke-dasharray')))
    assert.equal(new Set(patterns).size, 6)
    for (const color of await lines.evaluateAll(elements => elements.map(el => getComputedStyle(el).stroke))) contrast(color, fill)
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    await page.getByText('Screen selected issuers', { exact: true }).press('Enter')
    const minimum = page.getByLabel('Minimum (USD billions)')
    await minimum.fill('200')
    await page.getByLabel('Maximum (USD billions)').fill('200')
    const comparison = page.locator('.peer-ledger table').first()
    await comparison.getByText('TST · Synthetic Company', { exact: true }).waitFor()
    assert.equal(await comparison.locator('tbody tr').count(), 1)
    await page.getByRole('status').filter({ hasText: '1 of 6 selected issuers match.' }).waitFor()
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    await minimum.fill('201')
    await page.getByRole('alert').filter({ hasText: 'Minimum must be at most the maximum' }).waitFor()
    await page.getByRole('button', { name: 'Clear screen' }).press('Enter')
    await comparison.getByText('MSFT · Microsoft Corporation', { exact: true }).waitFor()
    await page.getByText('Screen selected issuers', { exact: true }).press('Enter')
    if (width === 390) {
      await capture(page, '04c-six-series', 390, 844, page.locator('.peer-ledger .chart'))
      await page.keyboard.press('Control+k')
      await page.locator('#company-results button').first().waitFor()
      await page.keyboard.press('ArrowDown')
      const menuFocus = await page.evaluate(() => {
        const style = getComputedStyle(document.activeElement)
        return [style.outlineColor, style.backgroundColor]
      })
      const menu = contrast(...menuFocus)
      await page.keyboard.press('Escape')
      await page.keyboard.press('Tab')
      const top = contrast(...await page.evaluate(() => [getComputedStyle(document.activeElement).outlineColor,
        getComputedStyle(document.querySelector('.practical-topbar')).backgroundColor]))

      console.log('Measured contrast ratios', { edge, cue, menu, top })
    }
    await page.close()
  }
  console.log('Peer field, touch, keyboard, sort direction and six distinct legend patterns passed at 320/390/820/1440.')
} finally {
  await browser.close()
}
