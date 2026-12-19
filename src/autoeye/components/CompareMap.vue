<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';
import * as map from '../map.js';
import { clearCoverage, drawCoverage } from '../coverage.js';
import { VENUE } from '../demo.js';

const store = useAutoEye();
const data = ref(null);
const error = ref(null);
const loading = ref(false);
const selected = ref(null);
const partnerBusy = ref(null);
const partnerResults = ref({});
let offPick = null;

const items = computed(() => data.value?.items || []);
const best = computed(() => items.value[0] || null);
const fixture = computed(() => items.value.some((i) => i.history?.source === 'fixture'));
const chosen = computed(() => items.value.find((i) => i.lot.id === selected.value) || best.value);
const tick = ref(Date.now());
let timer = null;
const thumb = (item) => item.lot.camera && `/api/cctv/frame/${encodeURIComponent(item.lot.camera.id)}?ts=${Math.floor(tick.value / 30000)}`;

function reports(item) {
  return item.history?.combined;
}

function reasons(item) {
  if (item.reasons?.length) return item.reasons;
  const out = [`${item.lot.visible} of ${item.lot.total} spaces visible to a camera (${item.lot.coverage_pct}%)`];
  out.push(`${item.recordable} space${item.recordable === 1 ? '' : 's'} can be recorded for evidence`);
  if (item.history) out.push(`${reports(item)} car-crime reports nearby in the last ${item.history.days} days`);
  out.push(`${item.lot.distance_m} m from you`);
  return out;
}

function render() {
  const features = items.value.map((item, idx) => ({
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [item.lot.point.lon, item.lot.point.lat] },
    properties: {
      id: item.lot.id,
      label: `${idx === 0 ? '★ ' : ''}${item.lot.name} · ${item.lot.coverage_pct}% seen`,
      color: idx === 0 ? '#22c55e' : '#f59e0b',
      size: selected.value === item.lot.id ? 18 : 13,
    },
  }));
  features.push({
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [VENUE.lon, VENUE.lat] },
    properties: { id: 'venue', label: 'You are here', color: '#60a5fa', size: 12 },
  });
  map.draw('comparison', { type: 'FeatureCollection', features });
}

async function load() {
  loading.value = true;
  error.value = null;
  try {
    const q = new URLSearchParams();
    if (store.point) {
      q.set('lat', store.point.lat);
      q.set('lon', store.point.lon);
    }
    data.value = await request(`parking/compare?${q}`);
    store.comparison = data.value;
    selected.value = best.value?.lot.id || null;
    render();
    map.frame([VENUE, ...items.value.map((i) => i.lot.point)], { minRange: 900 });
    drawCoverage(VENUE, 2500);
  } catch (err) {
    error.value = err.status === 503 ? 'Parking comparison is not available yet.' : err.message;
  } finally {
    loading.value = false;
  }
}

// Open Parking Guard on the chosen spot's live camera, ready to click your car.
function watchHere() {
  const item = chosen.value;
  if (!item) return;
  const { id, name, point, camera } = item.lot;
  store.go('parking', { lot_id: id, lot: { name, lat: point.lat, lon: point.lon, camera_id: camera?.id } });
}

function pick(item) {
  selected.value = item.lot.id;
  render();
  store.focus(item.lot.point, { height: 350 });
}

async function askLotPartner(agentKey) {
  const item = chosen.value;
  if (!item) return;
  partnerBusy.value = agentKey;
  try {
    const context =
      agentKey === 'weather'
        ? { lat: item.lot.point.lat, lon: item.lot.point.lon, city: VENUE.city }
        : { lot_name: item.lot.name, city: VENUE.city };
    const res = await request('marketplace/ask', {
      method: 'POST',
      body: { agent_key: agentKey, context, wait_s: 18 },
      key: `mkt-lot-${agentKey}-${item.lot.id}-${Date.now()}`,
    });
    partnerResults.value = { ...partnerResults.value, [agentKey]: res.call };
  } catch (err) {
    partnerResults.value = { ...partnerResults.value, [agentKey]: { status: 'failed', error: err.message } };
  } finally {
    partnerBusy.value = null;
  }
}

onMounted(() => {
  load();
  timer = setInterval(() => (tick.value = Date.now()), 30000);
  offPick = store.onPick((e) => {
    const item = e.layer === 'comparison' && items.value.find((i) => i.lot.id === e.id);
    if (item) pick(item);
  });
});
onBeforeUnmount(() => {
  clearInterval(timer);
  offPick?.();
  map.clear('comparison');
  clearCoverage();
});
</script>

