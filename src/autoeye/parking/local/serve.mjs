import { resolve } from 'node:path';
import { createServer } from 'vite';
import vue from '@vitejs/plugin-vue';
const server = await createServer({
  root: resolve('src/autoeye/parking/local'),
  configFile: false,
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true,
    fs: { allow: [process.cwd()] },
    proxy: { '/ae': { target: 'http://127.0.0.1:8100', changeOrigin: false } },
  },
});
await server.listen();
console.log('Parking workspace: http://localhost:4173/');
