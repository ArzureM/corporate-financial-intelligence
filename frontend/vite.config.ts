import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  const apiOrigin = loadEnv(mode, '.', 'CFI_API_ORIGIN').CFI_API_ORIGIN || 'http://127.0.0.1:8010'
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
