<script setup>
// Police Escalation: review detected break-in / theft / sighting clips, verify
// details and bystander privacy blur, build a tamper-evident ZIP evidence packet
// (PDF report + JSON manifest + CSV timeline + clip/stills), copy a report brief,
// open the local police reporting portal, and record the official report number.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';
import * as map from '../map.js';

const store = useAutoEye();
const escalations = ref([]);
const watches = ref([]);
const current = ref(null);
const busy = ref(false);
const error = ref(null);
const notice = ref(null);
const copied = ref(false);

// Editable draft form fields
const form = ref({
  incident_kind: 'break_in',
  vehicle_label: '',
  vehicle_details: '',
  plate: '',
  owner_statement: '',
  privacy_blur_background: true,
});
const reviewed = ref(false);
const simAck = ref(false);
const reportNumber = ref('');

let offEvent = null;

const INCIDENT_OPTIONS = [
  { value: 'break_in', label: 'Break-in / Forced entry' },
  { value: 'vehicle_theft', label: 'Vehicle theft / Unauthorized movement' },
  { value: 'attempted_break_in', label: 'Attempted break-in / Tampering' },
  { value: 'vandalism', label: 'Vandalism / Vehicle damage' },
  { value: 'suspicious_activity', label: 'Suspicious activity / Sighting' },
];

const FLAG_TEXT = {
  person_at_car: 'Person at vehicle',
  door_open: 'Door open',
  window_broken: 'Window broken',
  car_gone: 'Vehicle gone',
};

const STATE_BADGE = {
  draft: { text: 'Draft · review required', cls: 'warn' },
  ready: { text: 'Packet ready', cls: 'ok' },
  submitted: { text: 'Report logged', cls: 'done' },
  withdrawn: { text: 'Withdrawn', cls: 'off' },
};

const dirty = computed(() => {
  const c = current.value;
  if (!c) return false;
  return (
    form.value.incident_kind !== c.incident_kind ||
    (form.value.vehicle_label || '') !== (c.vehicle_label || '') ||
    (form.value.vehicle_details || '') !== (c.vehicle_details || '') ||
    (form.value.plate || '') !== (c.plate || '') ||
    (form.value.owner_statement || '') !== (c.owner_statement || '') ||
    Boolean(form.value.privacy_blur_background) !== Boolean(c.privacy_blur_background)
  );
});

const beforeSlot = computed(() => {
  const m = current.value?.media;
  if (!m) return null;
  if (form.value.privacy_blur_background && m.before_masked) return 'before_masked';
  return m.before ? 'before' : null;
});

const incidentSlot = computed(() => {
  const m = current.value?.media;
  if (!m) return null;
  if (form.value.privacy_blur_background && m.incident_masked) return 'incident_masked';
  return m.incident ? 'incident' : null;
});

const mediaUrl = (escId, slot) => `/ae/v1/escalations/${encodeURIComponent(escId)}/media/${slot}`;
const packetUrl = (escId) => `/ae/v1/escalations/${encodeURIComponent(escId)}/packet`;

const formatBytes = (n) => {
  if (!n && n !== 0) return '';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
};

const formatWhen = (ts, tz) => {
  if (!ts) return 'Time unknown';
  try {
    return new Date(ts).toLocaleString(undefined, { timeZone: tz || undefined, dateStyle: 'medium', timeStyle: 'short' });
  } catch {
    return new Date(ts).toLocaleString();
  }
};

function syncForm(esc) {
  if (!esc) return;
  form.value = {
    incident_kind: esc.incident_kind || 'break_in',
    vehicle_label: esc.vehicle_label || '',
    vehicle_details: esc.vehicle_details || '',
    plate: esc.plate || '',
    owner_statement: esc.owner_statement || '',
    privacy_blur_background: esc.privacy_blur_background !== false,
  };
  reportNumber.value = esc.police_report_number || '';
  reviewed.value = false;
  simAck.value = false;
}

function drawPin(esc) {
  if (!esc?.point) {
    map.clear('lots');
    return;
  }
  map.draw('lots', {
    type: 'FeatureCollection',
    features: [
      {
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [esc.point.lon, esc.point.lat] },
        properties: {
          id: 'esc:' + esc.id,
          label: `${esc.incident_label} · ${esc.camera_name || 'Camera'}`,
          color: '#ef4444',
          size: 15,
        },
      },
    ],
  });
  map.frame([esc.point], { minRange: 500, pitchDeg: -50 });
}

