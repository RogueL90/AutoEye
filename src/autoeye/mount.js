// Mount the AutoEye shell over the existing God's Eye View viewer.
// Enabled with ?autoeye=… (any value) or for an `#t=` link opened from ASI:One.

import { createApp } from 'vue';
import { createPinia } from 'pinia';
import App from './App.vue';
import * as map from './map.js';

export function wantsAutoEye(loc = location) {
  const params = new URLSearchParams(loc.search);
  return params.has('autoeye') || /(^|[#&])t=/.test(loc.hash);
}

/** Read and remove an ASI:One link token from the fragment before anything else runs. */
export function takeLinkToken(loc = location) {
  const m = loc.hash.match(/(?:^#|&)t=([A-Za-z0-9_-]{16,200})/);
  if (!m) return null;
  history.replaceState(history.state, '', loc.pathname + loc.search);
  return m[1];
}

function waitForViewer(timeoutMs = 60000) {
  const started = performance.now();
  return new Promise((resolve) => {
    const tick = () => {
      const viewer = globalThis.__godsEyeView?.viewer;
      if (viewer) return resolve(viewer);
      if (performance.now() - started > timeoutMs) return resolve(null);
      setTimeout(tick, 250);
    };
    tick();
  });
}

export async function mountAutoEye(token = null) {
  const linkToken = token ?? takeLinkToken();
  await map.initialize();
  const host = document.createElement('div');
  host.id = 'autoeye-root';
  document.body.appendChild(host);
  document.body.classList.add('autoeye-active');
  const app = createApp(App, { linkToken });
  app.use(createPinia());
  app.mount(host);
  const viewer = await waitForViewer();
  if (viewer) map.attach(viewer);
  window.dispatchEvent(new CustomEvent('autoeye:viewer', { detail: { ready: Boolean(viewer) } }));
  return () => {
    map.detach();
    app.unmount();
    host.remove();
    document.body.classList.remove('autoeye-active');
  };
}
