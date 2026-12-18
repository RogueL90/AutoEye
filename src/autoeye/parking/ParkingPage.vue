<script setup>
import UiButton from '../../ui/kit/UiButton.vue';
import { useAutoEye } from '../store.js';
const store = useAutoEye();
</script>

<template>
  <section>
    <h2>Parking Guard</h2>
    <p class="ae-muted">Parking Guard arrives with the parking merge. Meanwhile, compare lots on the map.</p>
    <UiButton class="ae-btn primary" type="button" @click="store.go('compare')">Compare parking</UiButton>
    <UiButton class="ae-btn" type="button" @click="store.go('home')">Back</UiButton>
  </section>
</template>