function selectEscalation(esc) {
  current.value = esc;
  store.escalationId = esc?.id || null;
  error.value = null;
  notice.value = null;
  copied.value = false;
  syncForm(esc);
  drawPin(esc);
}

async function loadAll({ preserveSelection = true } = {}) {
  try {
    const [escRes, watchRes] = await Promise.all([
      request('escalations'),
      request('car-watches').catch(() => ({ items: [] })),
    ]);
    escalations.value = escRes.items || [];
    watches.value = watchRes.items || [];
    const wantedId = store.params?.escalation_id || store.escalationId || (preserveSelection ? current.value?.id : null);
    if (wantedId) {
      const found = escalations.value.find((e) => e.id === wantedId);
      if (found) {
        const changed = current.value?.id !== found.id || current.value?.version !== found.version;
        current.value = found;
        if (changed) {
          syncForm(found);
          drawPin(found);
        }
        return;
      }
    }
    if (!current.value && escalations.value.length) {
      selectEscalation(escalations.value[0]);
    }
  } catch (err) {
    error.value = err.message;
  }
}

async function createFromSource(sourceType, sourceId) {
  if (busy.value) return;
  busy.value = true;
  error.value = null;
  notice.value = null;
  try {
    const created = await request('escalations', {
      method: 'POST',
      body: { source_type: sourceType, source_id: sourceId },
    });
    await loadAll({ preserveSelection: false });
    selectEscalation(created);
    notice.value = 'Draft created. Review the clip and details, then build your police packet.';
  } catch (err) {
    error.value = err.message;
  } finally {
    busy.value = false;
  }
}

async function saveDraft() {
  if (!current.value || !dirty.value) return current.value;
  const updated = await request(`escalations/${encodeURIComponent(current.value.id)}`, {
    method: 'PATCH',
    body: {
      version: current.value.version,
      incident_kind: form.value.incident_kind,
      vehicle_label: form.value.vehicle_label,
      vehicle_details: form.value.vehicle_details,
      plate: form.value.plate,
      owner_statement: form.value.owner_statement,
      privacy_blur_background: form.value.privacy_blur_background,
    },
  });
  current.value = updated;
  syncForm(updated);
  return updated;
}

async function onSave() {
  if (busy.value || !current.value) return;
  busy.value = true;
  error.value = null;
  notice.value = null;
  try {
    const wasReady = current.value.state === 'ready' || current.value.state === 'submitted';
    await saveDraft();
    await loadAll();
    notice.value = wasReady
      ? 'Details updated. Previous packet invalidated — re-confirm and rebuild below.'
      : 'Details saved.';
  } catch (err) {
    error.value = err.message;
    if (err.status === 409) await loadAll();
  } finally {
    busy.value = false;
  }
}

async function buildPacket() {
  if (busy.value || !current.value) return;
  busy.value = true;
  error.value = null;
  notice.value = null;
  try {
    if (dirty.value) await saveDraft();
    const built = await request(`escalations/${encodeURIComponent(current.value.id)}/build`, {
      method: 'POST',
      body: {
        version: current.value.version,
        reviewed: reviewed.value,
        simulation_ack: simAck.value,
      },
    });
    current.value = built;
    syncForm(built);
    await loadAll();
    notice.value = 'Police evidence packet built and verified (SHA-256). Ready to download.';
  } catch (err) {
    error.value = err.message;
    if (err.status === 409) await loadAll();
  } finally {
    busy.value = false;
  }
}

async function logReportNumber() {
  if (busy.value || !current.value || !reportNumber.value.trim()) return;
  busy.value = true;
  error.value = null;
  notice.value = null;
  try {
    const updated = await request(`escalations/${encodeURIComponent(current.value.id)}/submit`, {
      method: 'POST',
      body: {
        version: current.value.version,
        police_report_number: reportNumber.value.trim(),
      },
    });
    current.value = updated;
    syncForm(updated);
    await loadAll();
    notice.value = `Logged official report number ${updated.police_report_number}.`;
  } catch (err) {
    error.value = err.message;
    if (err.status === 409) await loadAll();
  } finally {
    busy.value = false;
  }
}

