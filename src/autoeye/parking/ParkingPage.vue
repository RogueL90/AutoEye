<script setup>
import { useAutoEye } from '../store.js';
const store = useAutoEye();
</script>

<template>
  <section>
    <h2>Parking Guard</h2>
    <p class="ae-muted">Parking Guard arrives with the parking merge. Meanwhile, compare lots on the map.</p>
    <button class="ae-btn primary" type="button" @click="store.go('compare')">Compare parking</button>
    <button class="ae-btn" type="button" @click="store.go('home')">Back</button>
  </section>
</template>
