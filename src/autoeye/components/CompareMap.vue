<script setup>
import UiButton from '../../ui/kit/UiButton.vue';
import UiSelect from '../../ui/kit/UiSelect.js';
import UiCheckbox from '../../ui/kit/UiCheckbox.vue';
import { t } from '../../i18n/index.js';
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';
import * as map from '../map.js';

const store = useAutoEye();
const data = ref(null);
const error = ref(null);
const loading = ref(false);
const selected = ref(null);
const category = ref('both');
const days = ref(90);
const showHistory = ref(true);
let offPick = null;

const items = computed(() => data.value?.items || []);
const best = computed(() => items.value[0] || null);
const fixture = computed(() => items.value.some((i) => i.history?.source === 'fixture'));

function reports(item) {
  const h = item.history || {};
  if (category.value === 'theft') return h.theft;
  if (category.value === 'from_vehicle') return h.from_vehicle;
  return h.combined;
}

function reasons(item) {
  if (item.reasons?.length) return item.reasons;
  const out = [`${item.lot.visible} of ${item.lot.total} spaces visible to a camera (${item.lot.coverage_pct}%)`];
  out.push(`${item.recordable} space${item.recordable === 1 ? '' : 's'} can be recorded for evidence`);
  if (item.history) out.push(`${reports(item)} nearby reports in ${item.history.days} days within ${item.history.radius_m} m`);
  out.push(`${item.lot.distance_m} m from you`);
  return out;
}

function render() {
  const features = items.value.map((item, idx) => ({
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [item.lot.point.lon, item.lot.point.lat] },
    properties: {
      id: item.lot.id,
      label: `${idx === 0 ? '★ ' : ''}${item.lot.name} · ${item.lot.coverage_pct}% ${t('Visible')}`,
      color: idx === 0 ? '#22c55e' : '#f59e0b',
      size: selected.value === item.lot.id ? 18 : 13,
      radius_m: showHistory.value ? item.history?.radius_m : 0,
    },
  }));
  map.draw('comparison', { type: 'FeatureCollection', features });
}

async function load() {
  loading.value = true;
  error.value = null;
  try {
    const q = new URLSearchParams({ category: category.value, days: String(days.value) });
    if (store.point) {
      q.set('lat', store.point.lat);
      q.set('lon', store.point.lon);
    }
    data.value = await request(`parking/compare?${q}`);
    store.comparison = data.value;
    selected.value = best.value?.lot.id || null;
    render();
    if (best.value) map.overview(best.value.lot.point, 900);
  } catch (err) {
    error.value = err.status === 503 ? 'Parking comparison is not available yet.' : err.message;
  } finally {
    loading.value = false;
  }
}

function pick(item) {
  selected.value = item.lot.id;
  render();
  store.focus(item.lot.point, { height: 350 });
}

watch([category, days], load);
watch(showHistory, render);

onMounted(() => {
  load();
  offPick = store.onPick((e) => {
    const item = e.layer === 'comparison' && items.value.find((i) => i.lot.id === e.id);
    if (item) pick(item);
  });
});
onBeforeUnmount(() => {
  offPick?.();
  map.clear('comparison');
});
</script>

<template>
  <section>
    <h2>Compare parking</h2>
    <p v-if="fixture" class="ae-badge" style="display: inline-block">Demo data · not real reports</p>
    <div class="ae-row" style="margin: 8px 0">
      <UiSelect v-model="category" aria-label="Report type">
        <option value="both">All car crime</option>
        <option value="theft">Vehicle theft</option>
        <option value="from_vehicle">Theft from vehicle</option>
      </UiSelect>
      <UiSelect v-model.number="days" aria-label="Period">
        <option :value="90">90 days</option>
        <option :value="30">30 days</option>
      </UiSelect>
      <UiCheckbox class="ae-row" v-model="showHistory">Report radius</UiCheckbox>
    </div>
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
      <span>Shaded circle = report radius</span>
    </div>
    <p v-if="best" class="ae-muted">Report counts are context, not a prediction. Camera coverage is from the AutoEye camera map.</p>
    <UiButton v-if="best" class="ae-btn primary" type="button" @click="store.go('parking', { lot_id: selected })">Watch my car here</UiButton>
  </section>
</template>

<style scoped>
.ae-lot { cursor: pointer; }
.ae-lot.sel { border-color: #3b82f6; }
.ae-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; margin: 8px 0; text-align: center; }
.ae-stats b { display: block; font-size: 15px; }
.ae-stats span { font-size: 11px; color: #9aa7b8; }
.ae-reasons { margin: 0; padding-left: 16px; font-size: 12px; color: #c7d0dc; }
.ae-legend { display: flex; gap: 10px; flex-wrap: wrap; font-size: 12px; margin: 6px 0; }
.ae-legend i { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 3px; }
</style>
