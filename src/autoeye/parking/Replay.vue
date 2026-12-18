<script setup>
import { useAutoEye } from '../store.js';
const store = useAutoEye();
</script>

<template>
  <section>
    <h2>Replay</h2>
    <p class="ae-muted">Incident replay arrives with the parking merge.</p>
    <button class="ae-btn" type="button" @click="store.go('home')">Back</button>
  </section>
</template>
