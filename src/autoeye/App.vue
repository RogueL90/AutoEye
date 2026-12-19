<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue';
import { useAutoEye } from './store.js';
import { contentUrl, request } from './client.js';
import * as map from './map.js';
import Login from './components/Login.vue';
import Home from './components/Home.vue';

const props = defineProps({ linkToken: { type: String, default: null } });
const store = useAutoEye();
const pending = ref(props.linkToken); // kept in memory only
// B's parking pages (Replay, ParkingRecorder) take the shell's store and client this way.
provide('autoeye-parking', { store, request, contentUrl });
const linkError = ref(null);
const panelOpen = ref(true);

const pages = {
  cameras: defineAsyncComponent(() => import('./components/Cameras.vue')),
  pairing: defineAsyncComponent(() => import('./components/Pairing.vue')),
  compare: defineAsyncComponent(() => import('./components/CompareMap.vue')),
  location: defineAsyncComponent(() => import('./components/LocationComparison.vue')),
  parking: defineAsyncComponent(() => import('./parking/ParkingPage.vue')),
  replay: defineAsyncComponent(() => import('./parking/Replay.vue')),
  recorder: defineAsyncComponent(() => import('./parking/ParkingRecorder.vue')),
  recovery: defineAsyncComponent(() => import('./recovery/RecoveryPage.vue')),
  review: defineAsyncComponent(() => import('./recovery/Review.vue')),
  export: defineAsyncComponent(() => import('./recovery/Export.vue')),
  escalation: defineAsyncComponent(() => import('./components/EscalationPage.vue')),
};
const nav = [
  { page: 'home', label: 'Overview', icon: '◎' },
  { page: 'cameras', label: 'Live cameras', icon: '◉' },
  { page: 'compare', label: 'Parking', icon: '▦' },
  { page: 'parking', label: 'Parking Guard', icon: '⛨' },
  { page: 'recovery', label: 'Vehicle Recovery', icon: '⌖' },
  { page: 'escalation', label: 'Police reports', icon: '⚑' },
  { page: 'location', label: 'Where is it?', icon: '➤' },
  { page: 'pairing', label: 'ASI:One', icon: '✉' },
];
const current = computed(() => pages[store.page] || null);
const EXTRA_TITLES = { replay: 'Replay', recorder: 'Recorded parking (team cameras)', review: 'Review', export: 'Export' };
const title = computed(() => nav.find((n) => n.page === store.page)?.label || EXTRA_TITLES[store.page] || '');
const modeLabel = computed(() => (store.mode === 'live' ? 'Live' : 'Replay · demo data'));
const paired = computed(() => store.pairingStatus?.state === 'verified');

function open(page) {
  store.go(page);
  panelOpen.value = true;
}

async function openLink() {
  if (!pending.value || !store.session) return;
  const token = pending.value;
  try {
    const target = await request('open/resolve', { method: 'POST', body: { token }, key: `open-${token.slice(0, 12)}` });
    pending.value = null;
    store.openTarget = target;
    if (target.view === 'compare') store.go('compare', { snapshot_id: target.snapshot_id });
    else if (target.view === 'observation' || target.view === 'pin') store.go('location', target);
    else if (target.view === 'replay') store.go('replay', target);
    else if (target.view === 'export') store.go('export', target);
    else if (target.view === 'upload') store.go('recovery', target);
    else if (target.view === 'photo') store.go('review', target);
    else if (target.view === 'car_watch') store.go('parking', { watch_id: target.watch_id });
    else if (target.view === 'escalation') store.go('escalation', { escalation_id: target.escalation_id });
    else store.go('home');
  } catch (err) {
    pending.value = null;
    linkError.value = err.status === 410 ? err.message : 'That link is not available for this account.';
  }
}

watch(() => store.session, () => openLink());

function onKey(e) {
  if (e.key === 'Escape') map.skipFlight();
}

onMounted(async () => {
  await store.restore();
  const requested = new URLSearchParams(location.search).get('autoeye');
  if (store.session && requested && pages[requested] && !pending.value) store.go(requested);
  openLink();
  window.addEventListener('keydown', onKey);
});
onBeforeUnmount(() => window.removeEventListener('keydown', onKey));
</script>

