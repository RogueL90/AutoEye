<script setup>
// Parking Guard: pick a public camera, click a parked car, and AutoEye keeps
// checking that car on every new picture. Pictures come from the local public
// camera service (/api/cctv); watches live in the owner API (/car-watches).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';
import * as map from '../map.js';
import { clearCoverage, drawCoverage, publicCameras } from '../coverage.js';

// Public cameras where cars park, checked by eye.
const SPOTS = [
  { group: 'Street parking', id: 'nsw-bf8f8b63-e84a-4dfa-b6bf-d1a2566bf1d7', name: 'Oxford St & Young St', place: 'Sydney' },
  { group: 'Street parking', id: 'nsw-55001881-5556-46fd-8551-181b01359c5f', name: 'Cleveland St, Surry Hills', place: 'Sydney' },
  { group: 'Street parking', id: 'wsdot-4010', name: '2nd Ave & Monroe St', place: 'Spokane, WA' },
  { group: 'Street parking', id: 'wsdot-4009', name: '3rd Ave & Washington St', place: 'Spokane, WA' },
  { group: 'Car parks', id: 'world-or-568', name: 'Multnomah Falls parking', place: 'Oregon' },
  { group: 'Car parks', id: 'drivebc-982', name: 'Carey Rd shopping centre', place: 'Victoria, BC' },
  { group: 'Car parks', id: 'wsdot-10309', name: 'Seattle ferry holding lot', place: 'Seattle, WA' },
  { group: 'Car parks', id: 'txdot-sat-SUggMTAgYXQgQ3Jvc3Nyb2FkcyBQYXJrIGFuZCBSaWRl', name: 'Crossroads Park & Ride', place: 'San Antonio, TX' },
];
const DEFAULT_BOX = { w: 0.1, h: 0.12 };

const store = useAutoEye();
const catalog = ref([]);
const camera = ref(null); // selected catalog entry (+ title, place)
const watches = ref([]);
const pollSeconds = ref(20);
const showWall = ref(true);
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

const groups = computed(() => {
  const out = {};
  for (const s of SPOTS) (out[s.group] ||= []).push(s);
  return out;
});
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

function pick(entry) {
  const c = catalog.value.find((x) => x.id === entry.id);
  if (!c) {
    error.value = 'That camera is not in the public camera list right now.';
    return;
  }
  camera.value = { ...c, title: entry.name || c.name, place: entry.place || c.city };
  draft.value = null;
  frameOk.value = true;
  error.value = null;
  showWall.value = true;
  query.value = '';
  tick.value = Date.now();
  map.draw('cameras', {
    type: 'FeatureCollection',
    features: [{ type: 'Feature', geometry: { type: 'Point', coordinates: [c.lon, c.lat] }, properties: { id: 'cctv:' + c.id, label: camera.value.title, color: '#3b82f6', size: 13 } }],
  });
  drawCoverage(c, 400);
  map.frame([c], { minRange: 350, pitchDeg: -50 });
}

function openWatch(w) {
  const spot = SPOTS.find((s) => s.id === w.camera_id);
  pick(spot || { id: w.camera_id, name: w.camera_name });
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
  const first = watches.value[0];
  if (first) openWatch(first);
  else pick(SPOTS[0]);
  timers = [setInterval(() => (tick.value = Date.now()), 10000), setInterval(loadWatches, 5000)];
  offEvent = store.onEvent('car_watch.updated', loadWatches);
  window.addEventListener('keydown', onKey);
});
onBeforeUnmount(() => {
  timers.forEach(clearInterval);
  offEvent?.();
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

    <template v-if="watches.length">
      <h3>Your cars</h3>
      <div v-for="w in watches" :key="w.id" class="ae-card watch" :class="STATE[w.state]?.cls">
        <div class="ae-row">
          <strong style="flex: 1">{{ w.label || 'Car' }} <span class="ae-muted">· {{ w.camera_name }}</span></strong>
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

    <h3>Cameras</h3>
    <input v-model="query" type="search" placeholder="Find any public camera…" aria-label="Find a camera" style="width: 100%; box-sizing: border-box" />
    <ul v-if="results.length" class="spots">
      <li v-for="c in results" :key="c.id">
        <button type="button" @click="pick({ id: c.id, name: c.name.replace(/\s*\[.*\]$/, ''), place: c.city })">
          <span>{{ c.name }}</span><small>{{ c.city }} · {{ c.provider }}</small>
        </button>
      </li>
    </ul>
    <template v-else>
      <div v-for="(list, g) in groups" :key="g">
        <p class="group">{{ g }}</p>
        <ul class="spots">
          <li v-for="s in list" :key="s.id">
            <button type="button" :class="{ on: camera?.id === s.id }" @click="pick(s)">
              <span>{{ s.name }}</span><small>{{ s.place }}</small>
            </button>
          </li>
        </ul>
      </div>
    </template>
    <button class="ae-btn" type="button" style="margin-top: 10px" @click="showWall = !showWall">
      {{ showWall ? 'Show map' : 'Show camera' }}
    </button>

    <Teleport to=".ae-mapwrap">
      <div v-if="camera && showWall" class="stage">
        <div class="stage-head">
          <div>
            <strong>{{ camera.title }}</strong>
            <span class="ae-muted"> · {{ camera.place }} · {{ camera.provider }}</span>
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
.small { font-size: 12px; }
.group { margin: 12px 0 4px; font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; color: #9aa7b8; }
.spots { list-style: none; margin: 4px 0 0; padding: 0; }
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
