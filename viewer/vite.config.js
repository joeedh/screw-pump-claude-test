import { defineConfig } from 'vite'
// The relative base lets the site work under any GitHub Pages path.
// three.js alone is over the default size warning, so that limit is raised.
export default defineConfig({ base: './', build: { chunkSizeWarningLimit: 900 } })
