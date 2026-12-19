<script setup>
import { onBeforeUnmount, onMounted, provide, ref } from 'vue';
import ParkingPage from '../ParkingRecorder.vue';
import Replay from '../Replay.vue';
import { useParkingStore } from './store.js';
import { request, contentUrl } from '../../recovery/local/client.js';
const store = useParkingStore(),
  signedIn = ref(false),
  code = ref(''),
  error = ref('');
let events;
provide('autoeye-parking', { store, request, contentUrl });
async function restore() {
  try {
    const session = await request('/session');
    store.mode = session.mode || 'replay';
    signedIn.value = true;
    connect();
  } catch {
    signedIn.value = false;
  }
}
async function login() {
  try {
    await request('/session', { method: 'POST', body: { code: code.value } });
    code.value = '';
    await restore();
  } catch (e) {
    error.value = e.message;
  }
}
function connect() {
  events?.close();
  events = new EventSource('/ae/v1/events');
  events.onmessage = ({ data }) => {
    const event = JSON.parse(data);
    store.emit(event.name, event.data);
  };
}
onMounted(restore);
onBeforeUnmount(() => events?.close());
</script>
<template>
  <main class="parking-workspace">
    <div class="parking-brand">◉ AUTOEYE <span>Parking Guard</span></div>
    <section v-if="!signedIn" class="parking-login"
      ><h1>Open your private workspace.</h1
      ><p>Use the local sign-in code created by AutoEye initialization.</p
      ><form @submit.prevent="login"
        ><input
          v-model="code"
          type="password"
          autocomplete="current-password"
          aria-label="Local AutoEye sign-in code"
          required
        /><button>Sign in</button></form
      ><p role="status">{{ error }}</p></section
    >
    <template v-else
      ><ParkingPage v-if="store.page === 'parking'" /><Replay
        v-else-if="store.page === 'replay'"
      /><p class="parking-host-note"
        >Domain preview · map datasets are delivered to the shared Cesium
        renderer in Person A’s shell.</p
      ></template
    >
  </main>
</template>
<style scoped>
.parking-workspace {
  max-width: 1140px;
  margin: 0 auto;
  padding: 28px 24px 80px;
  color: #d8e7f6;
  font-family: Inter, system-ui, sans-serif;
  background: radial-gradient(ellipse at 80% 0%, #142f4c66, transparent 55%);
}
.parking-brand {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 28px;
  font-size: 13px;
  letter-spacing: 0.1em;
}
.parking-brand span {
  margin-left: auto;
  font-size: 11px;
  color: #83a1be;
  letter-spacing: 0;
}
.parking-login {
  padding: 50px;
  border: 1px solid #2c4059;
  border-radius: 20px;
  background: #101d2b;
}
.parking-login h1 {
  font-size: 30px;
  letter-spacing: -0.03em;
  font-weight: 500;
}
.parking-login p {
  font-size: 13px;
  color: #92aeca;
}
.parking-login form {
  display: flex;
  gap: 10px;
  max-width: 500px;
}
.parking-login input {
  min-width: 0;
  flex: 1;
  background: #07111d;
  border: 1px solid #365675;
  border-radius: 8px;
  color: #fff;
  padding: 13px;
}
.parking-login button {
  background: #82caff;
  color: #112a40;
  border: 0;
  border-radius: 8px;
  padding: 13px 25px;
  cursor: pointer;
}
.parking-host-note {
  font-size: 10px;
  color: #7b95af;
  text-align: center;
  margin-top: 24px;
}
</style>
