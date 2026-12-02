import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'REACT_APP_');
  return {
    plugins: [react()],
    // Keep the existing API configuration contract; never expose server secrets.
    define: {
      'process.env.REACT_APP_API_BASE_URL': JSON.stringify(env.REACT_APP_API_BASE_URL || '/api/v1'),
    },
    build: { outDir: 'build' },
    server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  };
});
