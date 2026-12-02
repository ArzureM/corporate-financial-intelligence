import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, '.', ['VERCEL', 'VITE_API_BASE_URL', 'CFI_API_ORIGIN'])
  if (command === 'build' && env.VERCEL === '1') {
    const base = env.VITE_API_BASE_URL?.trim().replace(/\/$/, '')
    const url = URL.parse(base || '')
    if (!url || url.protocol !== 'https:' || url.origin !== base) {
      throw new Error('Set VITE_API_BASE_URL to the HTTPS origin of the Render API.')
    }
  }
  const apiOrigin = env.CFI_API_ORIGIN || 'http://127.0.0.1:8010'
  return {
    build: {
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [{
              name: 'react',
              test: /[\\/]node_modules[\\/](react|react-dom|scheduler)[\\/]/,
            }],
          },
        },
      },
    },
    plugins: [react(), tailwind()],
    server: { proxy: { '/api': apiOrigin } },
    preview: { proxy: { '/api': apiOrigin } },
  }
})
