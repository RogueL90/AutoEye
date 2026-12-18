<script setup>
import UiButton from '../../ui/kit/UiButton.vue'
import UiSelect from '../../ui/kit/UiSelect.js'
import UiCheckbox from '../../ui/kit/UiCheckbox.vue'
import { ref, onBeforeUnmount, watch } from 'vue'
import { useAutoEye } from '../store.js'
import { contentUrl } from '../client.js'
import { when, list, save, useRefresh, pin, collection } from './helpers.js'

const copyLink = (value) => navigator.clipboard.writeText(value)
const store = useAutoEye()
const sources = ref([])
const cases = ref([]),
  current = ref(),
  leads = ref([]),
  invite = ref(),
  busy = ref(false),
  message = ref('')
const picked = ref(null),
  consent = ref(false),
  file = ref(),
  observed = ref(''),
  attachment = ref()
const { refresh, error } = useRefresh(async (signal) => {
  const all = await list('/cases', signal)
  const currentCase = all.find((c) => c.id === store.caseId) || (store.caseId ? null : all[0])
  const items = currentCase
    ? await list('/cases/' + currentCase.id + '/sightings?sort=score', signal)
    : []
  const files = currentCase ? await list('/cases/' + currentCase.id + '/sources', signal) : []
  return () => {
    if (currentCase && !store.caseId) store.caseId = currentCase.id
    sources.value = files
    cases.value = all
    current.value = currentCase
    leads.value = items
    store.draw(
      'sightings',
      collection(
        items
          .filter((i) => i.point && i.state !== 'dismissed')
          .map((i) => pin(i.point, i.id, { sightingId: i.id, observed_at: i.observed_at })),
      ),
    )
    store.draw(
      'area',
      collection(
        currentCase?.area?.geometry
          ? [{ type: 'Feature', geometry: currentCase.area.geometry, properties: {} }]
          : [],
      ),
    )
  }
})
watch(
  () => current.value?.id,
  () => {
    invite.value = null
    message.value = ''
    picked.value = null
    consent.value = false
    file.value = null
    observed.value = ''
  },
)
const offPick = store.onPick?.(({ layer, id, point }) => {
  if (point) store.point = point
  if (layer === 'sightings' && leads.value.some((s) => s.id === id)) {
    store.go('review', { caseId: current.value.id, sightingId: id })
  }
})
onBeforeUnmount(() => {
  offPick?.()
  store.draw('area', collection([]))
  store.draw('sightings', collection([]))
})
async function act(fn) {
  busy.value = true
  message.value = ''
  try {
    await fn()
  } catch (e) {
    message.value = e.message
  } finally {
    busy.value = false
  }
}
async function renew() {
  await save(
    '/cases/' + current.value.id,
    { version: current.value.version, state: 'searching' },
    'PATCH',
  )
  await refresh()
}
async function share() {
  const id = current.value.id
  const result = await save('/cases/' + id + '/invites', { ttl_minutes: 60 })
  if (current.value?.id === id) invite.value = result
}
async function revoke() {
  await save('/invites/' + invite.value.id, undefined, 'DELETE')
  invite.value = null
}
async function upload() {
  const data = new FormData()
  data.append('file', file.value)
  data.append(
    'meta',
    JSON.stringify({
      consent: consent.value,
      point: picked.value,
      observed_at: observed.value ? new Date(observed.value).toISOString() : null,
    }),
  )
  await save('/cases/' + current.value.id + '/uploads', data)
  file.value = null
  consent.value = false
  attachment.value.value = ''
  message.value = 'Footage received for analysis.'
  await refresh()
}
async function draftInput(event) {
  const body = new FormData()
  body.append('file', event.target.files[0])
  const photo = await save('/media', body)
  const updated = await save('/drafts/' + store.draftId + '/input', {
    version: store.draftVersion,
    photo_id: photo.id,
  })
  store.draftVersion = updated.version
  message.value = 'Photo saved. Confirm the updated draft in ASI:One.'
}
</script>

