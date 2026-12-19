<script setup>
import { computed, onMounted } from 'vue';
import { useAutoEye } from '../store.js';
import * as map from '../map.js';
import { VENUE } from '../demo.js';

const store = useAutoEye();
const paired = computed(() => store.pairingStatus?.state === 'verified');
const agents = computed(() => Object.entries(store.diagnostics?.agents || {}));
const online = computed(() => agents.value.filter(([, a]) => a.state === 'online').length);

const cards = [
  { page: 'cameras', title: 'Live cameras', text: 'See public traffic cameras around you and their latest picture.' },
  { page: 'compare', title: 'Parking', text: 'Pick the lot where cameras can see your car.' },
  { page: 'parking', title: 'Parking Guard', text: 'Watch your parked car and get alerted in ASI:One.' },
  { page: 'recovery', title: 'Vehicle Recovery', text: 'Car stolen? Search nearby cameras for it.' },
];

onMounted(() => {
  store.refreshStatus();
  map.overview(VENUE, 2600);
});
</script>

<template>
  <section>
    <p class="ae-muted">Keep your car where cameras can see it, and find it fast if it goes missing.</p>
    <div class="ae-grid">
      <button v-for="c in cards" :key="c.page" type="button" class="ae-tile" @click="store.go(c.page)">
        <strong>{{ c.title }}</strong>
        <span>{{ c.text }}</span>
      </button>
    </div>

    <div class="ae-card">
      <div class="ae-row">
        <div style="flex: 1">
          <strong>ASI:One alerts</strong>
          <div class="ae-muted">{{ paired ? 'Paired: alerts go to your AutoEye chat.' : 'Not paired yet.' }}</div>
        </div>
        <button class="ae-btn" :class="{ primary: !paired }" type="button" @click="store.go('pairing')">{{ paired ? 'Manage' : 'Pair' }}</button>
      </div>
    </div>

    <details class="ae-card">
      <summary>Agents · {{ online }}/{{ agents.length }} online</summary>
      <ul class="ae-agents">
        <li v-for="[role, a] in agents" :key="role">
          <span :class="['dot', a.state]" aria-hidden="true"></span>{{ role }}
        </li>
      </ul>
    </details>
  </section>
</template>

<style scoped>
.ae-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 12px 0; }
.ae-tile {
  all: unset; cursor: pointer; display: flex; flex-direction: column; gap: 4px;
  padding: 12px; border-radius: 12px; background: #111a28; border: 1px solid rgba(255, 255, 255, 0.09);
}
.ae-tile:hover { border-color: #3b82f6; }
.ae-tile:focus-visible { outline: 2px solid #3b82f6; }
.ae-tile strong { font-size: 14px; }
.ae-tile span { font-size: 12px; color: #9aa7b8; }
.ae-agents { list-style: none; padding: 0; margin: 8px 0 0; columns: 2; }
.ae-agents li { display: flex; gap: 6px; align-items: center; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #6b7280; }
.dot.online { background: #22c55e; }
.dot.stale { background: #f59e0b; }
summary { cursor: pointer; }
</style>
