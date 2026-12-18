<script setup>
import { useAutoEye } from '../store.js';
const store = useAutoEye();
</script>

<template>
  <section>
    <h2>Review sightings</h2>
    <p class="ae-muted">Sighting review arrives with the recovery merge.</p>
    <button class="ae-btn" type="button" @click="store.go('home')">Back</button>
  </section>
</template>
