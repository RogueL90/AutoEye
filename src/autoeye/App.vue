<script setup>
import UiButton from '../ui/kit/UiButton.vue';
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useAutoEye } from './store.js';
import { request, contentUrl } from './client.js';
import * as map from './map.js';
import Login from './components/Login.vue';
import Home from './components/Home.vue';

const props = defineProps({ linkToken: { type: String, default: null } });
const store = useAutoEye();
const pending = ref(props.linkToken); // kept in memory only
const linkError = ref(null);
const collapsed = ref(false);

const pages = {
  pairing: defineAsyncComponent(() => import('./components/Pairing.vue')),
  compare: defineAsyncComponent(() => import('./components/CompareMap.vue')),
  location: defineAsyncComponent(() => import('./components/LocationComparison.vue')),
  parking: defineAsyncComponent(() => import('./parking/ParkingPage.vue')),
  replay: defineAsyncComponent(() => import('./parking/Replay.vue')),
  create: defineAsyncComponent(() => import('./recovery/NewCase.vue')),
  recovery: defineAsyncComponent(() => import('./recovery/RecoveryPage.vue')),
  review: defineAsyncComponent(() => import('./recovery/Review.vue')),
  export: defineAsyncComponent(() => import('./recovery/Export.vue')),
};
const current = computed(() => pages[store.page] || null);
const modeLabel = computed(() => (store.mode === 'live' ? 'Live' : 'Replay · preview data'));

async function openLink() {
  if (!pending.value || !store.session) return;
  const token = pending.value;
  pending.value = null;
  try {
    const target = await request('open/resolve', { method: 'POST', body: { token }, key: crypto.randomUUID() });
    store.openTarget = target;
    if (target.view === 'compare') store.go('compare', { snapshot_id: target.snapshot_id });
    else if (target.view === 'photo' && target.media_id) store.go('home', { photo: target.media_id });
    else if (target.case_id) {
      const page = target.view === 'export' ? 'export' : target.sighting_id ? 'review' : 'recovery';
      store.go(page, target);
    }
    else if (target.view === 'observation' || target.view === 'pin') store.go('location', target);
    else if (target.view === 'replay') store.go('replay', target);
    else if (target.view === 'upload' || target.view === 'export') store.go('recovery', target);
    else store.go('home');
  } catch (err) {
    linkError.value = err.status === 410 ? `${err.message}` : 'That link is not available for this account.';
  }
}

watch(() => store.session, () => openLink());

function onLinkChange() {
  const token = location.hash.match(/(?:^#|&)t=([A-Za-z0-9_-]{16,200})/)?.[1];
  if (!token) return;
  history.replaceState(history.state, '', location.pathname + location.search);
  pending.value = token;
  linkError.value = null;
  openLink();
}

function onKey(e) {
  if (e.key === 'Escape') {
    map.skipFlight();
    if (store.page !== 'home') store.go('home');
  }
}

onMounted(async () => {
  await store.restore();
  const requested = new URLSearchParams(location.search).get('autoeye');
  if (store.session && requested && pages[requested] && !props.linkToken) {
    store.go(['export', 'review'].includes(requested) ? 'recovery' : requested);
  }
  openLink();
  window.addEventListener('keydown', onKey);
  window.addEventListener('hashchange', onLinkChange);
});
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey);
  window.removeEventListener('hashchange', onLinkChange);
});
</script>

<template>
  <aside class="ae-panel" :class="{ collapsed }" aria-label="AutoEye">
    <header class="ae-head">
      <UiButton class="ae-grab" type="button" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
        <span class="ae-logo" aria-hidden="true">◉</span> AutoEye
      </UiButton>
      <span class="ae-badge" :class="store.mode">{{ modeLabel }}</span>
      <span v-if="store.session" class="ae-conn" :class="store.connection" :title="`Events: ${store.connection}`">
        {{ store.connection === 'live' ? 'Connected' : store.connection === 'disconnected' ? 'Disconnected' : 'Connecting' }}
      </span>
    </header>
    <div v-show="!collapsed" class="ae-body">
      <p v-if="linkError" class="ae-alert" role="alert">{{ linkError }}</p>
      <p v-if="pending && !store.session" class="ae-note">Sign in to open the location AutoEye sent you.</p>
      <Login v-if="!store.session" />
      <template v-else>
        <nav v-if="store.page !== 'home'" class="ae-back">
          <UiButton type="button" class="ae-link" @click="store.go('home')">← Home</UiButton>
        </nav>
        <section v-if="store.params.photo" class="ae-recovery">
          <UiButton @click="store.go('home')">← Home</UiButton>
          <img :src="contentUrl(store.params.photo)" alt="Masked alert preview" />
        </section>
        <Home v-else-if="store.page === 'home'" />
        <component :is="current" v-else-if="current" />
      </template>
    </div>
  </aside>
