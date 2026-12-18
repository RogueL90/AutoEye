<script setup>
import { ref, watch } from 'vue'
import { useAutoEye } from './store.js'
import { save } from '../helpers.js'

const store = useAutoEye()
const file = ref(),
  lat = ref(),
  lon = ref(),
  when = ref(''),
  consent = ref(false),
  error = ref(''),
  busy = ref(false)
watch(
  () => store.point,
  (point) => {
    if (point) {
      lat.value = point.lat
      lon.value = point.lon
    }
  },
  { immediate: true },
)
async function submit() {
  busy.value = true
  error.value = ''
  try {
    const data = new FormData()
    data.append('file', file.value)
    const refPhoto = await save('/media', data)
    const vehicle = await save('/vehicles', { photo_ids: [refPhoto.id], features: [] })
    const record = await save('/cases', {
      vehicle_id: vehicle.id,
      owner_ack: consent.value,
      last_seen_at: new Date(when.value).toISOString(),
      origin: { lat: lat.value, lon: lon.value },
    })
    store.point = null
    store.go('recovery', { caseId: record.id })
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <form class="ae-recovery" @submit.prevent="submit">
    <header><span>Private case</span><h2>Report a vehicle</h2></header>
    <p
      >Select a clear reference photo with the vehicle centered. Use the location and time you last
      saw it.</p
    >
    <label
      >Reference photo<input
        type="file"
        required
        accept="image/jpeg,image/png"
        @change="file = $event.target.files[0]"
    /></label>
    <label
      >Last seen (device time zone)<input type="datetime-local" v-model="when" required
    /></label>
    <small>Pick a location on the map or enter coordinates.</small>
    <label
      >Latitude<input type="number" step="any" min="-90" max="90" v-model.number="lat" required
    /></label>
    <label
      >Longitude<input type="number" step="any" min="-180" max="180" v-model.number="lon" required
    /></label>
    <label
      ><input type="checkbox" required v-model="consent" /> I confirm these details and have
      permission to use this photo.</label
    >
    <p v-if="error" role="alert">{{ error }}</p>
    <button class="ae-primary" :disabled="busy || !file || !consent">{{
      busy ? 'Saving…' : 'Create case'
    }}</button>
  </form>
</template>