<template>
  <div class="ae-app" :class="{ signedout: !store.session }">
    <aside class="ae-side" aria-label="AutoEye navigation">
      <div class="ae-brand"><span class="ae-logo" aria-hidden="true">◉</span> AutoEye</div>
      <nav v-if="store.session" class="ae-nav">
        <button
          v-for="n in nav"
          :key="n.page"
          type="button"
          :class="{ on: store.page === n.page }"
          :aria-current="store.page === n.page ? 'page' : undefined"
          @click="open(n.page)"
        >
          <span class="ico" aria-hidden="true">{{ n.icon }}</span>{{ n.label }}
          <span v-if="n.page === 'pairing'" class="pill" :class="{ ok: paired }">{{ paired ? 'paired' : 'not paired' }}</span>
        </button>
      </nav>
      <div class="ae-foot" v-if="store.session">
        <span class="ae-conn" :class="store.connection">
          {{ store.connection === 'live' ? 'Connected' : store.connection === 'disconnected' ? 'Disconnected' : 'Connecting' }}
        </span>
        <button class="ae-link" type="button" @click="store.signOut()">Sign out</button>
      </div>
    </aside>

    <section class="ae-panel" :class="{ closed: !panelOpen && store.session }" aria-live="polite">
      <header class="ae-panel-head" v-if="store.session">
        <h1>{{ title }}</h1>
        <button class="ae-icon-btn" type="button" :aria-label="panelOpen ? 'Hide panel' : 'Show panel'" @click="panelOpen = !panelOpen">
          {{ panelOpen ? '‹' : '›' }}
        </button>
      </header>
      <div class="ae-body" v-show="panelOpen || !store.session">
        <p v-if="linkError" class="ae-alert" role="alert">{{ linkError }}</p>
        <p v-if="pending && !store.session" class="ae-note">Sign in to open the location AutoEye sent you.</p>
        <Login v-if="!store.session" />
        <template v-else>
          <Home v-if="store.page === 'home'" />
          <component :is="current" v-else-if="current" />
        </template>
      </div>
    </section>

    <main class="ae-mapwrap">
      <div id="ae-map"></div>
    </main>
  </div>
</template>