</template>

<style>
#autoeye-root {
  --ae-bg: rgba(12, 16, 24, 0.92);
  --ae-fg: #e8edf5;
  --ae-muted: #9aa7b8;
  --ae-line: rgba(255, 255, 255, 0.12);
  --ae-blue: #3b82f6;
  --ae-amber: #f59e0b;
  --ae-green: #22c55e;
  --ae-red: #ef4444;
  font: 14px/1.45 system-ui, -apple-system, 'Segoe UI', sans-serif;
  color: var(--ae-fg);
}
.ae-panel {
  position: fixed;
  z-index: 2147483000;
  top: 12px;
  left: 12px;
  width: min(420px, calc(100vw - 24px));
  max-height: calc(100vh - 24px);
  display: flex;
  flex-direction: column;
  background: var(--ae-bg);
  border: 1px solid var(--ae-line);
  border-radius: 14px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.45);
  backdrop-filter: blur(10px);
  overflow: hidden;
}
.ae-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--ae-line);
}
.ae-grab {
  all: unset;
  cursor: pointer;
  font-weight: 700;
  font-size: 15px;
  display: flex;
  gap: 6px;
  align-items: center;
}
.ae-grab:focus-visible,
#autoeye-root button:focus-visible,
#autoeye-root input:focus-visible,
#autoeye-root select:focus-visible {
  outline: 2px solid var(--ae-blue);
  outline-offset: 2px;
}
.ae-logo { color: var(--ae-blue); }
.ae-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(245, 158, 11, 0.18);
  color: var(--ae-amber);
}
.ae-badge.live { background: rgba(34, 197, 94, 0.18); color: var(--ae-green); }
.ae-conn { margin-left: auto; font-size: 11px; color: var(--ae-muted); }
.ae-conn.live::before { content: '● '; color: var(--ae-green); }
.ae-conn.disconnected::before { content: '● '; color: var(--ae-red); }
.ae-body { overflow: auto; padding: 12px; }
.ae-back { margin-bottom: 8px; }
.ae-link { all: unset; cursor: pointer; color: var(--ae-blue); }
.ae-note, .ae-muted { color: var(--ae-muted); font-size: 13px; }
.ae-alert {
  background: rgba(239, 68, 68, 0.15);
  border: 1px solid rgba(239, 68, 68, 0.4);
  padding: 8px 10px;
  border-radius: 8px;
}
#autoeye-root h2 { font-size: 16px; margin: 4px 0 8px; }
#autoeye-root h3 { font-size: 14px; margin: 12px 0 6px; }
.ae-btn {
  appearance: none;
  border: 1px solid var(--ae-line);
  background: rgba(255, 255, 255, 0.06);
  color: var(--ae-fg);
  padding: 8px 12px;
  border-radius: 9px;
  cursor: pointer;
  font: inherit;
}
.ae-btn.primary { background: var(--ae-blue); border-color: var(--ae-blue); color: white; font-weight: 600; }
.ae-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.ae-card {
  border: 1px solid var(--ae-line);
  border-radius: 10px;
  padding: 10px;
  margin: 8px 0;
  background: rgba(255, 255, 255, 0.03);
}
.ae-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
#autoeye-root input[type='text'],
#autoeye-root input[type='password'],
#autoeye-root select {
  background: rgba(255, 255, 255, 0.06);
  color: var(--ae-fg);
  border: 1px solid var(--ae-line);
  border-radius: 8px;
  padding: 7px 9px;
  font: inherit;
}
#autoeye-root code { background: rgba(255, 255, 255, 0.08); padding: 1px 5px; border-radius: 5px; }
@media (max-width: 640px) {
  .ae-panel {
    top: auto;
    left: 0;
    right: 0;
    bottom: 0;
    width: auto;
    max-height: 62vh;
    border-radius: 16px 16px 0 0;
  }
  .ae-panel.collapsed { max-height: 52px; }
}
@media (prefers-reduced-motion: reduce) {
  #autoeye-root * { transition: none !important; animation: none !important; }
}
</style>
