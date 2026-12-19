import { GlobalRegistrator } from '@happy-dom/global-registrator';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';
GlobalRegistrator.register();
const { build } = await import('vite');
const { default: vue } = await import('@vitejs/plugin-vue');
const { mount, flushPromises } = await import('@vue/test-utils');
const { reactive } = await import('vue');
const output = resolve('.autoeye/ui-test');
await build({
  configFile: false,
  logLevel: 'silent',
  plugins: [vue()],
  build: {
    outDir: output,
    emptyOutDir: true,
    lib: {
      entry: {
        ParkingRecorder: resolve('src/autoeye/parking/ParkingRecorder.vue'),
        Replay: resolve('src/autoeye/parking/Replay.vue'),
      },
      formats: ['es'],
      fileName: (_f, name) => name + '.js',
    },
    rollupOptions: { external: ['vue'] },
  },
});
const ParkingPage = (
  await import(pathToFileURL(resolve(output, 'ParkingRecorder.js')).href)
).default;
const Replay = (await import(pathToFileURL(resolve(output, 'Replay.js')).href))
  .default;
const calls = [];
const lot = (id, total, visible, pct, reports) => ({
  lot: {
    id,
    name: id,
    total,
    visible,
    coverage_pct: pct,
    distance_m: 180,
    spaces: [
      {
        id: 'W3',
        camera_ids: ['park-01'],
        recordable_ids: ['park-01'],
        roi_by_camera: { 'park-01': [0.24, 0.31, 0.34, 0.39] },
      },
    ],
    point: { lat: 37.789, lon: -122.398 },
  },
  recordable: 4,
  history: { combined: reports, days: 90, status: 'fixture' },
  reasons: ['Synthetic UI test'],
});
const comparison = {
  snapshot_id: 'snapshot-test',
  dataset_id: 'fixture',
  generated_at: new Date().toISOString(),
  items: [lot('West lot', 8, 6, 75, 3), lot('East lot', 5, 1, 20, 11)],
};
const timeline = {
  epoch: '2026-12-18T22:00:00Z',
  through_ms: 40000,
  segments: [
    { media_id: 'first', start_ms: 0, end_ms: 12000 },
    { media_id: 'second', start_ms: 18000, end_ms: 40000 },
  ],
  gaps: [{ start_ms: 12000, end_ms: 18000 }],
  incidents: [{ id: 'flag', kind: 'departure', start_ms: 25000, state: 'new' }],
};
const store = reactive({
  mode: 'replay',
  page: 'parking',
  point: { lat: 37.789, lon: -122.398 },
  watchId: null,
  comparison: null,
  draw() {},
  focus() {},
  go() {},
  onEvent() {
    return () => {};
  },
});
const host = {
  store,
  contentUrl: (id) => '/ae/v1/media/' + id + '/content',
  async request(path, options = {}) {
    calls.push([path, options]);
    if (path.startsWith('/parking/compare')) return structuredClone(comparison);
    if (path.startsWith('/parking/layers'))
      return { type: 'FeatureCollection', features: [] };
    if (path === '/parking/history/status')
      return { source: 'fixture', status: 'fixture' };
    if (path === '/watches')
      return {
        id: 'watch-test',
        state: 'starting',
        space_id: 'W3',
        recorded_ms: 0,
        frame_age_ms: null,
        remaining_minutes: 40,
      };
    if (path.endsWith('/timeline')) return timeline;
    if (path.endsWith('/renditions'))
      return {
        id: 'render-job',
        state: 'done',
        result: {
          runs: timeline.segments.map((s) => ({
            ...s,
            speed: 32,
            media_id: s.media_id + '-32',
          })),
        },
      };
    return {
      id: 'watch-test',
      state: 'ended',
      space_id: 'W3',
      recorded_ms: 34000,
    };
  },
};
const parking = mount(ParkingPage, {
  props: { host },
  attachTo: document.body,
});
await flushPromises();
assert.equal(parking.findAll('.ae-lot').length, 2);
assert.ok(parking.text().includes('75%') && parking.text().includes('20%'));
await parking.find('.ae-spaces button').trigger('click');
await parking.find('img').trigger('load');
assert.ok(parking.find('.ae-primary').element.disabled);
await parking.find('.ae-consent input').setValue(true);
assert.equal(parking.find('.ae-primary').element.disabled, false);
await parking.find('.ae-primary').trigger('click');
await flushPromises();
const mutation = calls.find(
  ([path, o]) => path === '/watches' && o.method === 'POST',
);
assert.ok(mutation[1].key && mutation[1].body.recording_ack);
assert.deepEqual(mutation[1].body.roi, [0.24, 0.31, 0.34, 0.39]);
assert.ok(parking.text().includes('Stop & review'));
parking.unmount();
const replay = mount(Replay, {
  props: { host, watchId: 'watch-test' },
  attachTo: document.body,
});
await flushPromises();
await replay.find('.ae-scrubber').setValue('15000');
assert.ok(replay.text().includes('No frames received'));
await replay.find('.ae-markers button').trigger('click');
await flushPromises();
await replay.find('video').trigger('loadedmetadata');
assert.equal(replay.find('video').element.currentTime, 7);
await replay.find('.ae-replay-controls select').setValue('32');
await flushPromises();
await replay.find('video').trigger('loadedmetadata');
assert.equal(replay.find('video').element.currentTime, 7 / 32);
replay.unmount();
GlobalRegistrator.unregister();
console.log(
  'Parking consent/arm controls and Replay gaps, flags, and 32x original-time mapping passed.',
);