<style>
html, body { margin: 0; height: 100%; background: #070b12; overflow: hidden; }
#autoeye-root {
  --ae-bg: #0b111b;
  --ae-bg2: #111a28;
  --ae-fg: #e8edf5;
  --ae-muted: #9aa7b8;
  --ae-line: rgba(255, 255, 255, 0.09);
  --ae-blue: #3b82f6;
  --ae-amber: #f59e0b;
  --ae-green: #22c55e;
  --ae-red: #ef4444;
  height: 100%;
  font: 14px/1.45 system-ui, -apple-system, 'Segoe UI', sans-serif;
  color: var(--ae-fg);
}
.ae-app { display: grid; grid-template-columns: 220px auto 1fr; height: 100%; }
.ae-side {
  display: flex; flex-direction: column; gap: 6px;
  background: #070b12; border-right: 1px solid var(--ae-line); padding: 16px 10px;
}
.ae-brand { font-weight: 800; font-size: 18px; letter-spacing: 0.2px; padding: 4px 10px 14px; display: flex; gap: 8px; align-items: center; }
.ae-logo { color: var(--ae-blue); }
.ae-nav { display: flex; flex-direction: column; gap: 2px; }
.ae-nav button {
  all: unset; cursor: pointer; display: flex; align-items: center; gap: 10px;
  padding: 9px 10px; border-radius: 9px; color: #c9d3e0;
}
.ae-nav button:hover { background: rgba(255, 255, 255, 0.05); }
.ae-nav button.on { background: rgba(59, 130, 246, 0.16); color: #fff; }
.ae-nav .ico { width: 18px; text-align: center; opacity: 0.85; }
.ae-nav .pill { margin-left: auto; font-size: 10px; padding: 1px 6px; border-radius: 999px; background: rgba(255,255,255,.08); color: var(--ae-muted); }
.ae-nav .pill.ok { background: rgba(34, 197, 94, 0.18); color: var(--ae-green); }
.ae-foot { margin-top: auto; display: flex; flex-direction: column; gap: 6px; padding: 10px; font-size: 12px; }
.ae-panel {
  width: 400px; background: var(--ae-bg); border-right: 1px solid var(--ae-line);
  display: flex; flex-direction: column; min-height: 0; transition: width 0.2s;
}
.ae-panel.closed { width: 52px; }
.ae-panel.closed h1 { display: none; }
.ae-panel-head { display: flex; align-items: center; justify-content: space-between; padding: 16px 16px 6px; }
.ae-panel-head h1 { font-size: 18px; margin: 0; }
.ae-icon-btn { all: unset; cursor: pointer; font-size: 20px; padding: 0 8px; color: var(--ae-muted); }
.ae-body { overflow: auto; padding: 8px 16px 20px; flex: 1; }
.ae-mapwrap { position: relative; min-width: 0; }
#ae-map { position: absolute; inset: 0; }
#ae-map .cesium-viewer-bottom { opacity: 0.6; }
#autoeye-root button:focus-visible, #autoeye-root input:focus-visible, #autoeye-root select:focus-visible {
  outline: 2px solid var(--ae-blue); outline-offset: 2px;
}
.ae-badge { font-size: 11px; padding: 2px 8px; border-radius: 999px; background: rgba(245, 158, 11, 0.18); color: var(--ae-amber); align-self: flex-start; }
.ae-badge.live { background: rgba(34, 197, 94, 0.18); color: var(--ae-green); }
.ae-conn { color: var(--ae-muted); }
.ae-conn.live::before { content: '● '; color: var(--ae-green); }
.ae-conn.disconnected::before { content: '● '; color: var(--ae-red); }
.ae-link { all: unset; cursor: pointer; color: var(--ae-blue); }
.ae-note, .ae-muted { color: var(--ae-muted); font-size: 13px; }
.ae-alert { background: rgba(239, 68, 68, 0.15); border: 1px solid rgba(239, 68, 68, 0.4); padding: 8px 10px; border-radius: 8px; }
#autoeye-root h2 { font-size: 16px; margin: 4px 0 8px; }
#autoeye-root h3 { font-size: 14px; margin: 12px 0 6px; }
.ae-btn {
  appearance: none; border: 1px solid var(--ae-line); background: rgba(255, 255, 255, 0.06); color: var(--ae-fg);
  padding: 8px 12px; border-radius: 9px; cursor: pointer; font: inherit;
}
.ae-btn:hover { background: rgba(255, 255, 255, 0.1); }
.ae-btn.primary { background: var(--ae-blue); border-color: var(--ae-blue); color: white; font-weight: 600; }
.ae-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.ae-card { border: 1px solid var(--ae-line); border-radius: 12px; padding: 12px; margin: 10px 0; background: var(--ae-bg2); }
.ae-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
#autoeye-root input[type='text'], #autoeye-root input[type='password'], #autoeye-root input[type='search'], #autoeye-root select {
  background: rgba(255, 255, 255, 0.06); color: var(--ae-fg); border: 1px solid var(--ae-line);
  border-radius: 8px; padding: 8px 10px; font: inherit;
}
#autoeye-root code { background: rgba(255, 255, 255, 0.08); padding: 1px 5px; border-radius: 5px; }
@media (max-width: 760px) {
  .ae-app { grid-template-columns: 1fr; grid-template-rows: auto 1fr auto; }
  .ae-side { flex-direction: row; overflow-x: auto; padding: 8px; border-right: 0; border-bottom: 1px solid var(--ae-line); }
  .ae-brand { padding: 4px 8px; }
  .ae-nav { flex-direction: row; }
  .ae-foot { display: none; }
  .ae-panel { width: auto; grid-row: 3; max-height: 50vh; border-right: 0; border-top: 1px solid var(--ae-line); }
  .ae-panel.closed { width: auto; max-height: 52px; }
  .ae-mapwrap { grid-row: 2; }
}
@media (prefers-reduced-motion: reduce) {
  #autoeye-root * { transition: none !important; animation: none !important; }
}
</style>
