<script setup>
import UiButton from '../../../ui/kit/UiButton.vue'
import UiSelect from '../../../ui/kit/UiSelect.js'
import { ref, computed, onMounted, onUnmounted } from 'vue'
import city from '../../../data/local_data/neighborhoods/san-francisco.json'
import { request } from './client.js'
import { useAutoEye } from './store.js'
import { when } from '../helpers.js'
const store = useAutoEye()
const chosen = ref(''),
  catalog = ref(),
  error = ref(''),
  camera = ref(),
  failed = ref(false),
  loading = ref(false),
  image = ref(''),
  modified = ref()
const rows = computed(() => catalog.value?.items || [])
const points = computed(() =>
  (store.layers.sightings?.features || []).filter((f) => f.geometry.type === 'Point'),
)
const areas = computed(() => store.layers.area?.features || [])
const x = (lon) => ((lon + 122.53) / 0.18) * 640
const y = (lat) => ((37.835 - lat) / 0.135) * 606
function outline(geometry) {
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  return polygons
    .map((p) =>
      p
        .map(
          (ring) =>
            'M' +
            ring.map(([lon, lat]) => x(lon).toFixed(1) + ',' + y(lat).toFixed(1)).join('L') +
            'Z',
        )
        .join(''),
    )
    .join('')
}
const regions = city.features.map((f) => ({ name: f.properties.name, d: outline(f.geometry) }))
let controller, timer
function choose(id) {
  controller?.abort()
  if (image.value) URL.revokeObjectURL(image.value)
  image.value = ''
  failed.value = false
  loading.value = false
  modified.value = null
  chosen.value = id
  camera.value = rows.value.find((r) => r.id === id)
}
async function load() {
  try {
    catalog.value = await request('/recovery/cameras')
    error.value = ''
    if (chosen.value && !rows.value.some((r) => r.id === chosen.value)) choose('')
  } catch (e) {
    error.value = e.message
  }
}
async function view() {
  choose(chosen.value)
  const current = new AbortController()
  controller = current
  loading.value = true
  try {
    const r = await fetch(
      '/ae/v1/recovery/cameras/' + encodeURIComponent(chosen.value) + '/preview',
      { cache: 'no-store', signal: current.signal },
    )
    if (!r.ok) throw Error()
    const data = await r.blob()
    if (!current.signal.aborted) {
      image.value = URL.createObjectURL(data)
      modified.value = r.headers.get('last-modified')
    }
  } catch (e) {
    if (!current.signal.aborted) failed.value = true
  } finally {
    if (!current.signal.aborted) loading.value = false
  }
}
function pick(e) {
  const svg = e.currentTarget
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse())
  if (p.x < 0 || p.x > 640 || p.y < 0 || p.y > 606) return
  store.point = {
    lon: +(-122.53 + (p.x * 0.18) / 640).toFixed(6),
    lat: +(37.835 - (p.y * 0.135) / 606).toFixed(6),
  }
}
onMounted(() => {
  load()
  timer = setInterval(load, 900000)
})
onUnmounted(() => {
  clearInterval(timer)
  choose('')
})
</script>
<template>
  <section class="ae-recovery map">
    <header><span>Caltrans · District 4</span><h2>San Francisco cameras</h2></header>
    <small v-if="catalog"
      >{{ rows.length }} cameras in view ·
      {{ catalog.stale ? 'Last available list' : 'List fetched' }}
      {{ when(catalog.fetched_at) }}</small
    >
    <p role="alert" v-if="error">{{ error }} <UiButton @click="load">Retry</UiButton></p>
    <svg viewBox="0 0 640 606" aria-label="Camera locations in San Francisco" @click="pick">
      <path
        v-for="r of regions"
        :key="r.name"
        :d="r.d"
        fill="#20394b"
        stroke="#3c5669"
        stroke-width=".9"
        fill-rule="evenodd"
      >
        <title>{{ r.name }}</title>
      </path>
      <path
        v-for="f in areas"
        :key="f.id"
        :d="outline(f.geometry)"
        fill="#7ca8ff22"
        stroke="#96baff"
        stroke-width="2"
        stroke-dasharray="6 5"
      />
      <text x="126" y="235">Richmond</text>
      <text x="109" y="356">Sunset</text>
      <text x="375" y="355">Mission</text>
      <circle
        v-for="r in rows"
        :key="r.id"
        :cx="x(r.lon)"
        :cy="y(r.lat)"
        :r="chosen === r.id ? 10 : 5.5"
        :fill="chosen === r.id ? 'white' : '#6de5c0'"
        stroke="#081b23"
        stroke-width="1.5"
        @click.stop="choose(r.id)"
      >
        <title>{{ r.name }}</title>
      </circle>
      <circle
        v-for="p in points"
        @click.stop="
          p.properties.sightingId &&
          store.go('review', { caseId: store.caseId, sightingId: p.properties.sightingId })
        "
        :key="p.id"
        :cx="x(p.geometry.coordinates[0])"
        :cy="y(p.geometry.coordinates[1])"
        r="7"
        fill="#ffbe64"
        stroke="#111f30"
      >
        <title>{{ p.properties.label || 'Possible sighting' }}</title>
      </circle>
      <circle
        v-if="store.point"
        :cx="x(store.point.lon)"
        :cy="y(store.point.lat)"
        r="8"
        fill="#e595ef"
        stroke="white"
        stroke-width="2"
      />
    </svg>
    <div class="legend"><span>Camera</span><span>Observation</span><span>Selected pin</span></div>
    <small v-if="store.point"
      >{{ store.point.lat }}, {{ store.point.lon }}
      <UiButton @click="store.point = null">Clear pin</UiButton></small
    >
    <label
      >Choose a camera<UiSelect :model-value="chosen" @change="choose($event.target.value)"
        ><option value="">Select a marker or location</option
        ><option v-for="r in rows" :key="r.id" :value="r.id">{{ r.name }}</option></UiSelect
      ></label
    >
    <template v-if="camera">
      <UiButton :disabled="loading" @click="view">{{
        loading ? 'Loading…' : image ? 'Refresh still' : 'View latest still'
      }}</UiButton>
      <UiButton v-if="image" @click="choose(chosen)">Hide</UiButton>
      <p v-if="failed" role="alert">The camera preview is unavailable.</p>
      <img v-if="image" :src="image" :alt="camera.name" />
      <small v-if="image">Provider update · {{ modified ? when(modified) : 'Time unknown' }}</small>
    </template>
    <small
      >Traffic camera previews are for context only. They are never saved as case evidence.</small
    >
    <small>Camera data courtesy of Caltrans · Boundaries by DataSF</small>
  </section>
</template>
<style scoped>
.map header {
  margin-top: 0;
}
.map svg {
  display: block;
  background: #102637;
  width: 100%;
  margin: 16px 0;
  border-radius: 12px;
  cursor: crosshair;
  max-height: 53vh;
}
.map text {
  fill: #9ebacf;
  font: 15px system-ui;
  pointer-events: none;
}
.map circle {
  cursor: pointer;
}
.map circle:hover {
  stroke: white;
  stroke-width: 3;
}
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  font-size: 13px;
}
.legend span:before {
  content: '';
  display: inline-block;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #6de5c0;
  margin-right: 6px;
}
.legend span:nth-child(2):before {
  background: #ffbe64;
}
.legend span:nth-child(3):before {
  background: #e595ef;
}
</style>