async function withdrawCurrent() {
  if (busy.value || !current.value) return;
  busy.value = true;
  error.value = null;
  notice.value = null;
  try {
    await request(`escalations/${encodeURIComponent(current.value.id)}/withdraw`, { method: 'POST', body: {} });
    current.value = null;
    store.escalationId = null;
    map.clear('lots');
    await loadAll({ preserveSelection: false });
    notice.value = 'Escalation withdrawn and downloadable packet revoked.';
  } catch (err) {
    error.value = err.message;
  } finally {
    busy.value = false;
  }
}

async function copyBrief() {
  if (!current.value?.brief_text) return;
  try {
    await navigator.clipboard.writeText(current.value.brief_text);
    copied.value = true;
    setTimeout(() => (copied.value = false), 2500);
  } catch {
    error.value = 'Could not copy automatically. Select and copy the brief text below.';
  }
}

watch(
  () => store.params,
  async (p) => {
    if (p?.create_source_type && p?.create_source_id) {
      const { create_source_type: st, create_source_id: sid } = p;
      store.params = {};
      await createFromSource(st, sid);
    } else if (p?.escalation_id) {
      await loadAll();
    }
  },
);

onMounted(async () => {
  const p = store.params || {};
  if (p.create_source_type && p.create_source_id) {
    const { create_source_type: st, create_source_id: sid } = p;
    store.params = {};
    await createFromSource(st, sid);
  } else {
    await loadAll();
  }
  offEvent = store.onEvent('escalation.updated', () => loadAll());
});

onBeforeUnmount(() => {
  offEvent?.();
  map.clear('lots');
});
</script>

