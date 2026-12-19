<script setup>
// Parking Guard: pick a public camera, click a parked car, and AutoEye keeps
// checking that car on every new picture. Pictures come from the local public
// camera service (/api/cctv); watches live in the owner API (/car-watches).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';
import * as map from '../map.js';
import { clearCoverage, drawCoverage, metersBetween, publicCameras } from '../coverage.js';

// Where your car can be. San Francisco is the demo venue, but its public
// cameras all watch freeways, so the other cities carry the cameras where
// parked cars are actually in view (checked by eye).
const AREAS = [
  { key: 'sf', name: 'San Francisco', lat: 37.7895, lon: -122.397, radiusM: 9000, tz: 'America/Los_Angeles', spots: [] },
  { key: 'syd', name: 'Sydney', lat: -33.885, lon: 151.215, radiusM: 6000, tz: 'Australia/Sydney', spots: [
    { id: 'nsw-bf8f8b63-e84a-4dfa-b6bf-d1a2566bf1d7', name: 'Oxford St & Young St', kind: 'Street parking' },
    { id: 'nsw-55001881-5556-46fd-8551-181b01359c5f', name: 'Cleveland St, Surry Hills', kind: 'Street parking' },
  ] },
  { key: 'spk', name: 'Spokane, WA', lat: 47.655, lon: -117.423, radiusM: 5000, tz: 'America/Los_Angeles', spots: [
    { id: 'wsdot-4010', name: '2nd Ave & Monroe St', kind: 'Street parking' },
    { id: 'wsdot-4009', name: '3rd Ave & Washington St', kind: 'Street parking' },
  ] },
  { key: 'sea', name: 'Seattle, WA', lat: 47.6029, lon: -122.3382, radiusM: 5000, tz: 'America/Los_Angeles', spots: [
    { id: 'wsdot-10309', name: 'Ferry holding lot', kind: 'Car park' },
  ] },
  { key: 'gorge', name: 'Columbia Gorge, OR', lat: 45.5791, lon: -122.1207, radiusM: 8000, tz: 'America/Los_Angeles', spots: [
    { id: 'world-or-568', name: 'Multnomah Falls parking', kind: 'Car park' },
  ] },
  { key: 'vic', name: 'Victoria, BC', lat: 48.4548, lon: -123.3767, radiusM: 6000, tz: 'America/Vancouver', spots: [
    { id: 'drivebc-982', name: 'Carey Rd shopping centre', kind: 'Car park' },
  ] },
  { key: 'sat', name: 'San Antonio, TX', lat: 29.4944, lon: -98.548, radiusM: 8000, tz: 'America/Chicago', spots: [
    { id: 'txdot-sat-SUggMTAgYXQgQ3Jvc3Nyb2FkcyBQYXJrIGFuZCBSaWRl', name: 'Crossroads Park & Ride', kind: 'Car park' },
  ] },
];
const SPOT_BY_ID = Object.fromEntries(AREAS.flatMap((a) => a.spots.map((s) => [s.id, { ...s, area: a }])));
const DEFAULT_BOX = { w: 0.1, h: 0.12 };

const store = useAutoEye();
const catalog = ref([]);
const area = ref(AREAS[0]);
const camera = ref(null); // selected catalog entry (+ title, place)
const watches = ref([]);
const pollSeconds = ref(20);
const showWall = ref(false);
const query = ref('');
const draft = ref(null); // {x,y,w,h} normalised, being drawn
const drag = ref(null);
const label = ref('');
const busy = ref(false);
const error = ref(null);
const tick = ref(Date.now());
const frameOk = ref(true);
const imgBox = ref(null);
let timers = [];
let offEvent = null;
let offPick = null;

