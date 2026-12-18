<script setup>
import UiButton from '../../ui/kit/UiButton.vue';
import UiCheckbox from '../../ui/kit/UiCheckbox.vue';
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useAutoEye } from '../store.js';
import { request } from '../client.js';

const store = useAutoEye();
const challenge = ref(null); // {id, challenge, instruction, expires_at}
const binding = ref(null);
const allowAlerts = ref(true);
const allowPhotos = ref(false);
const typed = ref('');
const busy = ref(false);
const error = ref(null);
const copied = ref(false);
let timer = null;

const state = computed(() => binding.value?.state || store.pairingStatus?.state || 'none');
const command = computed(() => (challenge.value ? `pair ${challenge.value.challenge}` : ''));

async function load() {
  await store.refreshPairing();
  const cur = store.pairingStatus;
  if (cur?.id && cur.state !== 'none') binding.value = await request(`asi/pairings/${cur.id}`);
  else binding.value = null;
}

async function start() {
  busy.value = true;
  error.value = null;
  try {
    challenge.value = await request('asi/pairings', { method: 'POST' });
    binding.value = await request(`asi/pairings/${challenge.value.id}`);
    poll();
  } catch (err) {
    error.value = err.message;
  } finally {
    busy.value = false;
  }
}

function poll() {
  clearInterval(timer);
  timer = setInterval(async () => {
    if (!binding.value?.id) return;
    try {
      binding.value = await request(`asi/pairings/${binding.value.id}`);
      if (binding.value.state !== 'pending') clearInterval(timer);
    } catch {
      /* keep polling */
    }
  }, 2000);
}

async function confirm() {
  busy.value = true;
  error.value = null;
  try {
    binding.value = await request(`asi/pairings/${binding.value.id}/confirm`, {
      method: 'POST',
      body: {
        fingerprint: typed.value.trim().toUpperCase(),
        allow_alerts: allowAlerts.value,
        allow_photos: allowPhotos.value,
        version: binding.value.version,
      },
    });
    challenge.value = null;
    await store.refreshPairing();
  } catch (err) {
    error.value = err.code === 'fingerprint_mismatch' ? 'That code does not match. Check the ASI:One reply.' : err.message;
  } finally {
    busy.value = false;
  }
}

async function revoke() {
  if (!binding.value?.id) return;
  busy.value = true;
  try {
    await request(`asi/pairings/${binding.value.id}`, { method: 'DELETE' });
    binding.value = null;
    challenge.value = null;
    await store.refreshPairing();
  } finally {
    busy.value = false;
  }
}

async function test(delay) {
  error.value = null;
  try {
    await request('asi/test', { method: 'POST', body: { pairing_id: binding.value.id, delay_s: delay } });
    error.value = null;
    testSent.value = `Test queued. Watch your ASI:One chat in about ${delay} s.`;
  } catch (err) {
    error.value = err.message;
  }
}
const testSent = ref(null);

async function copy() {
  await navigator.clipboard?.writeText(command.value);
  copied.value = true;
  setTimeout(() => (copied.value = false), 1500);
}

onMounted(async () => {
  await load();
  if (binding.value?.state === 'pending') poll();
});
onBeforeUnmount(() => clearInterval(timer));
</script>

<template>
  <section>
    <h2>Pair ASI:One</h2>
    <p v-if="error" class="ae-alert" role="alert">{{ error }}</p>

    <template v-if="state === 'verified'">
      <p>✅ Paired. Alerts arrive in your AutoEye Notification chat.</p>
      <div class="ae-row">
        <UiButton class="ae-btn" type="button" @click="test(5)">Send test alert</UiButton>
        <UiButton class="ae-btn" type="button" @click="test(60)">Test in 60 s</UiButton>
        <UiButton class="ae-btn" type="button" :disabled="busy" @click="revoke">Unpair</UiButton>
      </div>
      <p v-if="testSent" class="ae-muted">{{ testSent }}</p>
    </template>

    <template v-else-if="state === 'claimed'">
      <p>ASI:One replied with a 6-character code. Type it here to finish.</p>
      <div class="ae-row">
        <input v-model="typed" type="text" placeholder="ABC-123" maxlength="12" autocomplete="off" aria-label="Code from ASI:One" />
      </div>
      <UiCheckbox class="ae-row" v-model="allowAlerts">Send alerts to this chat</UiCheckbox>
      <UiCheckbox class="ae-row" v-model="allowPhotos">Include photo links</UiCheckbox>
      <div class="ae-row" style="margin-top: 8px">
        <UiButton class="ae-btn primary" type="button" :disabled="busy || typed.length < 4" @click="confirm">Confirm</UiButton>
        <UiButton class="ae-btn" type="button" :disabled="busy" @click="revoke">Cancel</UiButton>
      </div>
    </template>

    <template v-else-if="state === 'pending' && challenge">
      <ol class="ae-steps">
        <li>Open ASI:One and start a chat with <strong>AutoEye Notification</strong> (<code>@autoeye-notification</code>).</li>
        <li>
          Send this message:
          <div class="ae-row"><code class="ae-cmd">{{ command }}</code><UiButton class="ae-btn" type="button" @click="copy">{{ copied ? 'Copied' : 'Copy' }}</UiButton></div>
        </li>
        <li>Come back here. This page updates when AutoEye replies.</li>
      </ol>
      <p class="ae-muted">Waiting for ASI:One… (expires {{ new Date(challenge.expires_at).toLocaleTimeString() }})</p>
      <UiButton class="ae-btn" type="button" :disabled="busy" @click="revoke">Cancel</UiButton>
    </template>

    <template v-else>
      <p class="ae-muted" v-if="state === 'pending'">A pairing was started on another page. Start a new one to see the code again.</p>
      <p>Pair your ASI:One account so AutoEye can message you about your car.</p>
      <UiButton class="ae-btn primary" type="button" :disabled="busy" @click="start">Start pairing</UiButton>
    </template>
  </section>
</template>

<style scoped>
.ae-steps { padding-left: 18px; }
.ae-steps li { margin-bottom: 8px; }
.ae-cmd { word-break: break-all; display: inline-block; padding: 6px 8px !important; }
</style>
