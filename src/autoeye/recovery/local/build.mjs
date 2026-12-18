import { build } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'node:path'
const root = resolve('src/autoeye/recovery/local')
await build({
  root,
  base: './',
  configFile: false,
  plugins: [vue()],
  resolve: {
    alias: { '../client.js': resolve(root, 'client.js'), '../store.js': resolve(root, 'store.js') },
  },
  build: { outDir: resolve(root, 'dist'), emptyOutDir: true },
})
