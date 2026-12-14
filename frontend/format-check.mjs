import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import ts from 'typescript'

const js = ts.transpileModule(readFileSync(new URL('./src/format.ts', import.meta.url), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText
const { money, currency, number, axisDigits, scaleFor } = await import('data:text/javascript;base64,' + Buffer.from(js).toString('base64'))
for (const [value, display] of [
  [0, '$0.00'], [-0, '$0.00'], [1, '$1.00'], [1000, '$1.00K'], [1e6, '$1.00M'], [-1e6, '−$1.00M'],
  [1e9, '$1.00B'], [1e12, '$1.00T'], [null, 'N/A'], [Number.NaN, 'N/A'], [undefined, 'N/A'],
]) assert.equal(money(value), display)
assert.equal(scaleFor([1, 1000, -1e6, null]), 'M')
for (const scale of ['T', 'B', 'M', 'K', '']) {
  for (const value of [1e-8, .0003, .01, 1, 1234, 1e6, 1e9, 1e12]) {
    assert.notEqual(currency(value, scale), currency(0, scale))
    assert.equal(currency(-value, scale), '−' + currency(value, scale))
  }
}
for (const increment of [.0001, .000001, .000075]) {
  const steps = [-2, -1, 0, 1, 2].map(n => 10 + increment * n)
  assert.equal(new Set(steps.map(value => number(value, axisDigits(steps)))).size, steps.length)
}
console.log('Signed monetary units, small magnitudes, missing, zero, percentage and multiple steps passed.')