<template>
  <section class="esc">
    <p class="ae-muted">
      Review detected break-in or theft clips, apply bystander privacy blur, and build a tamper-evident evidence packet
      to file with police. <strong>AutoEye never contacts police automatically.</strong>
    </p>

    <p v-if="error" class="ae-alert" role="alert">{{ error }}</p>
    <p v-if="notice" class="notice" role="status">{{ notice }}</p>

    <!-- Selector / Past escalations -->
    <div v-if="escalations.length > 1" class="ae-card">
      <label class="field">
        <span>Your police escalations ({{ escalations.length }})</span>
        <select :value="current?.id || ''" @change="selectEscalation(escalations.find((e) => e.id === $event.target.value))">
          <option v-for="e in escalations" :key="e.id" :value="e.id">
            {{ e.incident_label }} · {{ e.camera_name || e.source_type }} ({{ STATE_BADGE[e.state]?.text || e.state }})
          </option>
        </select>
      </label>
    </div>

    <!-- Active escalation workspace -->
    <template v-if="current">
      <div class="ae-card head-card" :class="current.state">
        <div class="ae-row">
          <strong style="flex: 1">
            {{ current.incident_label }}
            <span v-if="current.simulated" class="simtag">SIMULATION</span>
          </strong>
          <span class="pill" :class="STATE_BADGE[current.state]?.cls">{{ STATE_BADGE[current.state]?.text || current.state }}</span>
        </div>
        <p class="ae-muted small" style="margin: 4px 0 0">
          {{ current.camera_name || current.camera_id || 'Unknown camera' }} ·
          {{ formatWhen(current.observed_at, current.jurisdiction?.timezone) }}
          <template v-if="current.point"> · {{ current.point.lat.toFixed(4) }}, {{ current.point.lon.toFixed(4) }}</template>
        </p>
        <p v-if="current.simulated" class="sim-warn">
          <strong>Demo simulation footage:</strong> This packet is clearly watermarked as SIMULATION. Do not submit demo
          footage to real law enforcement.
        </p>
      </div>

      <!-- Emergency & jurisdiction guidance -->
      <div class="ae-card jur-card">
        <div class="ae-row">
          <strong style="flex: 1">{{ current.jurisdiction.name }}</strong>
          <span class="emerg">Emergency: {{ current.jurisdiction.emergency }}</span>
        </div>
        <p class="ae-muted small" style="margin: 4px 0">{{ current.jurisdiction.emergency_note }}</p>
        <p class="ae-muted small" style="margin: 0">
          Non-emergency: <b>{{ current.jurisdiction.non_emergency_label }}</b>
        </p>
      </div>

      <!-- Evidence clip & frames -->
      <div class="ae-card">
        <h3 style="margin-top: 0">1. Review clip &amp; frames</h3>
        <div v-if="current.media.clip" class="clip-box">
          <video :key="current.id + ':clip'" :src="mediaUrl(current.id, 'clip')" controls playsinline preload="metadata"></video>
          <span class="ae-muted small">Recorded incident clip (included in ZIP)</span>
        </div>
        <div v-if="beforeSlot || incidentSlot" class="frames">
          <figure v-if="beforeSlot">
            <img :src="mediaUrl(current.id, beforeSlot)" alt="Before frame" />
            <figcaption>Before{{ beforeSlot.endsWith('_masked') ? ' (background blurred)' : '' }}</figcaption>
          </figure>
          <figure v-if="incidentSlot">
            <img :src="mediaUrl(current.id, incidentSlot)" alt="Incident frame" />
            <figcaption>Incident{{ incidentSlot.endsWith('_masked') ? ' (background blurred)' : '' }}</figcaption>
          </figure>
        </div>
        <div v-if="current.ai_summary" class="ai-box">
          <b>Automated camera analysis</b> <span class="ae-muted small">(non-authoritative)</span>
          <p>{{ current.ai_summary }}</p>
          <span v-for="f in current.ai_flags" :key="f" class="flag">{{ FLAG_TEXT[f] || f }}</span>
        </div>
      </div>

      <!-- Incident details form -->
      <div class="ae-card">
        <h3 style="margin-top: 0">2. Verify incident details</h3>
        <div class="form">
          <label class="field">
            <span>Incident category</span>
            <select v-model="form.incident_kind">
              <option v-for="o in INCIDENT_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
            </select>
          </label>
          <label class="field">
            <span>Vehicle label</span>
            <input v-model="form.vehicle_label" type="text" maxlength="100" placeholder="e.g. Red SUV" />
          </label>
          <label class="field">
            <span>Vehicle details (color, make, model, marks)</span>
            <input v-model="form.vehicle_details" type="text" maxlength="300" placeholder="e.g. Red Mazda CX-5, black roof rack" />
          </label>
          <label class="field">
            <span>License plate (optional, included in PDF/JSON only)</span>
            <input v-model="form.plate" type="text" maxlength="32" placeholder="Optional" />
          </label>
          <label class="field">
            <span>Owner statement</span>
            <textarea
              v-model="form.owner_statement"
              rows="3"
              maxlength="2000"
              placeholder="Describe what happened, confirm you did not authorize access, and note any stolen items or damage."
            ></textarea>
          </label>
          <label class="check">
            <input v-model="form.privacy_blur_background" type="checkbox" />
            <span>Blur background outside the vehicle on exported stills (protects bystanders &amp; nearby plates)</span>
          </label>
          <div v-if="dirty" class="ae-row">
            <button class="ae-btn" type="button" :disabled="busy" @click="onSave">
              {{ busy ? 'Saving…' : 'Save changes' }}
            </button>
            <span v-if="current.state !== 'draft'" class="ae-muted small">Saving invalidates the current ZIP until rebuilt.</span>
          </div>
        </div>
      </div>

      <!-- Build packet step -->
      <div v-if="current.state === 'draft' || dirty" class="ae-card build-card">
        <h3 style="margin-top: 0">3. Confirm &amp; build police packet</h3>
        <label class="check">
          <input v-model="reviewed" type="checkbox" />
          <span>I reviewed the clip and frames above and confirm these details are accurate to the best of my knowledge.</span>
        </label>
        <label v-if="current.simulated" class="check">
          <input v-model="simAck" type="checkbox" />
          <span>I understand this is demo simulation footage and will NOT submit it to real police.</span>
        </label>
        <button
          class="ae-btn primary"
          type="button"
          style="margin-top: 8px; width: 100%"
          :disabled="busy || !reviewed || (current.simulated && !simAck)"
          @click="buildPacket"
        >
          {{ busy ? 'Building verified packet…' : 'Build Police Evidence Packet (ZIP)' }}
        </button>
      </div>

      <!-- Ready / Submitted packet actions -->
      <div v-if="(current.state === 'ready' || current.state === 'submitted') && !dirty" class="ae-card ready-card">
        <h3 style="margin-top: 0">3. Escalate to {{ current.jurisdiction.name }}</h3>
        <p class="ae-muted small" style="margin-top: 0">
          ZIP verified · {{ formatBytes(current.packet_bytes) }} · SHA-256 <code>{{ current.packet_sha256?.slice(0, 14) }}…</code>
        </p>
        <ul class="files">
          <li><code>police-report.pdf</code> — Formatted incident report &amp; chain of custody</li>
          <li><code>incident.json</code> &amp; <code>timeline.csv</code> — Machine-readable metadata &amp; hashes</li>
          <li v-for="m in current.media_manifest" :key="m.archive_path">
            <code>{{ m.archive_path }}</code> · {{ formatBytes(m.bytes) }}
            <span v-if="m.background_blurred" class="tag">privacy-blurred</span>
          </li>
        </ul>

        <div class="actions">
          <a class="ae-btn primary link-btn" :href="packetUrl(current.id)" download>
            ⬇ Download Police Evidence Packet (.zip)
          </a>
          <button class="ae-btn" type="button" @click="copyBrief">
            {{ copied ? '✓ Brief copied to clipboard' : 'Copy Police Report Brief' }}
          </button>
          <a
            v-if="current.jurisdiction.portal_url"
            class="ae-btn link-btn"
            :href="current.jurisdiction.portal_url"
            target="_blank"
            rel="noreferrer"
          >
            Open {{ current.jurisdiction.portal_label }} ↗
          </a>
        </div>

        <details style="margin-top: 10px">
          <summary class="ae-muted small">Preview copyable police brief</summary>
          <pre class="brief">{{ current.brief_text }}</pre>
        </details>

        <!-- Record official police report number -->
        <div class="submit-box">
          <p class="ae-muted small" style="margin: 0 0 6px">
            <strong>Downloading does not file a police report.</strong> Once you submit via the portal or phone, log your
            official police event / case number here:
          </p>
          <form class="ae-row" @submit.prevent="logReportNumber">
            <input
              v-model="reportNumber"
              type="text"
              maxlength="80"
              placeholder="Police event / report # (e.g. E12345678)"
              aria-label="Police report number"
              style="flex: 1"
            />
            <button class="ae-btn" type="submit" :disabled="busy || !reportNumber.trim()">
              {{ current.state === 'submitted' ? 'Update #' : 'Mark submitted' }}
            </button>
          </form>
        </div>
      </div>

      <div class="ae-row" style="margin-top: 6px">
        <button class="ae-btn" type="button" @click="store.go('parking')">Back to Parking Guard</button>
        <button class="ae-btn danger-outline" type="button" :disabled="busy" @click="withdrawCurrent">
          Withdraw &amp; revoke packet
        </button>
      </div>
    </template>

    <!-- Empty state / Quick-start from watched cars -->
    <template v-else>
      <div class="ae-card">
        <strong>No police escalations yet</strong>
        <p class="ae-muted small">
          When AutoEye spots a break-in, vehicle movement, or recovery sighting, click <b>Escalate to police</b> on the
          alert or clip to prepare an owner-reviewed evidence packet.
        </p>
        <button class="ae-btn primary" type="button" @click="store.go('parking')">Go to Parking Guard</button>
      </div>
    </template>

    <!-- Quick escalate from active watched cars -->
    <div v-if="watches.length" class="ae-card">
      <h3 style="margin-top: 0">Escalate a watched car clip</h3>
      <div v-for="w in watches" :key="w.id" class="quick-row">
        <div style="flex: 1">
          <strong>{{ w.label || 'Watched car' }}</strong>
          <span v-if="w.sim" class="simtag">SIMULATION</span>
          <div class="ae-muted small">
            {{ w.camera_name }} · {{ w.state === 'moved' ? (w.alarm === 'break_in' || w.sim ? 'Break-in detected' : 'Car moved') : 'Watching' }}
          </div>
        </div>
        <button class="ae-btn" :class="{ danger: w.state === 'moved' }" type="button" :disabled="busy" @click="createFromSource('car_watch', w.id)">
          Escalate
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.esc { display: flex; flex-direction: column; gap: 4px; }
.small { font-size: 12px; }
.notice {
  background: rgba(34, 197, 94, 0.14); border: 1px solid rgba(34, 197, 94, 0.4);
  color: #bbf7d0; padding: 8px 10px; border-radius: 8px; font-size: 13px;
}
.head-card.ready { border-color: rgba(34, 197, 94, 0.45); }
.head-card.submitted { border-color: rgba(59, 130, 246, 0.6); }
.jur-card { border-color: rgba(245, 158, 11, 0.4); }
.emerg {
  font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px;
  background: rgba(239, 68, 68, 0.22); color: #fca5a5;
}
.pill { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }
.pill.warn { background: rgba(245, 158, 11, 0.2); color: #fbbf24; }
.pill.ok { background: rgba(34, 197, 94, 0.2); color: #4ade80; }
.pill.done { background: rgba(59, 130, 246, 0.24); color: #93c5fd; }
.pill.off { background: rgba(148, 163, 184, 0.2); color: #cbd5e1; }
.simtag {
  font-size: 10px; font-weight: 700; letter-spacing: 0.4px; color: #fbbf24;
  border: 1px solid rgba(251, 191, 36, 0.6); border-radius: 4px; padding: 0 5px; margin-left: 6px;
}
.sim-warn {
  margin: 8px 0 0; padding: 7px 9px; border-radius: 8px; font-size: 12px;
  background: rgba(245, 158, 11, 0.14); border: 1px solid rgba(245, 158, 11, 0.4); color: #fde68a;
}
.clip-box { display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px; }
.clip-box video { width: 100%; border-radius: 8px; background: #000; max-height: 220px; }
.frames { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.frames figure { margin: 0; }
.frames img { width: 100%; border-radius: 6px; display: block; background: #000; }
.frames figcaption { font-size: 11px; color: #9aa7b8; margin-top: 3px; }
.ai-box {
  margin-top: 10px; padding: 8px 10px; border-radius: 8px;
  background: rgba(99, 102, 241, 0.12); border: 1px solid rgba(129, 140, 248, 0.35); font-size: 12.5px;
}
.ai-box p { margin: 4px 0; }
.flag {
  display: inline-block; font-size: 11px; font-weight: 600; margin: 2px 4px 0 0;
  padding: 1px 7px; border-radius: 999px; background: rgba(239, 68, 68, 0.2); color: #fca5a5;
}
.form { display: flex; flex-direction: column; gap: 10px; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12.5px; color: #cbd5e1; }
.field textarea {
  background: rgba(255, 255, 255, 0.06); color: #e8edf5; border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 8px; padding: 8px 10px; font: inherit; resize: vertical;
}
.check { display: flex; gap: 8px; align-items: flex-start; font-size: 12.5px; color: #e2e8f0; cursor: pointer; margin: 4px 0; }
.check input { margin-top: 3px; }
.files { margin: 6px 0 12px; padding-left: 18px; font-size: 12px; color: #cbd5e1; display: flex; flex-direction: column; gap: 4px; }
.tag { font-size: 10px; padding: 1px 6px; border-radius: 999px; background: rgba(34, 197, 94, 0.18); color: #86efac; margin-left: 4px; }
.actions { display: flex; flex-direction: column; gap: 8px; }
.link-btn { text-decoration: none; text-align: center; display: block; box-sizing: border-box; }
.brief {
  white-space: pre-wrap; word-break: break-word; font: 11.5px/1.45 ui-monospace, SFMono-Regular, monospace;
  background: #070b12; border: 1px solid rgba(255, 255, 255, 0.09); border-radius: 8px; padding: 10px;
  margin: 6px 0 0; color: #cbd5e1; max-height: 200px; overflow: auto;
}
.submit-box { margin-top: 12px; padding-top: 10px; border-top: 1px solid rgba(255, 255, 255, 0.09); }
.ae-btn.danger { background: #b91c1c; border-color: #ef4444; color: #fff; }
.ae-btn.danger-outline { border-color: rgba(239, 68, 68, 0.45); color: #fca5a5; }
.quick-row {
  display: flex; align-items: center; gap: 8px; padding: 8px 0;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
}
.quick-row:first-of-type { border-top: 0; padding-top: 2px; }
</style>
