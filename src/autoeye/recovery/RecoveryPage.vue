<script setup>
import { useAutoEye } from '../store.js';
const store = useAutoEye();
</script>

<template>
  <section>
    <h2>Vehicle Recovery</h2>
    <p class="ae-muted">Vehicle Recovery arrives with the recovery merge.</p>
    <button class="ae-btn" type="button" @click="store.go('home')">Back</button>
  </section>
</template>
