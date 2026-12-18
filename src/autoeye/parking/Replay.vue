<script setup>
import UiButton from '../../ui/kit/UiButton.vue';
import { useAutoEye } from '../store.js';
const store = useAutoEye();
</script>

<template>
  <section>
    <h2>Replay</h2>
    <p class="ae-muted">Incident replay arrives with the parking merge.</p>
    <UiButton class="ae-btn" type="button" @click="store.go('home')">Back</UiButton>
  </section>
</template>
