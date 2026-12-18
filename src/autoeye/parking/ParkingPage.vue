<script setup>
// Parking Guard: pick a lot and watch every camera that covers it, any time.
// Lot cameras come from the AutoEye parking API (owner-only); nearby public
// street cameras come from the local camera service (/api/cctv).
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useAutoEye } from '../store.js';
import { previewUrl, request } from '../client.js';
import * as map from '../map.js';
import { clearCoverage, drawCoverage } from '../coverage.js';

const VENUE = { lat: 37.7895, lon: -122.397 };

// Real car parks watched by public cameras (live frames via /api/cctv).
const REAL_LOTS = [
  {
    id: 'real-multnomah',
    name: 'Multnomah Falls parking',
    place: 'Oregon, USA',
    source: 'Oregon DOT TripCheck',
    point: { lat: 45.5789, lon: -122.1195 },
    camera_ids: ['world-or-568'],
  },
  {
    id: 'real-crossroads',
    name: 'Crossroads Park & Ride',
    place: 'San Antonio, Texas',
    source: 'TxDOT',
    point: { lat: 29.4934, lon: -98.5484 },
    camera_ids: ['txdot-sat-SUggMTAgYXQgQ3Jvc3Nyb2FkcyBQYXJrIGFuZCBSaWRl'],
  },
];
const store = useAutoEye();
const lots = ref([]);
const lot = ref(null);
const lotCams = ref([]); // public cameras on a real lot
const teamCameras = ref([]);
const street = ref([]);
const showWall = ref(true);
const focused = ref(null);
const hoverSpace = ref(null);
const now = ref(Date.now());
const error = ref(null);
const loading = ref(false);
let clock = null;
let offPick = null;
let streetCatalog = null;

const meters = (a, b) => {
  const r = Math.PI / 180;
  const x = (b.lon - a.lon) * r * Math.cos(((a.lat + b.lat) / 2) * r);
  const y = (b.lat - a.lat) * r;
  return Math.sqrt(x * x + y * y) * 6371000;
};
const timeLabel = computed(() => new Date(now.value).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' }));
const bucket = (s) => Math.floor(now.value / (s * 1000));

const spacesFor = (camId) => (lot.value?.spaces || []).filter((s) => s.camera_ids?.includes(camId)).map((s) => s.id);

const feeds = computed(() => {
  if (!lot.value) return [];
  const own = lot.value.cameras.map((c) => ({
    key: c.id, id: c.id, name: c.name, group: 'Lot camera', type: c.kind === 'replay' ? 'video' : 'snapshot',
    refresh: Math.max(5, c.freshness_s || 30), spaces: spacesFor(c.id), status: c.status, recordable: c.can_record,
  }));
  const near = teamCameras.value.map((c) => ({
    key: c.id, id: c.id, name: c.name, group: `Nearby · ${Math.round(c.m)} m`, type: c.kind === 'replay' ? 'video' : 'snapshot',
    refresh: Math.max(5, c.freshness_s || 30), spaces: [], status: c.status,
  }));
  const real = lotCams.value.map((c) => ({
    key: 'cctv:' + c.id, id: c.id, name: c.name, group: `Lot camera · ${lot.value.source}`,
    type: 'street', refresh: 10, spaces: [], status: 'online', real: true,
  }));
  const pub = street.value.map((c) => ({
    key: 'cctv:' + c.id, id: c.id, name: c.name.replace(/\s*\(.*\)$/, ''), group: `Street · ${Math.round(c.m)} m`,
    type: 'street', refresh: 10, spaces: [], status: 'online',
  }));
  return [...real, ...own, ...near, ...pub];
});
const visibleFeeds = computed(() => (focused.value ? feeds.value.filter((f) => f.key === focused.value) : feeds.value));

function feedSrc(f) {
  if (f.type === 'video') return `/ae/v1/cameras/${encodeURIComponent(f.id)}/stream`;
  if (f.type === 'snapshot') return `${previewUrl(f.id)}?t=${bucket(f.refresh)}`;
  return `/api/cctv/frame/${encodeURIComponent(f.id)}?ts=${bucket(f.refresh)}`;
}

// Everyone watching sees the same moment: the loop position follows the clock.
function sync(e) {
  const v = e.target;
  if (Number.isFinite(v.duration) && v.duration > 0) v.currentTime = (Date.now() / 1000) % v.duration;
  v.play?.().catch(() => {});
}

function drawLot() {
  const l = lot.value;
  if (!l) return;
  map.draw('spaces', {
    type: 'FeatureCollection',
    features: l.spaces.map((s) => ({
      type: 'Feature', geometry: s.polygon,
      properties: { id: s.id, visible: s.visible, coverage_pct: s.visible ? 100 : 0, estimated: false },
    })),
  });
  map.draw('cameras', {
    type: 'FeatureCollection',
    features: [
      ...l.cameras.map((c) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [c.point.lon, c.point.lat] }, properties: { id: c.id, label: c.name, color: '#3b82f6', size: 12 } })),
      ...teamCameras.value.map((c) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [c.point.lon, c.point.lat] }, properties: { id: c.id, label: c.name, color: '#a855f7', size: 10 } })),
      ...lotCams.value.map((c) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [c.lon, c.lat] }, properties: { id: 'cctv:' + c.id, label: c.name, color: '#3b82f6', size: 12 } })),
      ...street.value.map((c) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [c.lon, c.lat] }, properties: { id: 'cctv:' + c.id, color: '#94a3b8', size: 9 } })),
    ],
  });
}

