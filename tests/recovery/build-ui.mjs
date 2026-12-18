// Compile recovery views against the team store and API client.
import { resolve } from 'node:path'
import vue from '@vitejs/plugin-vue'
import { build } from 'vite'

await build({
  configFile: false,
  plugins: [vue()],
  build: {
    write: false,
    lib: {
      entry: ['RecoveryPage', 'NewCase', 'Review', 'Export'].map((name) =>
        resolve('src/autoeye/recovery', name + '.vue'),
      ),
      formats: ['es'],
    },
  },
})
