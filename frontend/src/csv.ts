type Field = string | number | boolean | null

function csvField(value: Field) {
  if (value === null) return ''
  if (typeof value !== 'string') return String(value)
  // Preserve text in spreadsheets without interpreting it as a formula.
  const safe = /^\s*[=+@-]/.test(value) ? "'" + value : value
  return '"' + safe.replaceAll('"', '""') + '"'
}

export function csvBlob(header: string[], rows: Field[][]) {
  const content = [header, ...rows].map(row => row.map(csvField).join(',')).join('\r\n') + '\r\n'
  return new Blob([content], { type: 'text/csv;charset=utf-8' })
}
