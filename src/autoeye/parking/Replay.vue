<script setup>
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from 'vue';
import { key, useParkingHost } from './host.js';
import { formatDuration, originalOffset, runAt } from './geometry.js';
const props = defineProps({ host: Object, watchId: String });
const host = useParkingHost(props.host),
  store = host.store;
const id = computed(() => props.watchId || store.watchId);
const timeline = ref(null),
  recording = ref(null),
  video = ref(null),
  offset = ref(0),
  speed = ref(1),
  run = ref(null),
  rendered = ref(null),
  loading = ref(false),
  error = ref(''),
  gap = ref(false);
let poll,
  unsubscribe = [],
  renderAbort;
const runs = computed(
  () =>
    rendered.value?.runs ||
    timeline.value?.segments.map((s) => ({ ...s, speed: 1 })) ||
    [],
);
const source = computed(() =>
  run.value ? host.contentUrl(run.value.media_id) : null,
);
const clock = computed(() =>
  timeline.value?.epoch
    ? new Date(Date.parse(timeline.value.epoch) + offset.value).toLocaleString(
        undefined,
        { timeZone: 'America/Los_Angeles', hour12: true },
      ) + ' Pacific'
    : 'Time unavailable',
);
async function reload() {
  if (!id.value) return;
  try {
    [recording.value, timeline.value] = await Promise.all([
      host.request(`/watches/${id.value}`),
      host.request(`/watches/${id.value}/timeline`),
    ]);
    if (!run.value && !gap.value) await seek(offset.value);
  } catch (e) {
    error.value = e.message;
  }
}
async function seek(ms) {
  offset.value = Number(ms);
  const selected = runAt(runs.value, offset.value);
  gap.value = !selected;
  if (!selected) {
    video.value?.pause();
    return;
  }
  const changed = run.value?.media_id !== selected.media_id;
  run.value = selected;
  await nextTick();
  if (!changed && video.value?.readyState >= 1) positionVideo();
}
function positionVideo() {
  if (video.value && run.value)
    video.value.currentTime =
      (offset.value - run.value.start_ms) / 1000 / (run.value.speed || 1);
}
function advance() {
  if (video.value && run.value)
    offset.value = originalOffset(run.value, video.value.currentTime);
}
async function ended() {
  if (!run.value) return;
  const next = runs.value.find((r) => r.start_ms >= run.value.end_ms);
  if (next) {
    if (next.start_ms > run.value.end_ms) {
      gap.value = true;
      offset.value = run.value.end_ms;
    } else {
      await seek(next.start_ms);
      video.value?.play().catch(() => {});
    }
  }
}
function nextAvailable() {
  const next = runs.value.find((r) => r.start_ms > offset.value);
  if (next) seek(next.start_ms);
}
async function changeSpeed(value) {
  const saved = offset.value;
  video.value?.pause();
  speed.value = Number(value);
  renderAbort?.abort();
  renderAbort = new AbortController();
  const signal = renderAbort.signal;
  if (speed.value === 1) {
    rendered.value = null;
    return seek(saved);
  }
  loading.value = true;
  error.value = '';
  try {
    let job = await host.request(`/watches/${id.value}/renditions`, {
      method: 'POST',
      body: {
        speed: speed.value,
        from_ms: 0,
        to_ms: timeline.value.through_ms,
      },
      key: key(),
      signal,
    });
    for (let attempt = 0; attempt < 120 && !signal.aborted; attempt++) {
      if (job.state === 'done') break;
      if (job.state === 'failed')
        throw new Error(job.error?.message || 'Replay render failed');
      await new Promise((resolve, reject) => {
        const timer = setTimeout(resolve, 500);
        signal.addEventListener(
          'abort',
          () => {
            clearTimeout(timer);
            reject(new DOMException('Cancelled', 'AbortError'));
          },
          { once: true },
        );
      });
      job = await host.request(`/jobs/${job.id}`, { signal });
    }
    if (signal.aborted) return;
    if (job.state !== 'done')
      throw new Error(
        'Replay is still processing. Retry to check the same cached render.',
      );
    rendered.value = job.result;
    await seek(saved);
  } catch (e) {
    if (e.name !== 'AbortError') error.value = e.message;
  } finally {
    if (!signal.aborted) loading.value = false;
  }
}
async function flag(event) {
  speed.value = 1;
  rendered.value = null;
  await seek(event.start_ms);
  video.value?.play().catch(() => {});
}
function escalateIncident(event) {
  store.go('escalation', { create_source_type: 'incident', create_source_id: event.id });
}
async function stop() {
  try {
    await host.request(`/watches/${id.value}/stop`, {
      method: 'POST',
      body: {},
      key: key(),
    });
    await reload();
  } catch (e) {
    error.value = e.message;
  }
}
watch(id, () => {
  run.value = null;
  rendered.value = null;
  offset.value = 0;
  reload();
});
onMounted(() => {
  reload();
  poll = setInterval(reload, 5000);
  for (const name of [
    'watch.changed',
    'watch.segment',
    'incident.created',
    'incident.updated',
  ])
    if (store.onEvent) unsubscribe.push(store.onEvent(name, reload));
});
onBeforeUnmount(() => {
  clearInterval(poll);
  renderAbort?.abort();
  unsubscribe.forEach((fn) => fn?.());
});
</script>
<template>
  <section class="ae-parking ae-replay">
    <header class="ae-heading"
      ><div
        ><span class="ae-eyebrow">AUTOEYE / PRIVATE RECORDING</span
        ><h1>The full session.<br />Every received second.</h1></div
      ><button @click="store.go('parking')">Back to parking</button></header
    >
    <div class="ae-replay-meta"
      ><strong>{{ recording?.space_id || 'Recording' }}</strong
      ><span>{{ recording?.state }}</span
      ><span>{{ formatDuration(recording?.recorded_ms) }} recorded</span
      ><span>{{ clock }}</span></div
    >
    <div class="ae-player">
      <video
        v-if="source"
        ref="video"
        :src="source"
        controls
        preload="metadata"
        playsinline
        @loadedmetadata="positionVideo"
        @timeupdate="advance"
        @ended="ended"
      ></video>
      <div v-if="gap" class="ae-gap"
        ><strong>No frames received</strong
        ><p
          >The recording has a gap at {{ formatDuration(offset) }}. This is
          separate from a vehicle departure.</p
        ><button @click="nextAvailable">Next available footage</button></div
      >
      <p v-else-if="!source">{{
        timeline?.through_ms
          ? 'Choose recorded footage.'
          : 'Waiting for the first completed video part…'
      }}</p>
    </div>
    <div class="ae-replay-controls"
      ><span
        >{{ formatDuration(offset) }} /
        {{ formatDuration(timeline?.through_ms) }}</span
      ><label
        >Playback<select
          :value="speed"
          :disabled="loading || !timeline?.through_ms"
          @change="changeSpeed($event.target.value)"
          ><option v-for="s in [1, 2, 4, 8, 16, 32]" :key="s" :value="s"
            >{{ s }}×</option
          ></select
        ></label
      ><button
        v-if="recording && !['ended', 'failed'].includes(recording.state)"
        @click="stop"
        >Stop recording</button
      ><span v-if="loading" role="status"
        >Preparing original-time-mapped replay…</span
      ></div
    >
    <input
      class="ae-scrubber"
      type="range"
      aria-label="Original recording offset in milliseconds"
      min="0"
      :max="Math.max(0, (timeline?.through_ms || 1) - 1)"
      step="40"
      :value="offset"
      @input="seek($event.target.value)"
    />
    <div class="ae-track" aria-label="Recording coverage"
      ><span
        v-for="part in timeline?.segments || []"
        :key="part.media_id"
        class="recorded"
        :style="{
          left: (100 * part.start_ms) / timeline.through_ms + '%',
          width:
            (100 * (part.end_ms - part.start_ms)) / timeline.through_ms + '%',
        }"
      ></span
      ><button
        v-for="event in timeline?.incidents || []"
        :key="event.id"
        :style="{ left: (100 * event.start_ms) / timeline.through_ms + '%' }"
        :title="`${event.kind} at ${formatDuration(event.start_ms)}`"
        :aria-label="`Review ${event.kind} at ${formatDuration(event.start_ms)}`"
        @click="flag(event)"
      ></button
    ></div>
    <div class="ae-markers"
      ><span v-for="event in timeline?.incidents || []" :key="event.id" class="ae-marker-group"
        ><button @click="flag(event)"
          >{{ formatDuration(event.start_ms) }} · {{ event.kind
          }}{{ event.state === 'dismissed' ? ' · dismissed' : '' }}</button
        ><button
          v-if="event.state !== 'dismissed'"
          type="button"
          class="ae-escalate-btn"
          @click="escalateIncident(event)"
          >Escalate to police</button
        ></span
      ></div
    >
    <p v-if="error" role="status" class="ae-error"
      >{{ error }} <button @click="reload">Retry</button></p
    >
    <p class="ae-muted"
      >Blue bars show archived footage; empty intervals contain no frames.
      Markers open original 1× footage. For “This was me” or “Start recovery,”
      return to the paired AutoEye conversation in ASI:One.</p
    >
    <p class="ae-muted"
      >Private archive expires
      {{
        recording?.expires_at
          ? new Date(recording.expires_at).toLocaleString()
          : 'at least 24 hours after recording stops'
      }}. Recording continues when this page closes.</p
    >
  </section>
