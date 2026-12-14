import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { base, capture, channel, fillDiscount, fillModel } from './model-fixture.mjs'

const browser = await chromium.launch({ channel, headless: true })
try {
  for (const width of [320, 390, 820]) {
    const page = await browser.newPage({ viewport: { width, height: width === 320 ? 740 : 844 } })
    page.setDefaultTimeout(15000)
    await page.goto(base + '/#modeling')
    await fillModel(page)
    await page.getByRole('button', { name: 'Calculate scenarios' }).click()
    await page.getByRole('link', { name: 'Open valuation' }).click()
    await fillDiscount(page, '10', '10')
    const submit = page.getByRole('button', { name: 'Calculate valuation' })
    const errorState = async key => {
      const field = page.locator('#value-' + key)
      await page.waitForFunction(id => document.activeElement?.id === id, 'value-' + key)
      const details = await field.evaluate(input => {
        const message = document.getElementById(input.getAttribute('aria-describedby'))
        const bottom = document.querySelector('.model-actions').getBoundingClientRect().top
        return {
          invalid: input.getAttribute('aria-invalid'), linked: message?.textContent,
          visible: input.getBoundingClientRect().top >= 0 && message?.getBoundingClientRect().bottom <= Math.min(bottom, innerHeight),
        }
      })
      assert.equal(details.invalid, 'true')
      assert(details.linked && details.visible, JSON.stringify({ width, key, details }))
      assert.equal(await page.getByRole('button', { name: 'Retry valuation' }).count(), 0)
      return field
    }
    await submit.press('Enter')
    const growth = await errorState('growth')
    assert.equal(await page.locator('#value-rate').getAttribute('aria-invalid'), 'true')
    if (width === 390) await capture(page, '08c-validation-submit')
    await growth.fill('2')
    await page.getByText('Equity bridge inputs', { exact: true }).click()
    await page.locator('#value-bridge_cash').fill('-1')
    await page.getByLabel('Bridge source and share basis').fill('Synthetic bridge')
    await page.getByText('Equity bridge inputs', { exact: true }).click()
    await submit.press('Enter')
    const cash = await errorState('bridge_cash')
    if (width === 390) await capture(page, '08d-validation-scroll')
    assert.equal(await cash.inputValue(), '-1')
    await cash.fill('0')
    await page.getByText('Equity bridge inputs', { exact: true }).click()
    await page.route('**/api/company/AAPL/valuation', route => route.fulfill({ status: 422,
      json: { detail: [{ loc: ['body', 'bridge', 'cash'], msg: 'Review cash.' }] } }))
    await submit.press('Enter')
    await errorState('bridge_cash')
    assert.equal(await page.locator('#value-rate').inputValue(), '10')
    if (width === 820) {
      await page.evaluate(() => { document.body.style.zoom = '200%' })
      await submit.press('Enter')
      await errorState('bridge_cash')
    }
    await page.close()
  }
  console.log('Validation focus, field descriptions, invalid pair, hidden bridge and 422 recovery passed at 320/390/820 including CSS zoom.')
} finally {
  await browser.close()
}
