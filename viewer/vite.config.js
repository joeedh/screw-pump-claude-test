import { defineConfig } from 'vite'
// Relative base: works at any GitHub Pages path.
export default defineConfig({ base: './', build: { chunkSizeWarningLimit: 900 } })
