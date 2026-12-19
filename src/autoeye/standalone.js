// AutoEye standalone app: its own page (/autoeye.html), its own Cesium map.
// None of the God's Eye View interface is loaded; only its local camera API
// (/api/cctv/*) is used, served by the same dev server.

import * as Cesium from 'cesium';
import { createApp } from 'vue';
import { createPinia } from 'pinia';
import App from './App.vue';
import * as map from './map.js';
import { VENUE } from './demo.js';

const token = location.hash.match(/(?:^#|&)t=([A-Za-z0-9_-]{16,200})/)?.[1] ?? null;
if (token) history.replaceState(history.state, '', location.pathname + location.search);

function createViewer(container) {
  // vite-plugin-cesium serves Cesium's workers and assets here (dev and build).
  globalThis.CESIUM_BASE_URL ??= '/cesium/';
  const viewer = new Cesium.Viewer(container, {
    baseLayer: Cesium.ImageryLayer.fromProviderAsync(
      Cesium.ArcGisMapServerImageryProvider.fromUrl(
        'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer',
      ),
    ),
    terrainProvider: new Cesium.EllipsoidTerrainProvider(),
    animation: false,
    timeline: false,
    baseLayerPicker: false,
    geocoder: false,
    homeButton: false,
    sceneModePicker: false,
    navigationHelpButton: false,
    fullscreenButton: false,
    infoBox: false,
    selectionIndicator: false,
    scene3DOnly: true,
    requestRenderMode: true,
    maximumRenderTimeChange: Infinity,
  });
  viewer.scene.globe.enableLighting = false;
  viewer.scene.skyAtmosphere.show = true;
  viewer.scene.fog.enabled = false;
  viewer.screenSpaceEventHandler.removeInputAction(Cesium.ScreenSpaceEventType.LEFT_DOUBLE_CLICK);
  // Re-render while the camera flies (requestRenderMode).
  viewer.camera.changed.addEventListener(() => viewer.scene.requestRender());
  viewer.camera.setView({
    destination: Cesium.Cartesian3.fromDegrees(VENUE.lon, VENUE.lat - 0.012, 2600),
    orientation: { heading: 0, pitch: Cesium.Math.toRadians(-50), roll: 0 },
  });
  return viewer;
}

const app = createApp(App, { linkToken: token });
app.use(createPinia());
app.mount('#autoeye-root');

// App renders #ae-map; create the viewer once it exists.
requestAnimationFrame(() => {
  const el = document.getElementById('ae-map');
  try {
    const viewer = createViewer(el);
    window.__autoEyeViewer = viewer;
    map.attach(viewer);
    window.dispatchEvent(new CustomEvent('autoeye:viewer', { detail: { ready: true } }));
  } catch (error) {
    console.error('AutoEye map failed to start:', error);
    el.textContent = 'The 3D map could not start in this browser (WebGL unavailable).';
  }
});
