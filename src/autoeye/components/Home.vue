<script setup>
import { computed, onMounted, ref } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';
import * as map from '../map.js';
import { VENUE } from '../demo.js';

const store = useAutoEye();
const paired = computed(() => store.pairingStatus?.state === 'verified');
const agents = computed(() => Object.entries(store.diagnostics?.agents || {}));
const online = computed(() => agents.value.filter(([, a]) => a.state === 'online').length);
const partners = ref([]);
const busyKey = ref(null);
const replies = ref({});
const partnerError = ref(null);

const cards = [
  { page: 'cameras', title: 'Live cameras', text: 'See public traffic cameras around you and their latest picture.' },
  { page: 'compare', title: 'Parking', text: 'Pick the lot where cameras can see your car.' },
  { page: 'parking', title: 'Parking Guard', text: 'Watch your parked car and get alerted in ASI:One.' },
  { page: 'recovery', title: 'Vehicle Recovery', text: 'Car stolen? Search nearby cameras for it.' },
];

async function loadPartners() {
  try {
    const res = await request('marketplace/agents');
    partners.value = res.agents || [];
    for (const c of res.recent_calls || []) {
      if (!replies.value[c.agent_key]) replies.value[c.agent_key] = c;
    }
  } catch {
    partners.value = store.diagnostics?.marketplace_agents || [];
  }
}

async function askPartner(agent) {
  busyKey.value = agent.key;
  partnerError.value = null;
  try {
    const context =
      agent.key === 'weather'
        ? { lat: VENUE.lat, lon: VENUE.lon, city: VENUE.city }
        : agent.key === 'transit'
          ? { address: `${VENUE.name}, ${VENUE.city}` }
          : { text: 'Driver phone 415-555-0192, email alex@example.com, saw silver SUV leaving Lot West.' };
    const res = await request('marketplace/ask', {
      method: 'POST',
      body: { agent_key: agent.key, context, wait_s: 18 },
      key: `mkt-home-${agent.key}-${Date.now()}`,
    });
    replies.value = { ...replies.value, [agent.key]: res.call };
  } catch (err) {
    partnerError.value = err.message || 'Partner agent request failed.';
  } finally {
    busyKey.value = null;
  }
}

onMounted(() => {
  store.refreshStatus();
  loadPartners();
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

    <details v-if="partners.length" class="ae-card" open>
      <summary>Marketplace partner agents · {{ partners.length }} connected (Fetch.ai A2A)</summary>
      <p v-if="partnerError" class="ae-alert" role="alert">{{ partnerError }}</p>
      <div v-for="p in partners" :key="p.key" class="ae-partner">
        <div class="ae-row" style="gap: 8px; align-items: center">
          <div style="flex: 1; min-width: 0">
            <strong>{{ p.name }}</strong>
            <div class="ae-muted">by @{{ p.creator }} · {{ p.price_credits ? `${p.price_credits} cr` : 'Free' }}</div>
          </div>
          <button class="ae-btn" type="button" :disabled="busyKey === p.key" @click="askPartner(p)">
            {{ busyKey === p.key ? 'Asking…' : 'Ask live' }}
          </button>
        </div>
        <p class="ae-muted" style="margin: 4px 0 0">{{ p.role_in_autoeye }}</p>
        <div v-if="replies[p.key]" class="ae-partner-reply">
          <span class="ae-muted">{{ replies[p.key].status }} · Fetch A2A</span>
          <pre v-if="replies[p.key].reply_text">{{ replies[p.key].reply_text }}</pre>
          <span v-else-if="replies[p.key].error" class="ae-muted">{{ replies[p.key].error }}</span>
        </div>
      </div>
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
.ae-partner { border-top: 1px solid rgba(255, 255, 255, 0.08); margin-top: 10px; padding-top: 10px; }
.ae-partner-reply { margin-top: 6px; padding: 8px; border-radius: 8px; background: rgba(255, 255, 255, 0.04); font-size: 12px; }
.ae-partner-reply pre { margin: 4px 0 0; white-space: pre-wrap; word-break: break-word; font-family: inherit; max-height: 150px; overflow: auto; }
</style>
