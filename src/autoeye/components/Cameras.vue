<script setup>
// Public traffic cameras with live frames, from the local camera service that
// ships with God's Eye View (/api/cctv/*). Only the data is used, not its UI.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useAutoEye } from '../store.js';
import * as map from '../map.js';
import { clearCoverage, drawCoverage } from '../coverage.js';
import { VENUE } from '../demo.js';

const CENTER = VENUE;
const REFRESH_MS = 10000;

const store = useAutoEye();
const all = ref([]);
const query = ref('');
const radiusKm = ref(10);
const selected = ref(null);
const tick = ref(Date.now());
const frameState = ref('loading');
const error = ref(null);
let timer = null;
let offPick = null;

function km(a, b) {
  const r = Math.PI / 180;
  const x = (b.lon - a.lon) * r * Math.cos(((a.lat + b.lat) / 2) * r);
  const y = (b.lat - a.lat) * r;
  return Math.sqrt(x * x + y * y) * 6371;
}

const nearby = computed(() => {
  const q = query.value.trim().toLowerCase();
  const rows = all.value
    .map((c) => ({ ...c, km: km(CENTER, c) }))
    .filter((c) => (q ? `${c.name} ${c.city} ${c.provider}`.toLowerCase().includes(q) : c.km <= radiusKm.value));
  return rows.sort((a, b) => a.km - b.km).slice(0, 80);
});

const frameUrl = computed(() =>
  selected.value ? `/api/cctv/frame/${encodeURIComponent(selected.value.id)}?ts=${Math.floor(tick.value / REFRESH_MS)}` : null,
);

function draw() {
  map.draw('cameras', {
    type: 'FeatureCollection',
    features: nearby.value.map((c) => ({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
      properties: {
        id: c.id,
        color: selected.value?.id === c.id ? '#22c55e' : '#3b82f6',
        size: selected.value?.id === c.id ? 16 : 10,
        label: selected.value?.id === c.id ? c.name.replace(/\s*\(.*\)$/, '') : undefined,
      },
    })),
  });
}

function pick(cam) {
  selected.value = cam;
  frameState.value = 'loading';
  tick.value = Date.now();
  draw();
  store.focus({ lat: cam.lat, lon: cam.lon }, { height: 900 });
}

async function load() {
  try {
    const r = await fetch('/api/cctv/sources', { cache: 'no-store' });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    all.value = (await r.json()).sources.filter((c) => Number.isFinite(c.lat) && Number.isFinite(c.lon) && c.hasSnapshot !== false);
    draw();
    map.overview(CENTER, 9000);
    drawCoverage(CENTER, 30000);
  } catch (err) {
    error.value = 'The live camera service is not running. Start the app with npm run dev.';
  }
}

watch(nearby, draw);

onMounted(() => {
  load();
  timer = setInterval(() => (tick.value = Date.now()), REFRESH_MS);
  offPick = store.onPick((e) => {
    if (e.layer !== 'cameras') return;
    const cam = all.value.find((c) => c.id === e.id);
    if (cam) pick({ ...cam, km: km(CENTER, cam) });
  });
});
onBeforeUnmount(() => {
  clearInterval(timer);
  offPick?.();
  map.clear('cameras');
  clearCoverage();
});
</script>

<template>
  <section>
    <p class="ae-muted">Public traffic cameras around {{ VENUE.name }}, {{ VENUE.city }}. Click a camera on the map or in the list to see its latest frame (refreshes every 10 s). Red on the map is roughly what each camera sees.</p>
    <p v-if="error" class="ae-alert" role="alert">{{ error }}</p>

    <div v-if="selected" class="ae-card ae-live">
      <div class="ae-row">
        <strong style="flex: 1">{{ selected.name }}</strong>
        <span class="live">● LIVE</span>
      </div>
      <div class="frame">
        <img
          :key="frameUrl"
          :src="frameUrl"
          :alt="`Latest frame from ${selected.name}`"
          @load="frameState = 'ok'"
          @error="frameState = 'error'"
        />
        <p v-if="frameState === 'error'" class="ae-muted overlay">This camera is not sending a picture right now.</p>
      </div>
      <p class="ae-muted">{{ selected.provider }} · {{ selected.city }} · {{ selected.km.toFixed(1) }} km from the venue</p>
      <p class="ae-muted small" v-if="selected.license">{{ selected.license }}</p>
    </div>

    <div class="ae-row">
      <input v-model="query" type="search" placeholder="Search cameras (e.g. US-101)" aria-label="Search cameras" style="flex: 1" />
      <select v-model.number="radiusKm" aria-label="Distance" :disabled="!!query">
        <option :value="3">3 km</option>
        <option :value="10">10 km</option>
        <option :value="30">30 km</option>
      </select>
    </div>
    <p class="ae-muted">{{ nearby.length }} camera{{ nearby.length === 1 ? '' : 's' }}{{ query ? ' match' : ' nearby' }}</p>

    <ul class="ae-cams">
      <li v-for="c in nearby" :key="c.id">
        <button type="button" :class="{ on: selected?.id === c.id }" @click="pick(c)">
          <span class="name">{{ c.name }}</span>
          <span class="ae-muted">{{ c.km.toFixed(1) }} km · {{ c.provider }}</span>
        </button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.ae-live .live { color: #ef4444; font-size: 11px; font-weight: 700; }
.frame { position: relative; margin: 8px 0; background: #000; border-radius: 8px; overflow: hidden; aspect-ratio: 16 / 10; }
.frame img { width: 100%; height: 100%; object-fit: contain; display: block; }
.frame .overlay { position: absolute; inset: 0; display: grid; place-items: center; margin: 0; padding: 12px; text-align: center; }
.small { font-size: 11px; }
.ae-cams { list-style: none; margin: 6px 0 0; padding: 0; }
.ae-cams button {
  all: unset; cursor: pointer; display: flex; flex-direction: column; width: 100%; box-sizing: border-box;
  padding: 8px 10px; border-radius: 8px;
}
.ae-cams button:hover { background: rgba(255, 255, 255, 0.05); }
.ae-cams button.on { background: rgba(34, 197, 94, 0.12); }
.ae-cams .name { font-size: 13px; }
</style>
