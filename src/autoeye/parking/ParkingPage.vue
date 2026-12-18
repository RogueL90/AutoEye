<script setup>
import { useAutoEye } from '../store.js';
const store = useAutoEye();
</script>

<template>
  <section>
    <p class="ae-muted">Parking Guard arrives with the parking merge. Meanwhile, compare lots on the map.</p>
    <button class="ae-btn primary" type="button" @click="store.go('compare')">Compare parking</button>
  </section>
</template>
