import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0', // 允许局域网访问
    port: 8699,
    proxy: {
      '/api': {
        target: 'http://shiluan.space:18008',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, '')
      }
    },
    watch: {
      // 忽略包含循环符号链接的目录
      ignored: ['**/pytools/**', '**/utils/**']
    }
  },
  build: {
    outDir: 'dist',
    sourcemap: false
  }
})