// Cameras in the chosen city: ones with parked cars in view first, then nearest.
const areaCameras = computed(() => {
  const a = area.value;
  const featured = a.spots.map((s) => catalog.value.find((c) => c.id === s.id)).filter(Boolean);
  const rest = catalog.value
    .filter((c) => !SPOT_BY_ID[c.id] && metersBetween(a, c) <= a.radiusM)
    .sort((x, y) => metersBetween(a, x) - metersBetween(a, y))
    .slice(0, 30);
  return [...featured, ...rest];
});
const localTime = computed(() => {
  tick.value; // refresh with the frame timer
  const tz = (camera.value && SPOT_BY_ID[camera.value.id]?.area.tz) || area.value.tz;
  return new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', timeZone: tz });
});
const timeIn = (tz) => (tick.value, new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', timeZone: tz }));
const cleanName = (n) => n.replace(/\s*\[.*\]$/, '');
const results = computed(() => {
  const q = query.value.trim().toLowerCase();
  if (q.length < 2) return [];
  return catalog.value.filter((c) => `${c.name} ${c.city} ${c.provider}`.toLowerCase().includes(q)).slice(0, 25);
});
const frameUrl = computed(() =>
  camera.value ? `/api/cctv/frame/${encodeURIComponent(camera.value.id)}?ts=${Math.floor(tick.value / 10000)}` : null,
);
const here = computed(() => watches.value.filter((w) => w.camera_id === camera.value?.id));
const ago = (t) => {
  if (!t) return 'never';
  const s = Math.max(0, Math.round((Date.now() - new Date(t).getTime()) / 1000));
  return s < 60 ? `${s} s ago` : `${Math.round(s / 60)} min ago`;
};
const pct = (v) => `${(v * 100).toFixed(2)}%`;
const boxStyle = (r) =>
  Array.isArray(r)
    ? { left: pct(r[0]), top: pct(r[1]), width: pct(r[2]), height: pct(r[3]) }
    : { left: pct(r.x), top: pct(r.y), width: pct(r.w), height: pct(r.h) };

function cropStyle(w, kind) {
  const [x, y, bw, bh] = w.roi;
  const fw = w.frame?.w || 16;
  const fh = w.frame?.h || 9;
  const v = encodeURIComponent(kind === 'latest' ? w.last_checked_at || w.created_at : 'ref');
  return {
    backgroundImage: `url(/ae/v1/car-watches/${w.id}/image?kind=${kind}&v=${v})`,
    backgroundSize: `${100 / bw}% ${100 / bh}%`,
    backgroundPosition: `${bw < 1 ? (x / (1 - bw)) * 100 : 0}% ${bh < 1 ? (y / (1 - bh)) * 100 : 0}%`,
    aspectRatio: `${(bw * fw) / (bh * fh)}`,
  };
}

const STATE = {
  watching: { text: 'Car is there', cls: 'ok' },
  moved: { text: 'Car moved!', cls: 'bad' },
  offline: { text: 'Camera offline', cls: 'off' },
};

async function loadWatches() {
  try {
    const r = await request('car-watches');
    watches.value = r.items;
    pollSeconds.value = r.poll_seconds;
    drawWatched();
  } catch {
    /* keep the last list */
  }
}

function drawWatched() {
  map.draw('lots', {
    type: 'FeatureCollection',
    features: watches.value
      .filter((w) => w.point)
      .map((w) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [w.point.lon, w.point.lat] },
        properties: { id: 'watch:' + w.id, label: w.label || w.camera_name, color: w.state === 'moved' ? '#ef4444' : '#22c55e', size: 13 },
      })),
  });
}

function drawArea() {
  map.draw('cameras', {
    type: 'FeatureCollection',
    features: areaCameras.value.map((c) => {
      const on = camera.value?.id === c.id;
      const parked = Boolean(SPOT_BY_ID[c.id]);
      return {
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
        properties: { id: c.id, label: on || parked ? SPOT_BY_ID[c.id]?.name || cleanName(c.name) : undefined, color: on ? '#22c55e' : parked ? '#f59e0b' : '#3b82f6', size: on ? 15 : parked ? 12 : 8 },
      };
    }),
  });
}

