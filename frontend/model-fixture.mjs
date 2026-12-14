import path from 'node:path'

export const base = process.env.CFI_TEST_URL || 'http://127.0.0.1:5173'
export const channel = process.env.CFI_BROWSER_CHANNEL || 'chrome'

export async function capture(page, name, width = 390, height = 844, target) {
  const directory = process.env.CFI_REVIEW_SCREENSHOTS
  if (!directory) return
  await page.setViewportSize({ width, height })
  await page.evaluate(() => document.fonts.ready)
  if (target) await target.evaluate(element => element.scrollIntoView({ block: 'start' }))
  await page.mouse.move(1, 1)
  await page.screenshot({ path: path.join(directory, name + '.png'), animations: 'disabled' })
}

export async function fillModel(page, scenario = 'Base', margin = '20') {
  if (scenario === 'Base') {
    await page.getByLabel('Forecast years').selectOption('1')
    await page.getByRole('button', { name: 'Opening revenue', exact: true }).click()
    await page.getByLabel('Opening revenue (USD millions)').fill('10')
    await page.getByLabel('Opening revenue source').fill('Synthetic opening revenue')
    await page.getByLabel('Opening operating working capital (USD millions)').fill('0')
    await page.getByLabel('Opening operating working capital source').fill('Explicit zero')
  } else await page.getByRole('button', { name: scenario, exact: true }).click()
  await page.getByLabel('Revenue method').selectOption('manual')
  await page.getByLabel(scenario + ' assumption source').fill('Synthetic ' + scenario + ' rates')
  for (const [label, value] of [
    ['Revenue growth', '0'], ['Operating margin', margin], ['Tax rate', '25'],
    ['D&A / revenue', '5'], ['Gross CapEx / revenue', '10'], ['Operating working capital / revenue', '0'],
  ]) await page.getByLabel(label + ' year 1', { exact: true }).fill(value)
}

export async function fillDiscount(page, rate = '10', growth = '2') {
  await page.getByLabel('Assumed WACC (%)').fill(rate)
  await page.getByLabel('WACC assumption source').fill('Illustrative capital cost')
  await page.getByLabel('Terminal growth (%)').fill(growth)
  await page.getByLabel('Terminal assumption source').fill('Illustrative growth')
}
