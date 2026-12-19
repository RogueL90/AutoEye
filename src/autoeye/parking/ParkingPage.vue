<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import SpotPreview from './SpotPreview.vue';
import { cameraPreview, emptyCollection, key, useParkingHost } from './host.js';
import { formatDuration } from './geometry.js';
const props = defineProps({ host: Object, snapshotId: String, lotId: String });
const host = useParkingHost(props.host),
  store = host.store;
const comparison = ref(store.comparison || null),
  selected = ref(null),
  spot = ref(null),
  camera = ref(null),
  roi = ref([0.24, 0.31, 0.34, 0.39]);
const category = ref('both'),
  days = ref(90),
  sort = ref('recommended'),
  radius = ref(1000),
  loading = ref(false),
  error = ref(''),
  consent = ref(false),
  previewReady = ref(false);
const point = ref(store.point || { lat: 37.789, lon: -122.398 }),
  active = ref(null),
  changing = ref(false),
  history = ref(null);
const layers = ref({
  report_grid: true,
  coverage_grid: true,
  lots: true,
  spaces: true,
  cameras: true,
});
const current = ref(null);
let controller,
  timer,
  poll,
  ticks = 0,
  dispose = [],
  commandKey = null;
const item = computed(() =>
  comparison.value?.items.find((i) => i.lot.id === selected.value),
);
const space = computed(() =>
  item.value?.lot.spaces.find((s) => s.id === spot.value),
);
const eligible = computed(() => space.value?.recordable_ids || []);
const canArm = computed(
  () =>
    !active.value &&
    consent.value &&
    previewReady.value &&
    eligible.value.includes(camera.value) &&
    !changing.value,
);
const synthetic = computed(() => store.mode === 'replay');
const liveAlerts = computed(
  () =>
    store.pairingStatus?.state === 'verified' &&
    store.pairingStatus?.capabilities?.delayed_send === true,
);
function schedule() {
  clearTimeout(timer);
  timer = setTimeout(refresh, 250);
}
async function refresh() {
  controller?.abort();
  controller = new AbortController();
  const signal = controller.signal;
  loading.value = true;
  error.value = '';
  try {
    const query = new URLSearchParams({
      lat: point.value.lat,
      lon: point.value.lon,
      radius_m: radius.value,
      days: days.value,
      category: category.value,
      sort: sort.value,
    });
    const data = await host.request(`/parking/compare?${query}`, { signal });
    if (signal.aborted) return;
    comparison.value = data;
    store.comparison = data;
    if (!data.items.some((i) => i.lot.id === selected.value))
      choose(data.items[0]);
    const p = point.value,
      d = 0.012;
    const bbox =
      store.bounds?.join(',') ||
      [p.lon - d, p.lat - d, p.lon + d, p.lat + d].join(',');
    const grid = await host.request(
      `/parking/layers?${new URLSearchParams({ bbox, days: days.value, category: category.value })}`,
      { signal },
    );
    if (signal.aborted) return;
    current.value = grid;
    draw();
    history.value = await host.request('/parking/history/status', { signal });
  } catch (e) {
    if (e.name !== 'AbortError')
      error.value = e.message || 'Could not refresh parking data.';
  } finally {
    if (!signal.aborted) loading.value = false;
  }
}
function draw() {
  for (const id of Object.keys(layers.value)) {
    const data =
      layers.value[id] && current.value
        ? {
            ...current.value,
            features: current.value.features.filter(
              (f) => f.properties?.layer === id,
            ),
          }
        : emptyCollection();
    if (id === 'lots' && layers.value[id] && item.value?.history_circle)
      data.features.push({
        type: 'Feature',
        geometry: item.value.history_circle,
        properties: {
          layer: 'lots',
          kind: 'history_radius',
          radius_m: 250,
          lot_id: item.value.lot.id,
        },
      });
    store.draw?.(id, data);
  }
}
function choose(value) {
  if (!value) return;
  selected.value = value.lot.id;
  spot.value = null;
  camera.value = null;
  previewReady.value = false;
  consent.value = false;
  commandKey = null;
  store.focus?.(value.lot.point, { height: 700 });
  draw();
}
function selectSpace(s) {
  spot.value = s.id;
  camera.value = s.recordable_ids[0] || s.camera_ids[0] || null;
  consent.value = false;
  commandKey = null;
  selectCamera();
}
function selectCamera() {
  roi.value = [
    ...(space.value?.roi_by_camera[camera.value] || [0.24, 0.31, 0.34, 0.39]),
  ];
  previewReady.value = false;
  commandKey = null;
}
async function loadWatch() {
  if (!store.watchId) return;
  try {
    const result = await host.request(
      `/watches/${encodeURIComponent(store.watchId)}`,
    );
    active.value = ['ended', 'failed'].includes(result.state) ? null : result;
  } catch (e) {
    error.value = e.message;
  }
}
async function arm() {
  if (!canArm.value) return;
  changing.value = true;
  error.value = '';
  commandKey ||= key();
  try {
    const result = await host.request('/watches', {
      method: 'POST',
      key: commandKey,
      body: {
        lot_id: selected.value,
        space_id: spot.value,
        camera_id: camera.value,
        roi: roi.value,
        recording_ack: true,
      },
    });
    store.watchId = result.id;
    active.value = result;
    commandKey = null;
  } catch (e) {
    error.value = e.message;
  } finally {
    changing.value = false;
  }
}
async function stop() {
  changing.value = true;
  try {
    await host.request(`/watches/${active.value.id}/stop`, {
      method: 'POST',
      body: {},
      key: key(),
    });
    store.go('replay', { watchId: active.value.id });
  } catch (e) {
    error.value = e.message;
  } finally {
    changing.value = false;
  }
}
watch([category, days, sort, radius], schedule);
watch(layers, draw, { deep: true });
watch(
  () => store.point,
  (p) => {
    if (p) {
      point.value = { ...p };
      schedule();
    }
  },
  { deep: true },
);
onMounted(async () => {
  const saved = props.snapshotId || host.initialTarget?.snapshot_id;
  if (saved)
    try {
      const data = await host.request(
        `/parking/snapshots/${encodeURIComponent(saved)}`,
      );
      comparison.value = data;
      point.value = { lat: data.query.lat, lon: data.query.lon };
      choose(
        data.items.find(
          (i) => i.lot.id === (props.lotId || host.initialTarget?.lot_id),
        ) || data.items[0],
      );
      error.value = data.refresh_notice;
    } catch (e) {
      error.value = e.message;
    }
  refresh();
  loadWatch();
  poll = setInterval(() => {
    loadWatch();
    if (++ticks % 3 === 0) refresh();
  }, 5000);
  if (store.onPick)
    dispose.push(
      store.onPick((f) => {
        const id = f?.properties?.lot_id || f?.properties?.id;
        const value = comparison.value?.items.find((i) => i.lot.id === id);
        if (value) choose(value);
      }),
    );
  for (const name of ['watch.changed', 'watch.segment'])
    if (store.onEvent) dispose.push(store.onEvent(name, loadWatch));
  if (store.onEvent)
    dispose.push(
      store.onEvent('coverage.updated', schedule),
      store.onEvent('source.updated', schedule),
      store.onEvent('map.view', schedule),
    );
});
onBeforeUnmount(() => {
  controller?.abort();
  clearTimeout(timer);
  clearInterval(poll);
  dispose.forEach((fn) => fn?.());
});
</script>
<template>
  <section class="ae-parking">
    <header class="ae-heading"
      ><div
        ><span class="ae-eyebrow">AUTOEYE / PARKING INTELLIGENCE</span
        ><h1>A clearer view<br />of where you park.</h1></div
      ><span class="ae-badge">{{
        synthetic ? 'REPLAY · SYNTHETIC' : 'LIVE DATA'
      }}</span></header
    >
    <p class="ae-muted"
      >Compare camera visibility and reported incidents. Monitoring decisions
      and alerts stay in AutoEye on ASI:One.</p
    >
    <div v-if="active" class="ae-monitor"
      ><span class="ae-dot"></span
      ><div
        ><strong>{{ active.space_id }} · {{ active.state }}</strong
        ><small
          >{{ formatDuration(active.recorded_ms) }} recorded · frame
          {{
            active.frame_age_ms === null
              ? 'unavailable'
              : `${Math.round(active.frame_age_ms / 1000)}s old`
          }}
          · about {{ active.remaining_minutes }} min disk remaining</small
        ></div
      ><button :disabled="changing" @click="stop">Stop & review</button></div
    >
    <form class="ae-filters" @submit.prevent="refresh">
      <label
        >Destination latitude<input
          v-model.number="point.lat"
          type="number"
          step="any"
          min="-90"
          max="90"
          required
      /></label>
      <label
        >Destination longitude<input
          v-model.number="point.lon"
          type="number"
          step="any"
          min="-180"
          max="180"
          required
      /></label>
      <button :disabled="loading">Compare</button>
      <label
        >Window<select v-model.number="days"
          ><option :value="30">30 completed days</option
          ><option :value="90">90 completed days</option></select
        ></label
      >
      <label
        >Report type<select v-model="category"
          ><option value="both">Both incident types</option
          ><option value="theft">Vehicle theft</option
          ><option value="from_vehicle">Theft from vehicles</option></select
        ></label
      >
      <label
        >Order<select v-model="sort"
          ><option value="recommended">Compare</option
          ><option value="coverage">Camera coverage</option
          ><option value="reports">Fewer reports</option
          ><option value="distance">Distance</option></select
        ></label
      >
      <label
        >Search radius<select v-model.number="radius"
          ><option :value="500">500 m</option
          ><option :value="1000">1 km</option
          ><option :value="2500">2.5 km</option
          ><option :value="5000">5 km</option></select
        ></label
      >
    </form>
    <p v-if="error" role="status" class="ae-error"
      >{{ error }} <button @click="refresh">Retry</button></p
    >
    <p v-if="comparison" class="ae-dated"
      >{{ loading ? 'Refreshing · previous data shown' : 'Updated' }}
      {{ new Date(comparison.generated_at).toLocaleTimeString() }} ·
      {{ comparison.dataset_id || 'history unavailable' }}</p
    >
    <div class="ae-layout">
      <div class="ae-lots" aria-label="Parking comparison list">
        <button
          v-for="(value, index) in comparison?.items || []"
          :key="value.lot.id"
          class="ae-lot"
          :class="{ selected: selected === value.lot.id }"
          :aria-pressed="selected === value.lot.id"
          @click="choose(value)"
        >
          <span class="ae-lot-title"
            ><span>{{ value.lot.name }}</span
            ><small>{{ Math.round(value.lot.distance_m) }} m away</small></span
          >
          <span class="ae-coverage"
            ><b>{{
              value.lot.coverage_pct === null
                ? '—'
                : value.lot.coverage_pct + '%'
            }}</b
            ><span
              >camera visibility<br /><strong
                >{{ value.lot.visible }} of
                {{ value.lot.total ?? '?' }} spaces</strong
              ></span
            ></span
          >
          <span class="ae-meter"
            ><span
              :style="{ width: (value.lot.coverage_pct || 0) + '%' }"
            ></span
          ></span>
          <span class="ae-stats"
            ><span
              ><b>{{ value.recordable }}</b> recordable now</span
            ><span
              ><b>{{ value.history.combined ?? '—' }}</b> nearby reports</span
            ></span
          >
          <span class="ae-muted">{{
            value.history.status === 'unknown'
              ? 'History unavailable'
              : `${value.history.days} completed local days · 250 m radius · ${value.history.status}`
          }}</span>
          <span v-if="sort === 'recommended' && index === 0" class="ae-choice"
            >First in this comparison · review the tradeoffs</span
          >
        </button>
        <p v-if="comparison && !comparison.items.length"
          >No mapped lots in this radius. Try a nearby destination.</p
        >
      </div>
      <section v-if="item" class="ae-detail">
        <div class="ae-section-title"
          ><h2>{{ item.lot.name }}</h2
          ><span class="ae-muted">Select a mapped space</span></div
        >
        <div class="ae-spaces"
          ><button
            v-for="s in item.lot.spaces"
            :key="s.id"
            :aria-pressed="spot === s.id"
            :class="{
              chosen: spot === s.id,
              uncovered: !s.recordable_ids.length,
            }"
            @click="selectSpace(s)"
            >{{ s.id
            }}<small>{{
              s.recordable_ids.length
                ? 'Recordable'
                : s.camera_ids.length
                  ? 'Preview'
                  : 'No view'
            }}</small></button
          ></div
        >
        <template v-if="space">
          <label class="ae-camera-label"
            >Camera<select v-model="camera" @change="selectCamera"
              ><option v-for="id in space.camera_ids" :key="id" :value="id"
                >{{ id
                }}{{ !eligible.includes(id) ? ' · preview only' : '' }}</option
              ></select
            ></label
          >
          <SpotPreview
            v-if="camera"
            :key="camera"
            v-model="roi"
            :src="cameraPreview(host, camera)"
            :label="`${camera}, ${spot}`"
            @ready="previewReady = true"
            @error="previewReady = false"
          />
          <p v-else class="ae-muted">No verified camera view for this space.</p>
          <p v-if="!liveAlerts" class="ae-error"
            >Live alerts are unavailable until ASI:One delivery is verified.
            Recording and replay are available. Ask AutoEye for latest alerts in
            the paired ASI:One conversation.</p
          >
          <label class="ae-consent"
            ><input
              v-model="consent"
              type="checkbox"
              :disabled="!eligible.includes(camera)"
            />This is my vehicle and I authorize recording this camera
            view.</label
          >
          <button class="ae-primary" :disabled="!canArm" @click="arm">{{
            changing ? 'Starting…' : 'Start Parking Guard'
          }}</button>
          <p v-if="!eligible.includes(camera)" class="ae-muted"
            >Guard requires a fresh, permitted video camera with a verified
            view. Preview-only coverage cannot record.</p
          >
        </template>
        <details
          ><summary>How these lots compare</summary
          ><ul
            ><li v-for="reason in item.reasons" :key="reason">{{
              reason
            }}</li></ul
          ><p
            >Reports do not measure exposure, underreporting, or theft
            probability. Coverage does not establish that a space is safe or
            available.</p
          ></details
        >
      </section>
    </div>
    <footer class="ae-map-key"
      ><strong>Map layers</strong
      ><label v-for="(enabled, id) in layers" :key="id"
        ><input v-model="layers[id]" type="checkbox" />{{
          {
            report_grid: 'Reported incidents',
            coverage_grid: 'Camera coverage',
            lots: 'Lots',
            spaces: 'Spaces',
            cameras: 'Cameras',
          }[id]
        }}</label
      ><p
        >Blue: verified coverage · amber: aggregate reports · dashed: estimated
        view · unknown is not zero. Neighborhood cells are fixed 500 m squares;
        lot counts use a 250 m circle.</p
      ><small
        >{{ history?.source }} · imported
        {{ history?.as_of || 'not available' }} · {{ history?.status }}</small
      ></footer
    >
  </section>
</template>
<style src="./parking.css"></style>
