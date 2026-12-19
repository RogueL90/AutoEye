import { defineStore } from 'pinia';
import { reactive, ref } from 'vue';
export const useParkingStore = defineStore('autoeye-parking-preview', () => {
  const mode = ref('replay'),
    page = ref('parking'),
    point = ref({ lat: 37.789, lon: -122.398 }),
    watchId = ref(null),
    comparison = ref(null),
    layers = reactive({});
  const bus = new EventTarget();
  function go(next, params = {}) {
    page.value = next;
    if (params.watchId) watchId.value = params.watchId;
  }
  function draw(id, data) {
    layers[id] = data;
  }
  function focus() {} // A's Cesium adapter supplies the real map flight.
  function onEvent(name, fn) {
    bus.addEventListener(name, fn);
    return () => bus.removeEventListener(name, fn);
  }
  function emit(name, data) {
    bus.dispatchEvent(new CustomEvent(name, { detail: data }));
  }
  return {
    mode,
    page,
    point,
    watchId,
    comparison,
    layers,
    go,
    draw,
    focus,
    onEvent,
    emit,
  };
});
