<script setup>
import UiButton from '../../ui/kit/UiButton.vue'
import UiCheckbox from '../../ui/kit/UiCheckbox.vue'
import { ref } from 'vue'
import { useAutoEye } from '../store.js'
import { request, contentUrl } from '../client.js'
import { save, list, when, useRefresh } from './helpers.js'
const store = useAutoEye(),
  leads = ref([]),
  packets = ref([]),
  selected = ref([]),
  summary = ref(''),
  number = ref('')
const job = ref(),
  record = ref(),
  confirmed = ref(false),
  busy = ref(false),
  message = ref('')
const { refresh, error } = useRefresh(async (signal) => {
  const base = '/cases/' + store.caseId
  const [all, history] = await Promise.all([
    list(base + '/sightings?state=accepted', signal),
    list(base + '/exports', signal),
  ])
  let current = record.value,
    task = job.value
  if (task) {
    const state = await request('/jobs/' + task, { signal })
    if (['failed', 'cancelled'].includes(state.state))
      return () => {
        job.value = null
        message.value = 'Preparation failed. Refresh and review the selection.'
      }
    if (state.result?.export_id) {
      current = { id: state.result.export_id }
      task = null
    }
  }
  if (current?.id) current = await request('/exports/' + current.id, { signal })
  return () => {
    leads.value = all
    packets.value = history
    job.value = task
    if (current?.version !== record.value?.version) confirmed.value = false
    record.value = current
  }
})
async function submit(approve) {
  busy.value = true
  message.value = ''
  try {
    const result = approve
      ? await save('/exports/' + record.value.id + '/approve', {
          reviewed: true,
          version: record.value.version,
        })
      : await save('/cases/' + store.caseId + '/exports', {
          sighting_ids: selected.value,
          incident_ids: [],
          summary: summary.value,
          report_number: number.value || null,
        })
    job.value = result.id
    await refresh()
  } catch (e) {
    message.value = e.message
    if (e.status === 409) await refresh()
  } finally {
    busy.value = false
  }
}
function selectLead(id, checked) {
  selected.value = selected.value.filter((value) => value !== id)
  if (checked) selected.value.push(id)
}
function reopen(id) {
  confirmed.value = false
  message.value = ''
  record.value = { id, state: 'loading' }
  refresh()
}
function resetSelection() {
  record.value = null
  confirmed.value = false
  selected.value = []
}
</script>
<template>
  <section class="ae-recovery">
    <UiButton @click="store.go('recovery', { caseId: store.caseId })">← Recovery</UiButton>
    <header>
      <span>Private export</span>
      <h2>Review evidence</h2>
    </header>
    <p v-if="error || message" role="alert">
      {{ error || message }} <UiButton @click="refresh">Refresh</UiButton>
    </p>
    <p v-if="job || ['loading', 'redacting', 'building'].includes(record?.state)" role="status">
      Preparing evidence…
    </p>
    <template v-else-if="!record">
      <section v-if="packets.length">
        <h3>Previous packets</h3>
        <UiButton v-for="item in packets" :key="item.id" :disabled="busy" @click="reopen(item.id)">
          Open packet · {{ item.state }} · {{ when(item.created_at) }}
        </UiButton>
      </section>
      <p v-if="!leads.length"
        >Accept a sighting {{ store.localWorkspace ? 'in the review screen' : 'in ASI:One' }} before
        preparing a packet.</p
      >
      <form v-else @submit.prevent="submit(false)">
        <UiCheckbox
          v-for="item in leads"
          :key="item.id"
          class="ae-lead"
          :model-value="selected.includes(item.id)"
          @update:model-value="(checked) => selectLead(item.id, checked)"
        >
          <img :src="contentUrl(item.frame_id)" alt="Reviewed frame" />
          <span
            >{{ item.camera_id || item.source_kind
            }}<small>{{ when(item.observed_at, item.time_basis) }}</small></span
          >
        </UiCheckbox>
        <label
          >Owner summary<textarea
            rows="3"
            v-model="summary"
            maxlength="1200"
            placeholder="Include only what you observed."
          ></textarea>
        </label>
        <label
          >Report number (optional)<input type="text" v-model="number" maxlength="180"
        /></label>
        <UiButton class="ae-primary" type="submit" :disabled="busy || !selected.length"
          >Prepare masked previews</UiButton
        >
      </form>
    </template>
    <template v-else-if="record.state === 'review'">
      <p>Check every frame for people, plates and identifying details.</p>
      <figure v-for="(mid, i) in record.preview_ids" :key="mid">
        <img :src="contentUrl(mid)" :alt="'Masked frame ' + (i + 1)" />
        <figcaption>Masked frame {{ i + 1 }}</figcaption>
      </figure>
      <UiCheckbox v-model="confirmed">I checked all frames and approve this packet.</UiCheckbox>
      <UiButton class="ae-primary" :disabled="!confirmed || busy" @click="submit(true)">
        Approve and build ZIP
      </UiButton>
    </template>
    <template v-else-if="record.state === 'ready'">
      <strong>Packet ready</strong>
      <p>Includes the summary, timeline, file hashes and reviewed frames.</p>
      <a class="ae-primary" :href="contentUrl(record.archive_id) + '?download=1'" download
        >Download ZIP</a
      >
    </template>
    <p v-else role="alert">Download blocked. {{ record.reason }}</p>
    <UiButton v-if="record && !job" @click="resetSelection"> Change selection </UiButton>
    <p>Downloading does not file a police report.</p>
    <a
      href="https://www.sanfranciscopolice.org/get-service/police-reports"
      target="_blank"
      rel="noreferrer"
      >SFPD reporting instructions ↗</a
    >
  </section>
</template>
