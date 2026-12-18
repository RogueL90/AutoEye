// Compile all recovery views even before the shared frontend shell lands.
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import vue from '@vitejs/plugin-vue'
import { build } from 'vite'

const shell = {
  '../store.js': 'export function useAutoEye() {}',
  '../client.js': 'export function request() {} export function contentUrl() {}',
}
await build({
  configFile: false,
  plugins: [
    vue(),
    {
      name: 'recovery-compile-only',
      resolveId(id, importer) {
        if (
          importer?.includes('/src/autoeye/recovery/') &&
          Object.hasOwn(shell, id) &&
          !existsSync(resolve('src/autoeye/recovery', id))
        )
          return '\0' + id
      },
      load(id) {
        if (id.startsWith('\0') && Object.hasOwn(shell, id.slice(1))) return shell[id.slice(1)]
      },
    },
  ],
  build: {
    write: false,
    lib: {
      entry: ['RecoveryPage', 'Review', 'Export'].map((name) =>
        resolve('src/autoeye/recovery', name + '.vue'),
      ),
      formats: ['es'],
    },
  },
})