// Choose a city: fly there and show its cameras. Cities with parked cars in
// view open their first such camera straight away.
function chooseArea(a, { open = true } = {}) {
  area.value = a;
  camera.value = null;
  draft.value = null;
  showWall.value = false;
  error.value = null;
  query.value = '';
  drawArea();
  drawCoverage(a, a.radiusM);
  if (open && a.spots.length) pick(a.spots[0], { fly: false });
  else map.frame([a], { minRange: a.radiusM * 1.6, pitchDeg: -55 });
}

const areaOf = (w) => SPOT_BY_ID[w.camera_id]?.area || (w.point ? nearestArea(w.point) : null);
const inArea = (w) =>
  area.value.key === 'other' ? w.point && metersBetween(area.value, w.point) <= area.value.radiusM : areaOf(w)?.key === area.value.key;
const localWatches = computed(() => watches.value.filter(inArea));
const elsewhere = computed(() => {
  const out = new Map();
  for (const w of watches.value) {
    const a = areaOf(w);
    if (!a || inArea(w)) continue;
    out.set(a.key, { area: a, count: (out.get(a.key)?.count || 0) + 1 });
  }
  return [...out.values()];
});
const placeOf = (w) => SPOT_BY_ID[w.camera_id]?.area.name || (w.point ? nearestArea(w.point).name : '');

function nearestArea(p) {
  return AREAS.reduce((best, a) => (metersBetween(a, p) < metersBetween(best, p) ? a : best), AREAS[0]);
}

function pick(entry, { fly = true } = {}) {
  const c = catalog.value.find((x) => x.id === entry.id);
  if (!c) {
    error.value = 'That camera is not in the public camera list right now.';
    return;
  }
  const spot = SPOT_BY_ID[c.id];
  const home = spot?.area || nearestArea(c);
  if (metersBetween(home, c) > home.radiusM * 3) {
    // A camera from search that is outside every listed city: stand alone.
    area.value = { key: 'other', name: c.city || 'Elsewhere', lat: c.lat, lon: c.lon, radiusM: 3000, tz: undefined, spots: [] };
  } else if (home.key !== area.value.key) {
    area.value = home;
  }
  camera.value = { ...c, title: spot?.name || entry.name || cleanName(c.name), place: area.value.name };
  draft.value = null;
  frameOk.value = true;
  error.value = null;
  showWall.value = true;
  query.value = '';
  tick.value = Date.now();
  drawArea();
  drawCoverage(c, 400);
  if (fly) map.frame([c], { minRange: 350, pitchDeg: -50 });
  else map.frame([c], { minRange: 1200, pitchDeg: -55 });
}

function openWatch(w) {
  pick({ id: w.camera_id, name: w.camera_name });
}

// Drawing: a click drops a default box on the car; a drag draws your own.
function norm(e) {
  const r = imgBox.value.getBoundingClientRect();
  return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) };
}
function down(e) {
  if (busy.value) return;
  e.preventDefault();
  imgBox.value.setPointerCapture?.(e.pointerId);
  drag.value = norm(e);
  draft.value = { ...drag.value, w: 0, h: 0 };
}
function move(e) {
  if (!drag.value) return;
  const p = norm(e);
  draft.value = { x: Math.min(p.x, drag.value.x), y: Math.min(p.y, drag.value.y), w: Math.abs(p.x - drag.value.x), h: Math.abs(p.y - drag.value.y) };
}
function up() {
  if (!drag.value) return;
  const d = draft.value;
  if (d.w < 0.02 || d.h < 0.02) {
    const { w, h } = DEFAULT_BOX;
    draft.value = { x: Math.min(1 - w, Math.max(0, drag.value.x - w / 2)), y: Math.min(1 - h, Math.max(0, drag.value.y - h / 2)), w, h };
  }
  drag.value = null;
}

async function watchIt() {
  const d = draft.value;
  if (!d || !camera.value) return;
  busy.value = true;
  error.value = null;
  try {
    await request('car-watches', {
      method: 'POST',
      body: {
        camera_id: camera.value.id,
        camera_name: camera.value.title,
        lat: camera.value.lat,
        lon: camera.value.lon,
        roi: [d.x, d.y, d.w, d.h].map((v) => Math.round(v * 10000) / 10000),
        label: label.value.trim() || null,
      },
    });
    draft.value = null;
    label.value = '';
    await loadWatches();
  } catch (err) {
    error.value = err.message;
  } finally {
    busy.value = false;
  }
}

