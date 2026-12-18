<script setup>
import UiButton from '../../../ui/kit/UiButton.vue'
import { ref, onUnmounted } from 'vue'
import { request, contentUrl } from './client.js'
import { useAutoEye, connect } from './store.js'
import RecoveryPage from '../RecoveryPage.vue'
import Review from '../Review.vue'
import Export from '../Export.vue'
import NewCase from '../NewCase.vue'
import CameraMap from './CameraMap.vue'

const store = useAutoEye()
const pages = { recovery: RecoveryPage, review: Review, export: Export, create: NewCase }
const session = ref(),
  code = ref(''),
  error = ref(''),
  busy = ref(false)
const photo = ref()
let token = new URLSearchParams(location.hash.slice(1)).get('t')
if (token) history.replaceState(null, '', location.pathname)
async function openLink() {
  if (!token) return
  const target = await request('/open/resolve', { method: 'POST', body: { token } })
  token = null
  if (target.view === 'photo' && target.media_id) photo.value = target.media_id
  else if (target.view === 'observation' && target.sighting_id && target.case_id)
    store.go('review', { caseId: target.case_id, sightingId: target.sighting_id })
  else if (target.case_id)
    store.go(target.view === 'export' ? 'export' : 'recovery', { caseId: target.case_id })
  else error.value = 'This link requires the parking dashboard.'
}
let stop
function toggleForm() {
  photo.value = null
  store.go(store.page === 'create' ? 'recovery' : 'create')
}
function clear() {
  stop?.()
  session.value = null
  photo.value = null
  store.go('recovery')
  store.layers = {}
  store.point = null
}
async function login(restore = false) {
  busy.value = true
  error.value = ''
  try {
    session.value = await request(
      '/session',
      restore ? {} : { method: 'POST', body: { code: code.value } },
    )
    store.mode = session.value.mode
    code.value = ''
    stop = connect()
    await openLink()
  } catch (e) {
    if (!restore || e.status !== 401) error.value = e.message
  } finally {
    busy.value = false
  }
}
async function logout() {
  try {
    await request('/session', { method: 'DELETE' })
    clear()
  } catch (e) {
    error.value = e.message
  }
}
window.addEventListener('autoeye-signout', clear)
onUnmounted(() => {
  clear()
  window.removeEventListener('autoeye-signout', clear)
})
login(true)
</script>

<template>
  <main class="ae-local">
    <nav
      ><strong><i></i> AutoEye <span> / Recovery</span></strong>
      <div v-if="session"
        ><UiButton @click="toggleForm">{{
          store.page === 'create' ? 'My cases' : '+ New case'
        }}</UiButton>
        <UiButton @click="logout">Sign out</UiButton></div
      ></nav
    >
    <p v-if="error" role="alert">{{ error }}</p>
    <form v-if="!session" class="ae-recovery signin" @submit.prevent="login()">
      <header><span>Private access</span><h2>Open your workspace</h2></header>
      <label
        >Local sign-in code<input
          v-model.trim="code"
          type="password"
          required
          autocomplete="current-password"
      /></label>
      <UiButton class="ae-primary" type="submit" :disabled="busy || !code">Sign in</UiButton>
      <small
        >Use the code saved on this computer in .autoeye/recovery-login.txt or your configured
        AutoEye login code.</small
      >
    </form>
    <section v-else-if="photo" class="ae-recovery">
      <UiButton @click="photo = null">← Recovery</UiButton>
      <img :src="contentUrl(photo)" alt="Masked alert preview" />
    </section>
    <div v-else class="layout"
      ><CameraMap /><component :is="pages[store.page]" :key="store.caseId + ':' + store.page"
    /></div>
  </main>
</template>
<style>
.ae-local {
  color: #eaf4ff;
  max-width: 1400px;
  margin: auto;
  padding: 0 clamp(12px, 4vw, 52px) 40px;
  font:
    15px/1.45 system-ui,
    sans-serif;
}
.ae-local nav,
.ae-local nav > div,
.ae-local nav strong {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.ae-local nav {
  justify-content: space-between;
  padding: 22px 0;
}
.ae-local nav strong {
  font-size: 20px;
  letter-spacing: -0.04em;
}
.ae-local nav span {
  font-weight: 400;
  color: #9eb2c8;
}
.ae-local nav i {
  width: 17px;
  height: 17px;
  border: 3px solid #6de5c0;
  transform: rotate(45deg);
  border-radius: 65% 15%;
  display: grid;
  place-items: center;
}
.ae-local nav i:after {
  content: '';
  background: #6de5c0;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}
.ae-local nav button {
  cursor: pointer;
  font: inherit;
  font-weight: 600;
  padding: 9px 14px;
  border: 1px solid #314356;
  border-radius: 9px;
  background: #15273a;
  color: #eaf4ff;
}
.ae-local nav button:first-child {
  background: #6de5c0;
  color: #0a2a23;
}
.ae-local .layout {
  display: grid;
  grid-template-columns: 1.18fr 1fr;
  gap: 20px;
  align-items: start;
}
.ae-local .signin {
  margin: 10vh auto 0;
  max-width: 430px;
}
.ae-local [role='alert'] {
  color: #ffbc75;
}
@media (max-width: 860px) {
  .ae-local .layout {
    display: flex;
    flex-direction: column-reverse;
    align-items: stretch;
  }
}
</style>
