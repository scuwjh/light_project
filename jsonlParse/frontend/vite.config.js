import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

// Development configuration
const devConfig = {
  plugins: [
    vue(),
    AutoImport({
      resolvers: [ElementPlusResolver()],
    }),
    Components({
      resolvers: [ElementPlusResolver()],
    }),
  ],
  server: {
    host: '0.0.0.0',
    port: 3001,  // Preview port without hot reload
    hmr: false,  // Disable hot reload - page only updates after rebuild
    proxy: {
      '/api': {
        target: 'http://localhost:8801',  // Preview backend (prod)
        changeOrigin: true,
      }
    }
  }
}

// Production configuration
const prodConfig = {
  plugins: [
    vue(),
    AutoImport({
      resolvers: [ElementPlusResolver()],
    }),
    Components({
      resolvers: [ElementPlusResolver()],
    }),
  ],
  server: {
    host: '0.0.0.0',
    port: 3002,  // Production preview port
    proxy: {
      '/api': {
        target: 'http://localhost:8801',  // Production backend
        changeOrigin: true,
      }
    }
  }
}

// Export based on NODE_ENV
export default defineConfig(({ mode }) => {
  if (mode === 'development') {
    return devConfig
  }
  return prodConfig
})