<template>
  <section class="ae-recovery" aria-label="Vehicle recovery">
    <header>
      <span
        >AutoEye &nbsp; / &nbsp;
        {{ store.mode === 'replay' ? 'Synthetic replay' : 'Private workspace' }}</span
      >
      <h2>Vehicle recovery</h2>
    </header>
    <div class="ae-line" v-if="!store.localWorkspace">
      <UiButton v-if="current" @click="store.go('create')">+ New case</UiButton>
      <a href="/ae/v1/recovery/ui/" target="_blank" rel="noreferrer">Open camera workspace ↗</a>
    </div>
    <p v-if="error" role="alert">{{ error }} <UiButton @click="refresh">Retry</UiButton></p>
    <div v-if="store.draftId" class="ae-block">
      <label
        >Add a private reference photo<input
          type="file"
          accept="image/png,image/jpeg"
          @change="act(() => draftInput($event))"
      /></label>
      <UiButton
        v-if="store.point"
        @click="
          act(async () => {
            const updated = await save('/drafts/' + store.draftId + '/input', {
              point: store.point,
              version: store.draftVersion,
            })
            store.draftVersion = updated.version
            message = 'Pin saved. Review in ASI:One.'
          })
        "
      >
        Use selected map pin
      </UiButton>
    </div>
    <label v-if="cases.length > 1"
      >Case
      <UiSelect
        :model-value="current?.id"
        @change="store.go('recovery', { caseId: $event.target.value })"
      >
        <option v-for="entry in cases" :key="entry.id" :value="entry.id">
          {{ when(entry.last_seen_at) }} · {{ entry.state }}
        </option>
      </UiSelect>
    </label>
    <div v-if="!current && !error" class="ae-block">
      <strong>No cases yet</strong>
      <p
        >Create a case with a reference photo and the last reported location. Then add a photo or
        clip to compare.</p
      >
      <UiButton class="ae-primary" @click="store.go('create')">Create your first case</UiButton>
    </div>
    <template v-if="current">
      <div class="ae-block">
        <div class="ae-line">
          <strong>{{ current.state }}</strong><small>{{ current.source_count }} sources</small>
        </div>
        <small v-if="store.localWorkspace"
          >Upload search only · No automatic camera monitoring</small
        >
        <p>Last reported · {{ when(current.last_seen_at) }}</p>
        <small
          >Coverage starts
          {{
            current.available_from
              ? when(current.available_from)
              : 'when timed footage is available'
          }}</small
        >
      </div>
      <details v-if="sources.length" class="ae-block">
        <summary>Private sources · {{ sources.length }}</summary>
        <div v-for="source in sources" :key="source.id">
          <a :href="contentUrl(source.media_id)" target="_blank" rel="noreferrer"
            >{{ source.camera_id || source.kind }} ·
            {{ when(source.observed_at, source.time_basis) }}</a
          >
          <small>{{ source.state }} {{ source.reason }}</small>
        </div>
      </details>
      <h3>Possible sightings · {{ leads.length }}</h3>
      <p v-if="!leads.length">No possible sightings yet.</p>
      <UiButton
        v-for="item in leads"
        :key="item.id"
        class="ae-lead"
        @click="store.go('review', { caseId: current.id, sightingId: item.id })"
      >
        <img v-if="item.preview_id" :src="contentUrl(item.preview_id)" alt="Masked preview" />
        <img v-else-if="!item.alert" :src="contentUrl(item.crop_id || item.frame_id)" alt="" />
        <span
          ><small v-if="item.alert" role="status">Possible sighting alert</small
          ><b v-if="item.known_weight >= 40"
            >{{ item.score ?? '—' }}% similarity · {{ item.known_weight }} / 100 known</b
          ><b v-else>Limited visual evidence · Review required</b
          ><small>{{ when(item.observed_at, item.time_basis) }}</small>
          <small
            >{{ item.point ? item.camera_id || item.source_kind : 'Location unavailable' }} ·
            {{ item.state }}</small
          ></span
        >
      </UiButton>
      <div
        v-if="current.state === 'searching' && Date.parse(current.search_until) <= Date.now()"
        class="ae-block"
      >
        <p>Upload window expired.</p>
        <UiButton :disabled="busy" @click="act(renew)">Reopen uploads</UiButton>
      </div>
      <template v-else-if="current.state === 'searching'">
        <details class="ae-block">
          <summary>Request community footage</summary>
          <p
            >Share a private, upload-only link. The link works while this search is active, for up
            to one hour.</p
          >
          <UiButton v-if="!invite" :disabled="busy" @click="act(share)">Create QR code</UiButton>
          <template v-else>
            <p
              v-if="
                invite.url.startsWith('http://127.0.0.1') ||
                invite.url.startsWith('http://localhost')
              "
              >This link works only on this computer.</p
            >
            <img class="ae-qr" :src="invite.qr" alt="Scan to contribute footage" />
            <small>Expires {{ when(invite.expires_at) }}</small>
            <div class="ae-line">
              <UiButton
                @click="
                  act(async () => {
                    await copyLink(invite.url)
                    message = 'Link copied.'
                  })
                "
              >
                Copy link
              </UiButton>
              <UiButton :disabled="busy" @click="act(revoke)">Revoke link</UiButton>
            </div>
          </template>
        </details>
        <details class="ae-block">
          <summary>Add private footage</summary>
          <form @submit.prevent="act(upload)">
            <input
              ref="attachment"
              aria-label="Footage"
              type="file"
              required
              accept="image/jpeg,image/png,video/mp4,video/quicktime,video/webm"
              @change="file = $event.target.files[0]"
            />
            <label
              >Recording time (device timezone, optional)<input
                v-model="observed"
                type="datetime-local"
            /></label>
            <UiButton
              v-if="store.point"
              type="button"
              @click="picked = picked ? null : { lat: store.point.lat, lon: store.point.lon }"
            >
              {{ picked ? 'Remove pin' : 'Attach selected map pin' }}
            </UiButton>
            <UiCheckbox v-model="consent" :input-attrs="{ required: true }"
              >I have permission to share this file.</UiCheckbox
            >
            <UiButton type="submit" :disabled="busy || !consent || !file">Upload</UiButton>
          </form>
        </details>
      </template>
      <UiButton class="ae-primary" @click="store.go('export', { caseId: current.id })">
        Review evidence
      </UiButton>
    </template>
    <p role="status">{{ message }}</p>
  </section>
</template>