<template>
  <section>
    <p class="ae-muted">Street parking near you ({{ VENUE.name }}, {{ VENUE.city }}). Every spot here is in view of a live public camera.</p>
    <p v-if="fixture" class="ae-badge" style="display: inline-block">Report counts are sample data</p>
    <p v-if="loading" class="ae-muted">Comparing…</p>
    <p v-if="error" class="ae-alert" role="alert">{{ error }}</p>

    <div
      v-for="(item, idx) in items"
      :key="item.lot.id"
      class="ae-card ae-lot"
      :class="{ sel: selected === item.lot.id }"
      role="button"
      tabindex="0"
      @click="pick(item)"
      @keydown.enter="pick(item)"
    >
      <div class="ae-row">
        <strong style="flex: 1">{{ idx === 0 ? '★ Recommended: ' : '' }}{{ item.lot.name }}</strong>
        <span class="ae-muted">score {{ item.lot.rank_score.toFixed(0) }}</span>
      </div>
      <figure v-if="item.lot.camera" class="thumb">
        <img :src="thumb(item)" :alt="`Live camera view of ${item.lot.name}`" loading="lazy" />
        <figcaption><span class="live">● LIVE</span> {{ item.lot.camera.provider }}</figcaption>
      </figure>
      <div class="ae-stats">
        <div><b>{{ item.lot.coverage_pct }}%</b><span>camera view</span></div>
        <div><b>{{ item.recordable }}</b><span>recordable</span></div>
        <div><b>{{ reports(item) ?? '–' }}</b><span>reports</span></div>
        <div><b>{{ item.lot.distance_m }} m</b><span>away</span></div>
      </div>
      <ul class="ae-reasons">
        <li v-for="r in reasons(item)" :key="r">{{ r }}</li>
      </ul>
    </div>

    <div class="ae-legend ae-muted">
      <span><i style="background: #22c55e"></i> recommended</span>
      <span><i style="background: #f59e0b"></i> alternative</span>
      <span><b class="zone"></b> watched by a camera</span>
      <span><b class="zone est"></b> estimated camera view</span>
    </div>
    <p v-if="best" class="ae-muted">Report counts are context, not a prediction. Camera coverage is from the AutoEye camera map.</p>
    <button v-if="chosen" class="ae-btn primary" type="button" @click="watchHere">Watch my car at {{ chosen.lot.name }}</button>

    <div v-if="chosen" class="ae-card" style="margin-top: 12px">
      <strong>Partner agent insights for {{ chosen.lot.name }}</strong>
      <div class="ae-muted" style="margin: 2px 0 8px">Live Fetch.ai A2A calls to community marketplace agents</div>
      <div class="ae-row" style="gap: 8px">
        <button class="ae-btn" type="button" :disabled="partnerBusy === 'weather'" @click="askLotPartner('weather')">
          {{ partnerBusy === 'weather' ? 'Checking…' : 'Weather & visibility (@dbakhru)' }}
        </button>
        <button class="ae-btn" type="button" :disabled="partnerBusy === 'transit'" @click="askLotPartner('transit')">
          {{ partnerBusy === 'transit' ? 'Checking…' : 'Transit score (@ctmyers0)' }}
        </button>
      </div>
      <div v-if="partnerResults.weather" class="ae-partner-box">
        <div class="ae-muted">Current Weather Data (@dbakhru) · {{ partnerResults.weather.status }}</div>
        <pre v-if="partnerResults.weather.reply_text">{{ partnerResults.weather.reply_text }}</pre>
        <span v-else class="ae-muted">{{ partnerResults.weather.error || 'Waiting for reply…' }}</span>
      </div>
      <div v-if="partnerResults.transit" class="ae-partner-box">
        <div class="ae-muted">Transit Scout Agent (@ctmyers0) · {{ partnerResults.transit.status }}</div>
        <pre v-if="partnerResults.transit.reply_text">{{ partnerResults.transit.reply_text }}</pre>
        <span v-else class="ae-muted">{{ partnerResults.transit.error || 'Waiting for reply…' }}</span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.ae-lot { cursor: pointer; }
.thumb { margin: 8px 0 0; position: relative; }
.thumb img { width: 100%; display: block; border-radius: 6px; aspect-ratio: 16 / 9; object-fit: cover; background: #000; }
.thumb figcaption { position: absolute; left: 6px; bottom: 6px; font-size: 11px; background: rgba(0, 0, 0, 0.6); padding: 1px 6px; border-radius: 4px; color: #e8edf5; }
.live { color: #ef4444; font-weight: 700; }
.ae-partner-box { margin-top: 8px; padding: 8px; border-radius: 8px; background: rgba(255, 255, 255, 0.04); font-size: 12px; }
.ae-partner-box pre { margin: 4px 0 0; white-space: pre-wrap; word-break: break-word; font-family: inherit; max-height: 150px; overflow: auto; }
.ae-lot.sel { border-color: #3b82f6; }
.ae-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; margin: 8px 0; text-align: center; }
.ae-stats b { display: block; font-size: 15px; }
.ae-stats span { font-size: 11px; color: #9aa7b8; }
.ae-reasons { margin: 0; padding-left: 16px; font-size: 12px; color: #c7d0dc; }
.ae-legend { display: flex; gap: 10px; flex-wrap: wrap; font-size: 12px; margin: 6px 0; }
.ae-legend .zone { display: inline-block; width: 14px; height: 10px; margin-right: 4px; vertical-align: -1px;
  background: rgba(239, 68, 68, 0.55); border: 1px solid #ef4444; border-radius: 2px; }
.ae-legend .zone.est { background: rgba(239, 68, 68, 0.15); border-style: dashed; }
.ae-legend i { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 3px; }
</style>
