<script setup>
import { ref, onBeforeUnmount } from 'vue'
import { useAutoEye } from '../store.js'
import { request, contentUrl } from '../client.js'
import { save, useRefresh, when, collection, pin } from './helpers.js'
const store = useAutoEye(),
  item = ref(),
  reference = ref(),
  notice = ref(''),
  origin = ref()
const { refresh, error } = useRefresh(async (signal) => {
  const found = await request('/sightings/' + store.sightingId, { signal })
  const c = await request('/cases/' + found.case_id, { signal })
  const vehicle = await request('/vehicles/' + c.vehicle_id, { signal })
  return () => {
    item.value = found
    reference.value = vehicle.photo_ids[0]
    origin.value = c.origin
  }
})
const busy = ref(false)
async function decide(state) {
  busy.value = true
  try {
    await save('/sightings/' + item.value.id, { state, version: item.value.version }, 'PATCH')
    store.go('recovery', { caseId: item.value.case_id })
  } catch (e) {
    if (e.status === 409) await refresh()
    error.value = e.message
  } finally {
    busy.value = false
  }
}
let mounted = true
onBeforeUnmount(() => {
  mounted = false
  store.draw('sightings', collection([]))
})
function show(start, label, accuracy) {
  if (!mounted || !item.value?.point) return
  const end = item.value.point
  const rad = Math.PI / 180
  const a =
    Math.sin(((end.lat - start.lat) * rad) / 2) ** 2 +
    Math.cos(start.lat * rad) *
      Math.cos(end.lat * rad) *
      Math.sin(((end.lon - start.lon) * rad) / 2) ** 2
  notice.value =
    Math.round(12742000 * Math.asin(Math.sqrt(Math.min(a, 1)))) +
    ' m straight-line estimate from ' +
    label.toLowerCase()
  const features = [
    pin(start, 'start', { label, accuracy }),
    pin(end, item.value.id, { label: 'Observed here', observed_at: item.value.observed_at }),
  ]
  if (accuracy) {
    const ring = Array.from({ length: 49 }, (_, i) => [
      start.lon + (Math.sin((i * Math.PI) / 24) * accuracy) / (111320 * Math.cos(start.lat * rad)),
      start.lat + (Math.cos((i * Math.PI) / 24) * accuracy) / 111320,
    ])
    features.push({
      type: 'Feature',
      properties: { label: 'Location accuracy' },
      geometry: { type: 'Polygon', coordinates: [ring] },
    })
  }
  store.draw('sightings', collection(features))
  store.focus(end, { from: start, entityId: item.value.id, onArrive: () => {} })
}
function locate() {
  const fallback = () => {
    notice.value = 'Location unavailable. Choose a start pin or use the reported place.'
  }
  if (!navigator.geolocation) return fallback()
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => show({ lat: coords.latitude, lon: coords.longitude }, 'You', coords.accuracy),
    fallback,
    { timeout: 6000 },
  )
}
</script>
<template>
  <section class="ae-recovery">
    <button @click="store.go('recovery', { caseId: store.caseId })">← Recovery</button>
    <p v-if="error" role="alert">{{ error }} <button @click="refresh">Retry</button></p>
    <template v-if="item">
      <header>
        <span>{{ item.camera_id || item.source_kind }} · {{ item.state }}</span>
        <h2>Possible sighting</h2>
      </header>
      <div class="ae-photos">
        <figure>
          <img :src="contentUrl(reference)" alt="Original vehicle reference" />
          <figcaption>Reference</figcaption>
        </figure>
        <figure>
          <div style="position: relative">
            <img :src="contentUrl(item.frame_id)" alt="Observed frame" /><i
              v-if="item.bbox"
              :style="{
                position: 'absolute',
                border: '2px solid #62efc3',
                left: item.bbox[0] * 100 + '%',
                top: item.bbox[1] * 100 + '%',
                width: item.bbox[2] * 100 + '%',
                height: item.bbox[3] * 100 + '%',
              }"
            ></i>
          </div>
          <figcaption
            >Manual comparison region · +{{ (item.offset_ms / 1000).toFixed(2) }} s</figcaption
          >
        </figure>
      </div>
      <video v-if="item.clip_id" controls :src="contentUrl(item.clip_id)"></video>
      <div class="ae-block">
        <div class="ae-line">
          <strong v-if="item.known_weight >= 40">{{ item.score ?? '—' }}% similarity</strong
          ><strong v-else>Limited visual evidence</strong
          ><small>{{ item.known_weight }} / 100 known points</small>
        </div>
        <p v-for="key in ['matched', 'conflicts', 'unknown']" :key="key">
          <b>{{ key }}</b> · {{ item[key].join(', ') || 'None' }}
        </p>
        <small
          >{{ store.localWorkspace ? '' : 'Review in ASI:One.' }} Similarity compares visible
          details only. It cannot establish identity.</small
        >
      </div>
      <div class="ae-line" v-if="store.localWorkspace">
        <button :disabled="busy || item.state === 'accepted'" @click="decide('accepted')"
          >Accept sighting</button
        >
        <button :disabled="busy || item.state === 'dismissed'" @click="decide('dismissed')"
          >Dismiss sighting</button
        >
      </div>
      <small>{{ when(item.observed_at, item.time_basis) }} · {{ item.time_basis }}</small>
      <template v-if="item.point">
        <button class="ae-primary" @click="locate">Show from my location</button>
        <button v-if="store.point" @click="show(store.point, 'Selected pin')"
          >Use selected pin</button
        >
        <button @click="show(origin, 'Reported place')">Use reported place</button>
        <p role="status">{{ notice }}</p>
      </template>
      <p v-else>Location unavailable</p>
      <button
        type="button"
        @click="store.go('escalation', { create_source_type: 'sighting', create_source_id: item.id })"
      >
        Escalate clip to police
      </button>
    </template>
  </section>
</template>
