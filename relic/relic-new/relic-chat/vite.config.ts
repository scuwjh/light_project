import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');

  // 测试服端口 5800，正式服端口 5801
  const port = mode === 'test' ? 5800 : 5801;

  // 后端地址用于代理（HTTP 和 WebSocket 都使用同一个后端）
  const backendUrl = env.VITE_BACKEND_URL || 'http://localhost:8080';

  return {
    plugins: [react()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    server: {
      host: true,
      port,
      proxy: {
        '/api': {
          target: backendUrl,
          changeOrigin: true,
        },
        '/ws': {
          target: backendUrl,
          changeOrigin: true,
          ws: true,
        },
      },
    },
    preview: {
      port: mode === 'test' ? 5800 : 5801,
    },
    build: {
      outDir: mode === 'test' ? 'dist-test' : 'dist',
    },
  };
});
