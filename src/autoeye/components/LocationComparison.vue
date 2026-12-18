<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';
import * as map from '../map.js';

const DEMO_OBSERVED = { lat: 37.79, lon: -122.397, label: 'Exit camera 01', observed_at: null, demo: true };

const store = useAutoEye();
const observed = ref(null);
const you = ref(null);
const status = ref('Finding the observation…');
const pinning = ref(false);
const reduced = ref(globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false);
let cancelFlight = () => {};
let offPick = null;

const distance = computed(() => (you.value && observed.value ? map.distanceM(you.value, observed.value) : null));
const distanceLabel = computed(() => {
  const d = distance.value;
  if (d == null) return '';
  return d < 1000 ? `${Math.round(d)} m` : `${(d / 1000).toFixed(d < 10000 ? 1 : 0)} km`;
});

async function findObserved() {
  const p = store.params || {};
  if (p.point) return { ...p.point, label: p.label || 'Observed here' };
  if (p.sighting_id) {
    try {
      const s = await request(`sightings/${encodeURIComponent(p.sighting_id)}`);
      if (s?.point) return { ...s.point, label: s.camera_name || 'Observed here', observed_at: s.observed_at };
    } catch {
      /* recovery not merged yet: fall back to the demo point */
    }
  }
  if (p.lot_id && store.comparison) {
    const item = store.comparison.items?.find((i) => i.lot.id === p.lot_id);
    if (item) return { ...item.lot.point, label: item.lot.name };
  }
  return DEMO_OBSERVED;
}

function drawPoints() {
  const features = [];
  if (observed.value)
    features.push({ type: 'Feature', geometry: { type: 'Point', coordinates: [observed.value.lon, observed.value.lat] }, properties: { id: 'observed', label: `Observed here · ${observed.value.label}`, color: '#ef4444', size: 16 } });
  if (you.value)
    features.push({ type: 'Feature', geometry: { type: 'Point', coordinates: [you.value.lon, you.value.lat] }, properties: { id: 'you', label: 'You', color: '#22c55e', size: 13 } });
  map.draw('sightings', { type: 'FeatureCollection', features });
}

function fly() {
  cancelFlight();
  status.value = 'Flying to the observation… (Esc to skip)';
  cancelFlight = store.focus(observed.value, {
    from: you.value,
    reduced: reduced.value,
    onArrive: () => (status.value = ''),
  });
}

function locate() {
  if (!navigator.geolocation) {
    status.value = 'Location is not available. Tap “Pin my location” to place yourself.';
    fly();
    return;
  }
  status.value = 'Asking for your location…';
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      you.value = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      drawPoints();
      fly();
    },
    () => {
      status.value = 'Location was not shared. You can pin yourself on the map.';
      fly();
    },
    { enableHighAccuracy: false, timeout: 8000, maximumAge: 60000 },
  );
}

function startPin() {
  pinning.value = true;
  status.value = 'Click the map where you are.';
}

function skip() {
  map.skipFlight();
  status.value = '';
}

onMounted(async () => {
  observed.value = await findObserved();
  drawPoints();
  offPick = store.onPick((e) => {
    if (!pinning.value || !e.point) return;
    pinning.value = false;
    you.value = e.point;
    drawPoints();
    fly();
  });
  locate();
});
onBeforeUnmount(() => {
  cancelFlight();
  offPick?.();
  map.clear('sightings');
});
</script>

<template>
  <section>
    <h2>Where is it?</h2>
    <p v-if="observed?.demo" class="ae-badge" style="display: inline-block">Demo observation</p>
    <div class="ae-card" v-if="observed">
      <div><span class="pin red"></span><strong>Observed here</strong> · {{ observed.label }}</div>
      <div v-if="observed.observed_at" class="ae-muted">{{ new Date(observed.observed_at).toLocaleString() }}</div>
      <div v-if="you" style="margin-top: 6px"><span class="pin green"></span><strong>You</strong> · {{ distanceLabel }} away (straight line)</div>
    </div>
    <p v-if="status" class="ae-muted" aria-live="polite">{{ status }}</p>
    <div class="ae-row">
      <button class="ae-btn" type="button" @click="skip">Skip flight</button>
      <button class="ae-btn" type="button" @click="fly">Replay flight</button>
      <button class="ae-btn" type="button" @click="startPin">Pin my location</button>
    </div>
    <label class="ae-row" style="margin-top: 8px"><input v-model="reduced" type="checkbox" /> Reduce motion</label>
    <p class="ae-muted">Distance is a straight line, not a driving route. Do not approach a stolen vehicle; contact the police.</p>
  </section>
</template>

<style scoped>
.pin { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; }
.pin.red { background: #ef4444; }
.pin.green { background: #22c55e; }
</style>
