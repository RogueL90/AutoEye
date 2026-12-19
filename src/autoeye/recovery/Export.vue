<script setup>
import { ref } from 'vue'
import { useAutoEye } from '../store.js'
import { request, contentUrl } from '../client.js'
import { save, list, when, useRefresh } from './helpers.js'
const store = useAutoEye(),
  leads = ref([]),
  selected = ref([]),
  summary = ref(''),
  number = ref('')
const job = ref(),
  record = ref(),
  confirmed = ref(false),
  busy = ref(false),
  shieldBusy = ref(false),
  shieldResult = ref(null),
  message = ref('')
const { refresh, error } = useRefresh(async (signal) => {
  const all = await list('/cases/' + store.caseId + '/sightings?state=accepted', signal)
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
    job.value = task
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
function resetSelection() {
  record.value = null
  confirmed.value = false
  selected.value = []
}
async function scrubSummary() {
  if (!summary.value.trim()) return
  shieldBusy.value = true
  shieldResult.value = null
  try {
    const res = await request('/marketplace/ask', {
      method: 'POST',
      body: { agent_key: 'shield', context: { summary: summary.value }, wait_s: 18 },
      key: `mkt-shield-${Date.now()}`,
    })
    shieldResult.value = res.call
  } catch (e) {
    shieldResult.value = { status: 'failed', error: e.message }
  } finally {
    shieldBusy.value = false
  }
}
</script>
<template>
  <section class="ae-recovery">
    <button @click="store.go('recovery', { caseId: store.caseId })">← Recovery</button>
    <header>
      <span>Private export</span>
      <h2>Review evidence</h2>
    </header>
    <p v-if="error || message" role="alert">
      {{ error || message }} <button @click="refresh">Refresh</button>
    </p>
    <p v-if="job || ['redacting', 'building'].includes(record?.state)" role="status">
      Preparing evidence…
    </p>
    <template v-else-if="!record">
      <p v-if="!leads.length"
        >Accept a sighting {{ store.localWorkspace ? 'in the review screen' : 'in ASI:One' }} before
        preparing a packet.</p
      >
      <form v-else @submit.prevent="submit(false)">
        <label v-for="item in leads" :key="item.id" class="ae-lead">
          <input type="checkbox" v-model="selected" :value="item.id" />
          <img :src="contentUrl(item.frame_id)" alt="Reviewed frame" />
          <span
            >{{ item.camera_id || item.source_kind
            }}<small>{{ when(item.observed_at, item.time_basis) }}</small></span
          >
        </label>
        <label
          >Owner summary<textarea
            rows="3"
            v-model="summary"
            maxlength="1200"
            placeholder="Include only what you observed."
          ></textarea>
        </label>
        <div style="margin: 6px 0 10px">
          <button
            type="button"
            :disabled="shieldBusy || !summary.trim()"
            @click="scrubSummary"
          >
            {{ shieldBusy ? 'Checking PII with PromptShield…' : 'Check PII & safety with PromptShield (@clai74)' }}
          </button>
          <div v-if="shieldResult" style="margin-top: 6px; font-size: 12px; opacity: 0.9">
            <div>PromptShield (@clai74 · Fetch A2A) · {{ shieldResult.status }}</div>
            <pre v-if="shieldResult.reply_text" style="white-space: pre-wrap; margin: 4px 0 0">{{ shieldResult.reply_text }}</pre>
            <div v-else-if="shieldResult.error">{{ shieldResult.error }}</div>
          </div>
        </div>
        <label
          >Report number (optional)<input type="text" v-model="number" maxlength="180"
        /></label>
        <button class="ae-primary" :disabled="busy || !selected.length"
          >Prepare masked previews</button
        >
      </form>
    </template>
    <template v-else-if="record.state === 'review'">
      <p>Check every frame for people, plates and identifying details.</p>
      <figure v-for="(mid, i) in record.preview_ids" :key="mid">
        <img :src="contentUrl(mid)" :alt="'Masked frame ' + (i + 1)" />
        <figcaption>Masked frame {{ i + 1 }}</figcaption>
      </figure>
      <label
        ><input type="checkbox" v-model="confirmed" /> I checked all frames and approve this
        packet.</label
      >
      <button class="ae-primary" :disabled="!confirmed || busy" @click="submit(true)">
        Approve and build ZIP
      </button>
    </template>
    <template v-else-if="record.state === 'ready'">
      <strong>Packet ready</strong>
      <p>Includes the summary, timeline, file hashes and reviewed frames.</p>
      <a class="ae-primary" :href="contentUrl(record.archive_id) + '?download=1'" download
        >Download ZIP</a
      >
    </template>
    <p v-else role="alert">Download blocked. {{ record.reason }}</p>
    <button v-if="record && !job" @click="resetSelection"> Change selection </button>
    <p>Downloading does not file a police report.</p>
    <a
      href="https://www.sanfranciscopolice.org/get-service/police-reports"
      target="_blank"
      rel="noreferrer"
      >SFPD reporting instructions ↗</a
    >
  </section>
</template>