async function checkNow(w) {
  try {
    await request(`car-watches/${w.id}/check`, { method: 'POST' });
    await loadWatches();
  } catch (err) {
    error.value = err.message;
  }
}

async function stopWatch(w) {
  try {
    await request(`car-watches/${w.id}/stop`, { method: 'POST' });
    await loadWatches();
  } catch (err) {
    error.value = err.message;
  }
}

function onKey(e) {
  if (e.key === 'Escape') draft.value = null;
}

onMounted(async () => {
  catalog.value = await publicCameras();
  await loadWatches();
  // Coming from Parking → "Watch my car here": centre on that lot.
  const lot = store.params?.lot;
  if (lot && Number.isFinite(lot.lat) && Number.isFinite(lot.lon)) {
    const home = nearestArea(lot);
    chooseArea({ ...home, name: home.name, lotName: lot.name, lat: lot.lat, lon: lot.lon, radiusM: Math.min(home.radiusM, 4000) }, { open: false });
  } else chooseArea(AREAS[0]);
  offPick = store.onPick((e) => {
    if (e.layer !== 'cameras' || !e.id) return;
    const c = catalog.value.find((x) => x.id === e.id);
    if (c) pick({ id: c.id });
  });
  timers = [setInterval(() => (tick.value = Date.now()), 10000), setInterval(loadWatches, 5000)];
  offEvent = store.onEvent('car_watch.updated', loadWatches);
  window.addEventListener('keydown', onKey);
});
onBeforeUnmount(() => {
  timers.forEach(clearInterval);
  offEvent?.();
  offPick?.();
  window.removeEventListener('keydown', onKey);
  map.clear('cameras');
  map.clear('lots');
  clearCoverage();
});
</script>

