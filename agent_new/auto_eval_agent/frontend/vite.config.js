import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '0.0.0.0',
    port: 8151,
    proxy: {
      '/api': {
        target: 'http://localhost:8150',
        changeOrigin: true,
      },
    },
  },
})
