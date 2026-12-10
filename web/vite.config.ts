import { defineConfig } from 'vite';

// `base` is set by the Pages workflow (VITE_BASE=/<repo>/); local builds use relative paths.
export default defineConfig({
  base: process.env.VITE_BASE ?? './',
  build: {
    target: 'es2022',
    chunkSizeWarningLimit: 2500,
    rollupOptions: {
      input: { main: 'index.html', check: 'data-check.html' },
    },
  },
  test: {
    environment: 'node',
  },
});