async function catalogue() {
  if (!streetCatalog) {
    const r = await fetch('/api/cctv/sources', { cache: 'no-store' });
    streetCatalog = r.ok ? (await r.json()).sources : [];
  }
  return streetCatalog;
}

async function nearbyStreet(point, exclude = []) {
  try {
    return (await catalogue())
      .filter((c) => Number.isFinite(c.lat) && c.hasSnapshot !== false && !exclude.includes(c.id) && !/\btest\b/i.test(c.name))
      .map((c) => ({ ...c, m: meters(point, c) }))
      .filter((c) => c.m <= 1200)
      .sort((a, b) => a.m - b.m)
      .slice(0, 4);
  } catch {
    return [];
  }
}

async function select(id) {
  loading.value = true;
  error.value = null;
  focused.value = null;
  const real = REAL_LOTS.find((r) => r.id === id);
  if (real) return selectReal(real);
  lotCams.value = [];
  try {
    const l = await request(`parking/${encodeURIComponent(id)}`);
    lot.value = l;
    store.params = { ...store.params, lot_id: id };
    const own = new Set(l.cameras.map((c) => c.id));
    const all = await request('cameras?limit=100').then((p) => p.items).catch(() => []);
    teamCameras.value = all
      .filter((c) => !own.has(c.id) && c.can_preview)
      .map((c) => ({ ...c, m: meters(l.point, c.point) }))
      .filter((c) => c.m <= 600)
      .sort((a, b) => a.m - b.m);
    street.value = await nearbyStreet(l.point);
    showWall.value = true;
    drawLot();
    drawCoverage(l.point, 1500);
    store.point = l.point;
    map.frame([l.point, ...l.cameras.map((c) => c.point)], { minRange: 140, pitchDeg: -55 });
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

async function selectReal(real) {
  try {
    const cat = await catalogue();
    lotCams.value = real.camera_ids.map((cid) => cat.find((c) => c.id === cid)).filter(Boolean);
    lot.value = { ...real, real: true, cameras: [], spaces: [] };
    store.params = { ...store.params, lot_id: real.id };
    teamCameras.value = [];
    street.value = await nearbyStreet(real.point, real.camera_ids);
    showWall.value = true;
    drawLot();
    drawCoverage(real.point, 1500);
    store.point = real.point;
    map.frame([real.point, ...lotCams.value], { minRange: 260, pitchDeg: -50 });
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

async function load() {
  try {
    const page = await request(`parking?lat=${VENUE.lat}&lon=${VENUE.lon}&radius_m=3000&limit=50`);
    lots.value = page.items;
  } catch (err) {
    lots.value = [];
  }
  const wanted = store.params?.lot_id;
  const first = [...REAL_LOTS, ...lots.value].find((l) => l.id === wanted) || REAL_LOTS[0];
  select(first.id);
}

function toggleFocus(f) {
  focused.value = focused.value === f.key ? null : f.key;
}

function onKey(e) {
  if (e.key === 'Escape' && focused.value) focused.value = null;
}

watch(street, drawLot);

onMounted(() => {
  load();
  clock = setInterval(() => (now.value = Date.now()), 1000);
  window.addEventListener('keydown', onKey);
  offPick = store.onPick((e) => {
    const f = feeds.value.find((x) => x.key === e.id || x.id === e.id);
    if (f) {
      showWall.value = true;
      focused.value = f.key;
    }
  });
});
onBeforeUnmount(() => {
  clearInterval(clock);
  window.removeEventListener('keydown', onKey);
  offPick?.();
  map.clear('spaces');
  map.clear('cameras');
  clearCoverage();
});
</script>

<template>
  <section>
    <p class="ae-muted">Pick a lot to watch every camera that covers it, live, from anywhere.</p>
    <p v-if="error" class="ae-alert" role="alert">{{ error }}</p>

    <h3>Real lots · live public cameras</h3>
    <div class="lots">
      <button
        v-for="l in REAL_LOTS"
        :key="l.id"
        type="button"
        class="lot"
        :class="{ on: lot?.id === l.id }"
        :aria-pressed="lot?.id === l.id"
        @click="select(l.id)"
      >
        <strong>{{ l.name }}</strong>
        <span>{{ l.place }} · live</span>
      </button>
    </div>
    <h3>Demo lots · team test footage</h3>
    <div class="lots">
      <button
        v-for="l in lots"
        :key="l.id"
        type="button"
        class="lot"
        :class="{ on: lot?.id === l.id }"
        :aria-pressed="lot?.id === l.id"
        @click="select(l.id)"
      >
        <strong>{{ l.name }}</strong>
        <span>{{ l.cameras.length }} camera{{ l.cameras.length === 1 ? '' : 's' }} · {{ l.coverage_pct }}% seen</span>
      </button>
    </div>

    <template v-if="lot">
      <div class="ae-card">
        <div class="ae-row">
          <strong style="flex: 1">{{ lot.name }}</strong>
          <span class="live" :class="{ demo: !lot.real }">● {{ lot.real ? 'LIVE' : 'DEMO' }}</span>
        </div>
        <template v-if="lot.real">
          <p class="ae-muted" style="margin: 6px 0 0">{{ lot.place }} · real public camera from {{ lot.source }}. The picture updates every few minutes; AutoEye checks every 10 s.</p>
          <div class="stats">
            <div><b>{{ lotCams.length }}</b><span>on the lot</span></div>
            <div><b>{{ street.length }}</b><span>nearby</span></div>
            <div><b>{{ feeds.length }}</b><span>feeds total</span></div>
          </div>
        </template>
        <template v-else>
        <div class="stats">
          <div><b>{{ lot.visible }}/{{ lot.total }}</b><span>spaces seen</span></div>
          <div><b>{{ lot.cameras.length }}</b><span>lot cameras</span></div>
          <div><b>{{ feeds.length }}</b><span>feeds total</span></div>
        </div>
        <h3>Spaces</h3>
        <div class="spaces">
          <button
            v-for="s in lot.spaces"
            :key="s.id"
            type="button"
            class="space"
            :class="{ seen: s.visible, hot: hoverSpace === s.id }"
            :title="s.visible ? `Seen by ${s.camera_ids.join(', ')}` : 'No camera sees this space'"
            @mouseenter="hoverSpace = s.id"
            @mouseleave="hoverSpace = null"
            @focus="hoverSpace = s.id"
            @blur="hoverSpace = null"
          >
            {{ s.id }}<small>{{ s.camera_ids.length }}</small>
          </button>
        </div>
        <p class="ae-muted small">Hover a space to highlight the cameras that see it.</p>
        </template>
      </div>
      <div class="ae-row">
        <button class="ae-btn primary" type="button" @click="showWall = !showWall">
          {{ showWall ? 'Show map' : 'Show camera wall' }}
        </button>
      </div>
      <p class="ae-muted small" style="margin-top: 10px">
        <template v-if="!lot.real">Demo lot feeds are the team's test recordings, looped in step with the clock.</template>
        Street and real-lot feeds are public traffic cameras. On the map, red ground is watched by a camera; faint dashed red is an estimated view.
      </p>
    </template>
    <p v-else-if="loading" class="ae-muted">Loading lot…</p>

    <Teleport to=".ae-mapwrap">
      <div v-if="lot && showWall" class="wall" :class="{ single: focused }">
        <div class="wall-head">
          <strong>{{ lot.name }}</strong>
          <span class="ae-muted">{{ feeds.length }} feeds · {{ timeLabel }}</span>
          <button v-if="focused" class="ae-btn" type="button" @click="focused = null">All cameras</button>
          <button class="ae-btn" type="button" @click="showWall = false">Map</button>
        </div>
        <div class="grid">
          <figure
            v-for="f in visibleFeeds"
            :key="f.key"
            class="tile"
            :class="{ hot: hoverSpace && f.spaces.includes(hoverSpace), dim: hoverSpace && !f.spaces.includes(hoverSpace) }"
            tabindex="0"
            role="button"
            :aria-label="`${f.name}, ${focused ? 'show all cameras' : 'enlarge'}`"
            @click="toggleFocus(f)"
            @keydown.enter="toggleFocus(f)"
          >
            <video v-if="f.type === 'video'" :src="feedSrc(f)" autoplay muted loop playsinline preload="auto" @loadedmetadata="sync"></video>
            <img v-else :src="feedSrc(f)" :alt="`Latest frame from ${f.name}`" />
            <figcaption>
              <span class="name">{{ f.name }}</span>
              <span class="group">{{ f.group }}</span>
            </figcaption>
            <span class="badge" :class="f.type">
              ● {{ f.type === 'video' ? 'DEMO REPLAY' : f.type === 'snapshot' ? 'DEMO STILL' : 'LIVE · PUBLIC' }}
            </span>
            <span class="sees" v-if="f.spaces.length">Sees {{ f.spaces.join(' ') }}</span>
          </figure>
        </div>
      </div>
    </Teleport>
  </section>
</template>

<style scoped>
.lots { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 10px 0; }
.lot {
  all: unset; cursor: pointer; display: flex; flex-direction: column; gap: 2px; padding: 10px 12px;
  border-radius: 10px; background: #111a28; border: 1px solid rgba(255, 255, 255, 0.09);
}
.lot span { font-size: 12px; color: #9aa7b8; }
.lot.on { border-color: #3b82f6; background: rgba(59, 130, 246, 0.12); }
.lot:focus-visible { outline: 2px solid #3b82f6; }
.live.demo { color: #fbbf24; }
.live { color: #ef4444; font-size: 11px; font-weight: 700; letter-spacing: 0.4px; }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); text-align: center; margin: 10px 0 4px; }
.stats b { display: block; font-size: 16px; }
.stats span { font-size: 11px; color: #9aa7b8; }
.spaces { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.space {
  all: unset; cursor: default; text-align: center; padding: 6px 0; border-radius: 8px; font-weight: 600; font-size: 13px;
  background: rgba(239, 68, 68, 0.14); color: #fca5a5; border: 1px solid transparent;
}
.space small { display: block; font-weight: 400; font-size: 10px; opacity: 0.8; }
.space small::after { content: ' cam'; }
.space.seen { background: rgba(59, 130, 246, 0.16); color: #bfdbfe; }
.space.hot { border-color: #fff; }
.space:focus-visible { outline: 2px solid #3b82f6; }
.small { font-size: 12px; }

.wall {
  position: absolute; inset: 0; z-index: 5; background: #05080d; display: flex; flex-direction: column;
  padding: 14px; box-sizing: border-box; gap: 10px;
}
.wall-head { display: flex; align-items: center; gap: 12px; color: #e8edf5; }
.wall-head strong { font-size: 16px; }
.wall-head .ae-muted { flex: 1; }
.grid {
  flex: 1; min-height: 0; display: grid; gap: 10px; overflow: auto;
  grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); grid-auto-rows: minmax(200px, auto); align-content: start;
}
.single .grid { grid-template-columns: 1fr; grid-auto-rows: 1fr; }
.tile {
  position: relative; margin: 0; background: #000; border-radius: 10px; overflow: hidden; cursor: zoom-in;
  aspect-ratio: 16 / 9; border: 2px solid transparent; transition: opacity 0.15s, border-color 0.15s;
}
.single .tile { aspect-ratio: auto; cursor: zoom-out; }
.tile:focus-visible { outline: 2px solid #3b82f6; }
.tile.hot { border-color: #3b82f6; }
.tile.dim { opacity: 0.35; }
.tile video, .tile img { width: 100%; height: 100%; object-fit: contain; display: block; background: #000; }
figcaption {
  position: absolute; left: 0; right: 0; bottom: 0; padding: 18px 10px 8px; display: flex; flex-direction: column;
  background: linear-gradient(transparent, rgba(0, 0, 0, 0.8)); color: #fff;
}
figcaption .name { font-weight: 600; font-size: 13px; }
figcaption .group { font-size: 11px; color: #cbd5e1; }
.badge {
  position: absolute; top: 8px; left: 8px; font-size: 10px; font-weight: 700; letter-spacing: 0.4px; padding: 2px 7px;
  border-radius: 6px; background: rgba(0, 0, 0, 0.65); color: #ef4444;
}
.badge.snapshot, .badge.video { color: #fbbf24; }
.badge.street { color: #f87171; }
.clock {
  position: absolute; top: 8px; right: 8px; font: 600 11px ui-monospace, SFMono-Regular, Menlo, monospace;
  padding: 2px 7px; border-radius: 6px; background: rgba(0, 0, 0, 0.65); color: #fff;
}
.sees {
  position: absolute; bottom: 8px; right: 8px; font-size: 11px; padding: 2px 7px; border-radius: 6px;
  background: rgba(59, 130, 246, 0.85); color: #fff;
}
</style>
