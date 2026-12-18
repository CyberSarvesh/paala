import { defineConfig } from 'vite';

export default defineConfig({
  base: './',
  build: { chunkSizeWarningLimit: 1200, rollupOptions: { input: ['index.html', 'farmer.html'] } },
  test: { include: ['tests/**/*.test.js'] },
});
