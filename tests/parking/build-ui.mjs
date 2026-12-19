import { resolve } from 'node:path';
import { build } from 'vite';
import vue from '@vitejs/plugin-vue';
await build({
  configFile: false,
  logLevel: 'warn',
  plugins: [vue()],
  build: {
    write: false,
    lib: {
      entry: ['ParkingRecorder', 'Replay', 'SpotPreview'].map((name) =>
        resolve('src/autoeye/parking', `${name}.vue`),
      ),
      formats: ['es'],
    },
  },
});
console.log('Parking, Replay and SpotPreview compiled successfully.');
