<script setup>
import UiButton from '../../ui/kit/UiButton.vue';
import { ref } from 'vue';
import { useAutoEye } from '../store.js';

const store = useAutoEye();
const code = ref('');
const busy = ref(false);
const error = ref(null);

async function submit() {
  if (!code.value.trim()) return;
  busy.value = true;
  error.value = null;
  try {
    await store.signIn(code.value.trim());
    code.value = '';
  } catch (err) {
    error.value = err.status === 429 ? 'Too many attempts. Wait a minute and try again.' : 'That code did not work.';
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <form class="ae-login" @submit.prevent="submit">
    <h2>Sign in</h2>
    <p class="ae-muted">Use your configured login code or the private code in <code>.autoeye/recovery-login.txt</code>.</p>
    <label for="ae-code" class="ae-muted">Sign-in code</label>
    <div class="ae-row">
      <input id="ae-code" v-model="code" type="password" autocomplete="current-password" style="flex: 1" />
      <UiButton class="ae-btn primary" type="submit" :disabled="busy">{{ busy ? 'Signing in…' : 'Sign in' }}</UiButton>
    </div>
    <p v-if="error" class="ae-alert" role="alert">{{ error }}</p>
  </form>
</template>
