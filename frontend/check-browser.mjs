import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { readdir } from 'node:fs/promises'
import { preview } from 'vite'

const server = await preview({ preview: { host: '127.0.0.1', port: 0, open: false } })
try {
  const url = 'http://127.0.0.1:' + server.httpServer.address().port
  const files = (await readdir('.')).filter(name => name.endsWith('-smoke.mjs')).sort()
  if (!files.includes('browser-smoke.mjs')) throw new Error('Missing the full workstation smoke suite')
  for (const file of ['format-check.mjs', ...files]) {
    console.log('Running', file)
    const child = spawn(process.execPath, [file], { stdio: 'inherit', env: { ...process.env, CFI_TEST_URL: url } })
    const [code] = await once(child, 'exit')
    if (code !== 0) throw new Error(file + ' failed')
  }
} finally {
  await server.close()
}