</template>
<style src="./parking.css"></style>
<style scoped>
.ae-replay-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 15px;
  font-size: 11px;
  color: #b4c8dc;
  margin: 20px 0;
}
.ae-player {
  position: relative;
  min-height: 260px;
  aspect-ratio: 16/9;
  border: 1px solid #2b3c50;
  background: #040a11;
  border-radius: 14px;
  display: grid;
  place-items: center;
  overflow: hidden;
}
.ae-player video {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.ae-gap {
  position: absolute;
  inset: 0;
  background: #08121bea;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  text-align: center;
  padding: 30px;
  color: #d6c3a2;
}
.ae-gap p {
  font-size: 12px;
  max-width: 370px;
}
.ae-replay-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
  font-size: 11px;
  margin: 16px 0;
}
.ae-replay-controls label {
  display: flex;
  gap: 10px;
  align-items: center;
}
.ae-replay-controls select {
  margin: 0;
  min-width: 75px;
}
.ae-scrubber {
  width: 100%;
  accent-color: #7bc7ff;
}
.ae-track {
  height: 22px;
  position: relative;
  background: repeating-linear-gradient(
    45deg,
    #29323e,
    #29323e 3px,
    #13202f 3px,
    #13202f 6px
  );
  border-radius: 6px;
  margin: 12px 0;
}
.ae-track .recorded {
  position: absolute;
  top: 7px;
  bottom: 7px;
  background: #69b7ee;
}
.ae-track button {
  position: absolute;
  top: 0;
  transform: translateX(-50%);
  width: 9px;
  height: 22px;
  padding: 0;
  background: #e3b369;
  border: 0;
}
.ae-markers {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 18px 0;
}
.ae-marker-group {
  display: inline-flex;
  gap: 4px;
  align-items: center;
}
.ae-markers button {
  font-size: 10px;
  padding: 7px;
}
.ae-escalate-btn {
  border-color: rgba(239, 68, 68, 0.55);
  color: #fca5a5;
}
</style>