<template>
  <section>
    <p class="ae-muted">Pick a camera, then click a parked car to watch it. AutoEye checks every new picture and alerts you in ASI:One if the car leaves.</p>
    <p v-if="error" class="ae-alert" role="alert">{{ error }}</p>

    <h3>Where is your car parked?</h3>
    <div class="areas" role="group" aria-label="City">
      <button v-for="a in AREAS" :key="a.key" type="button" class="chip" :class="{ on: area.key === a.key }" :aria-pressed="area.key === a.key" @click="chooseArea(a)">
        {{ a.name }}
      </button>
    </div>
    <p v-if="area.key === 'sf'" class="ae-card note">
      <template v-if="area.lotName">No public camera can see <b>{{ area.lotName }}</b>. </template>
      San Francisco's public cameras all point at freeways, so there are no parked cars to watch here yet.
      To try it on a real parked car, pick
      <a href="#" @click.prevent="chooseArea(AREAS[1])">Sydney</a> ({{ timeIn(AREAS[1].tz) }} there) or
      <a href="#" @click.prevent="chooseArea(AREAS[2])">Spokane</a> ({{ timeIn(AREAS[2].tz) }} there).
    </p>
    <p v-else-if="area.lotName" class="ae-card note">Showing public cameras near <b>{{ area.lotName }}</b>.</p>

    <template v-if="localWatches.length">
      <h3>Your cars in {{ area.name }}</h3>
      <div v-for="w in localWatches" :key="w.id" class="ae-card watch" :class="STATE[w.state]?.cls">
        <div class="ae-row">
          <strong style="flex: 1">{{ w.label || 'Car' }} <span class="ae-muted">· {{ w.camera_name }}, {{ placeOf(w) }}</span></strong>
          <span class="pill" :class="STATE[w.state]?.cls">{{ STATE[w.state]?.text || w.state }}</span>
        </div>
        <div class="crops">
          <figure><div class="crop" :style="cropStyle(w, 'reference')"></div><figcaption>When you started</figcaption></figure>
          <figure><div class="crop" :style="cropStyle(w, 'latest')"></div><figcaption>Latest picture</figcaption></figure>
        </div>
        <p class="ae-muted small">
          Match {{ w.score == null ? '–' : Math.round(w.score * 100) + '%' }} · checked {{ ago(w.last_checked_at) }}
          <template v-if="w.moved_at"> · moved {{ ago(w.moved_at) }}</template>
        </p>
        <div class="ae-row">
          <button class="ae-btn" type="button" @click="openWatch(w)">View camera</button>
          <button class="ae-btn" type="button" @click="checkNow(w)">Check now</button>
          <button class="ae-btn" type="button" @click="stopWatch(w)">Stop</button>
        </div>
      </div>
    </template>
    <p v-if="elsewhere.length" class="ae-muted small">
      You also watch cars in
      <template v-for="(e, i) in elsewhere" :key="e.area.key"
        >{{ i ? ', ' : '' }}<a href="#" class="link" @click.prevent="chooseArea(e.area)">{{ e.area.name }} ({{ e.count }})</a></template
      >.
    </p>

    <h3>Cameras in {{ area.name }} <span class="ae-muted small">· {{ localTime }} there</span></h3>
    <input v-model="query" type="search" placeholder="Find any public camera…" aria-label="Find a camera" style="width: 100%; box-sizing: border-box" />
    <ul v-if="results.length" class="spots">
      <li v-for="c in results" :key="c.id">
        <button type="button" @click="pick({ id: c.id, name: cleanName(c.name) })">
          <span>{{ c.name }}</span><small>{{ c.city }} · {{ c.provider }}</small>
        </button>
      </li>
    </ul>
    <ul v-else class="spots">
      <li v-for="c in areaCameras" :key="c.id">
        <button type="button" :class="{ on: camera?.id === c.id }" @click="pick({ id: c.id })">
          <span>{{ SPOT_BY_ID[c.id]?.name || cleanName(c.name) }}</span>
          <small>
            <b v-if="SPOT_BY_ID[c.id]" class="tag">{{ SPOT_BY_ID[c.id].kind }} · parked cars in view</b>
            <template v-else>{{ c.provider }} · {{ (metersBetween(area, c) / 1000).toFixed(1) }} km</template>
          </small>
        </button>
      </li>
      <li v-if="!areaCameras.length" class="ae-muted small">No public cameras listed here.</li>
    </ul>
    <button class="ae-btn" type="button" style="margin-top: 10px" @click="showWall = !showWall">
      {{ showWall ? 'Show map' : 'Show camera' }}
    </button>

    <Teleport to=".ae-mapwrap">
      <div v-if="camera && showWall" class="stage">
        <div class="stage-head">
          <div>
            <strong>{{ camera.title }}</strong>
            <span class="ae-muted"> · {{ camera.place }} · {{ localTime }} local · {{ camera.provider }}</span>
          </div>
          <span class="live">● LIVE</span>
          <button class="ae-btn" type="button" @click="showWall = false">Map</button>
        </div>
        <div class="frame-wrap">
          <div ref="imgBox" class="frame" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up">
            <img :src="frameUrl" :alt="`Latest picture from ${camera.title}`" draggable="false" @load="frameOk = true" @error="frameOk = false" />
            <div v-for="w in here" :key="w.id" class="box" :class="STATE[w.state]?.cls" :style="boxStyle(w.roi)">
              <span>{{ w.label || 'Car' }} · {{ STATE[w.state]?.text }}</span>
            </div>
            <div v-if="draft && (draft.w || drag)" class="box draft" :style="boxStyle(draft)"></div>
          </div>
        </div>
        <p v-if="!frameOk" class="ae-alert">This camera is not sending a picture right now. Try another one.</p>
        <div class="stage-foot">
          <template v-if="draft && !drag && draft.w">
            <input v-model="label" type="text" maxlength="60" placeholder="Name it (e.g. my silver Civic)" aria-label="Car name" />
            <button class="ae-btn primary" type="button" :disabled="busy" @click="watchIt">{{ busy ? 'Starting…' : 'Watch this car' }}</button>
            <button class="ae-btn" type="button" @click="draft = null">Cancel</button>
          </template>
          <span v-else class="ae-muted">Click a parked car, or drag a box around it. The picture updates every few minutes; AutoEye checks every {{ pollSeconds }} s.</span>
        </div>
      </div>
    </Teleport>
  </section>
