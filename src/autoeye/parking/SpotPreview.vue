<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { imageRect, normalizedPoint } from './geometry.js';
const props = defineProps({
  src: String,
  modelValue: { type: Array, default: () => [0, 0, 1, 1] },
  label: String,
});
const emit = defineEmits(['update:modelValue', 'ready', 'error']);
const box = ref(null),
  image = ref(null),
  bounds = ref(null),
  loaded = ref(false);
let observer, origin;
function measure() {
  if (!box.value || !image.value?.naturalWidth) return;
  bounds.value = imageRect(
    box.value.clientWidth,
    box.value.clientHeight,
    image.value.naturalWidth,
    image.value.naturalHeight,
  );
}
const outline = computed(() => {
  if (!bounds.value) return {};
  const [x, y, w, h] = props.modelValue,
    r = bounds.value;
  return {
    left: `${r.x + x * r.width}px`,
    top: `${r.y + y * r.height}px`,
    width: `${w * r.width}px`,
    height: `${h * r.height}px`,
  };
});
function point(event) {
  const r = box.value.getBoundingClientRect();
  return normalizedPoint(
    event.clientX - r.left,
    event.clientY - r.top,
    bounds.value,
  );
}
function begin(event) {
  origin = point(event);
  if (origin) box.value.setPointerCapture(event.pointerId);
}
function move(event) {
  if (!origin) return;
  const p = point(event);
  if (!p) return;
  const roi = [
    Math.min(origin[0], p[0]),
    Math.min(origin[1], p[1]),
    Math.abs(p[0] - origin[0]),
    Math.abs(p[1] - origin[1]),
  ];
  if (roi[2] >= 0.02 && roi[3] >= 0.02) emit('update:modelValue', roi);
}
function finish() {
  origin = null;
}
function adjust(index, event) {
  const v = [...props.modelValue];
  v[index] = Number(event.target.value);
  if (v[0] + v[2] <= 1 && v[1] + v[3] <= 1) emit('update:modelValue', v);
}
watch(
  () => props.src,
  () => {
    loaded.value = false;
    bounds.value = null;
  },
);
onMounted(() => {
  observer = new ResizeObserver(measure);
  observer.observe(box.value);
});
onBeforeUnmount(() => observer?.disconnect());
</script>
<template>
  <div>
    <div
      ref="box"
      class="spot-preview"
      @pointerdown="begin"
      @pointermove="move"
      @pointerup="finish"
      @pointercancel="finish"
    >
      <img
        ref="image"
        :src="src"
        :alt="label || 'Selected camera view'"
        draggable="false"
        @load="
          loaded = true;
          measure();
          emit('ready');
        "
        @error="
          loaded = false;
          emit('error');
        "
      />
      <div v-if="loaded" class="spot-roi" :style="outline"
        ><span>Selected vehicle</span></div
      >
    </div>
    <p class="ae-muted"
      >Drag around your car, or adjust the four controls. Confirm that the
      highlighted vehicle is yours.</p
    >
    <div class="roi-controls">
      <label
        v-for="(name, index) in ['Left', 'Top', 'Width', 'Height']"
        :key="name"
        >{{ name }}
        <input
          type="number"
          :aria-label="`${name} normalized coordinate`"
          :value="Number(modelValue[index].toFixed(3))"
          min="0"
          max="1"
          step=".01"
          @change="adjust(index, $event)"
        />
      </label>
    </div>
  </div>
</template>
<style scoped>
.spot-preview {
  position: relative;
  aspect-ratio: 16/9;
  background: #07111b;
  border-radius: 14px;
  overflow: hidden;
  touch-action: none;
}
.spot-preview img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  user-select: none;
}
.spot-roi {
  position: absolute;
  border: 2px solid #6ce9b1;
  box-shadow: 0 0 0 999px #06101c55;
  pointer-events: none;
}
.spot-roi span {
  position: absolute;
  left: 0;
  top: 0;
  background: #6ce9b1;
  color: #06201a;
  font: 600 10px system-ui;
  white-space: nowrap;
  padding: 3px;
}
.roi-controls {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}
.roi-controls label {
  font-size: 11px;
  color: #9eb1c5;
}
.roi-controls input {
  display: block;
  width: 100%;
  box-sizing: border-box;
  background: #111f2e;
  color: #edf4fa;
  border: 1px solid #35495f;
  padding: 7px;
  border-radius: 6px;
}
</style>
