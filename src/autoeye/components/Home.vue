<script setup>
import UiButton from '../../ui/kit/UiButton.vue';
import { computed, onMounted } from 'vue';
import { useAutoEye } from '../store.js';
import * as map from '../map.js';

const store = useAutoEye();
const pairingLabel = computed(() => {
  const s = store.pairingStatus?.state;
  if (s === 'verified') return 'ASI:One paired';
  if (s === 'pending' || s === 'claimed') return 'ASI:One pairing in progress';
  return 'ASI:One not paired';
});
const agents = computed(() => Object.entries(store.diagnostics?.agents || {}));

onMounted(() => {
  store.refreshStatus();
  map.overview({ lat: 37.7896, lon: -122.397 });
});
</script>

<template>
  <section>
    <h2>What do you need?</h2>
    <div class="ae-actions">
      <UiButton class="ae-btn primary ae-big" type="button" @click="store.go('parking')">
        <strong>Parking Guard</strong>
        <span>Watch a parked car and get alerted in ASI:One</span>
      </UiButton>
      <UiButton class="ae-btn primary ae-big recovery" type="button" @click="store.go('recovery')">
        <strong>Vehicle Recovery</strong>
        <span>Report a stolen car and search nearby cameras</span>
      </UiButton>
    </div>
    <div class="ae-row" style="margin-top: 10px">
      <UiButton class="ae-btn" type="button" @click="store.go('compare')">Compare parking</UiButton>
      <UiButton class="ae-btn" type="button" @click="store.go('location')">Where is it?</UiButton>
    </div>

    <div class="ae-card">
      <div class="ae-row">
        <strong style="flex: 1">{{ pairingLabel }}</strong>
        <UiButton class="ae-btn" type="button" @click="store.go('pairing')">
          {{ store.pairingStatus?.state === 'verified' ? 'Manage' : 'Pair' }}
        </UiButton>
      </div>
    </div>

    <details class="ae-card">
      <summary>System status</summary>
      <ul class="ae-agents">
        <li v-for="[role, a] in agents" :key="role">
          <span :class="['dot', a.state]" aria-hidden="true"></span>{{ role }}
          <span class="ae-muted">{{ a.state }}</span>
        </li>
      </ul>
      <p class="ae-muted" v-if="store.diagnostics">Mode: {{ store.diagnostics.mode }}</p>
      <UiButton class="ae-btn" type="button" @click="store.signOut()">Sign out</UiButton>
    </details>
  </section>
</template>

<style scoped>
.ae-actions { display: grid; gap: 8px; }
.ae-big { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; text-align: left; padding: 12px; }
.ae-big span { font-weight: 400; font-size: 12px; opacity: 0.9; }
.ae-big.recovery { background: #b45309; border-color: #b45309; }
.ae-agents { list-style: none; padding: 0; margin: 8px 0; columns: 2; }
.ae-agents li { display: flex; gap: 6px; align-items: center; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #6b7280; }
.dot.online { background: #22c55e; }
.dot.stale { background: #f59e0b; }
summary { cursor: pointer; }
</style>