</template>

<style scoped>
.small { font-size: 12px; font-weight: 400; }
.areas { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { all: unset; cursor: pointer; font-size: 12px; padding: 5px 10px; border-radius: 999px; border: 1px solid rgba(255, 255, 255, 0.14); color: #cbd5e1; }
.chip:hover { background: rgba(255, 255, 255, 0.06); }
.chip.on { background: rgba(59, 130, 246, 0.22); border-color: #3b82f6; color: #fff; }
.chip:focus-visible { outline: 2px solid #3b82f6; }
.note { font-size: 12.5px; line-height: 1.5; margin-top: 10px; }
.note a, .link { color: #60a5fa; }
.tag { font-weight: 600; color: #fbbf24; }
.spots { list-style: none; margin: 6px 0 0; padding: 0; max-height: 42vh; overflow-y: auto; }
.spots button {
  all: unset; cursor: pointer; display: flex; flex-direction: column; width: 100%; box-sizing: border-box; padding: 7px 10px; border-radius: 8px;
}
.spots button:hover { background: rgba(255, 255, 255, 0.05); }
.spots button.on { background: rgba(59, 130, 246, 0.16); }
.spots button:focus-visible { outline: 2px solid #3b82f6; }
.spots small { color: #9aa7b8; font-size: 11px; }
.watch.bad { border-color: rgba(239, 68, 68, 0.7); }
.pill { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }
.pill.ok { background: rgba(34, 197, 94, 0.18); color: #4ade80; }
.pill.bad { background: rgba(239, 68, 68, 0.2); color: #f87171; }
.pill.off { background: rgba(148, 163, 184, 0.2); color: #cbd5e1; }
.crops { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 8px 0 4px; }
.crops figure { margin: 0; }
.crops figcaption { font-size: 11px; color: #9aa7b8; margin-top: 3px; }
.crop { width: 100%; max-height: 120px; background-color: #000; background-repeat: no-repeat; border-radius: 6px; }

.stage { position: absolute; inset: 0; z-index: 5; background: #05080d; display: flex; flex-direction: column; padding: 14px; box-sizing: border-box; gap: 10px; }
.stage-head { display: flex; align-items: center; gap: 12px; color: #e8edf5; }
.stage-head > div { flex: 1; }
.stage-head strong { font-size: 16px; }
.live { color: #ef4444; font-size: 11px; font-weight: 700; letter-spacing: 0.4px; }
.frame-wrap { flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; }
.frame { position: relative; display: inline-block; cursor: crosshair; touch-action: none; user-select: none; line-height: 0; }
.frame img { display: block; max-width: 100%; max-height: calc(100vh - 170px); border-radius: 8px; }
.box { position: absolute; border: 2px solid #22c55e; border-radius: 4px; box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.6); pointer-events: none; }
.box span {
  position: absolute; left: -2px; bottom: 100%; margin-bottom: 3px; white-space: nowrap; font: 600 11px/1.4 system-ui, sans-serif;
  padding: 1px 6px; border-radius: 4px; background: #22c55e; color: #04130a;
}
.box.bad { border-color: #ef4444; }
.box.bad span { background: #ef4444; color: #fff; }
.box.off { border-color: #94a3b8; }
.box.off span { background: #94a3b8; }
.box.draft { border: 2px dashed #3b82f6; background: rgba(59, 130, 246, 0.15); }
.stage-foot { display: flex; gap: 8px; align-items: center; min-height: 40px; }
.stage-foot input { flex: 1; max-width: 320px; }
</style>
