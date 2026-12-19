// useAutoEye(): the one store every AutoEye page uses. Pages receive ids here and
// navigate with go(); URLs carry only share-safe page state (no tokens, media or
// exact coordinates).

import { defineStore } from 'pinia';
import * as map from './map.js';
import { request, setCsrf, subscribe } from './client.js';

const PAGES = ['home', 'cameras', 'parking', 'replay', 'recorder', 'recovery', 'review', 'export', 'escalation', 'compare', 'location', 'pairing'];
const eventListeners = new Map();

export const useAutoEye = defineStore('autoeye', {
  state: () => ({
    session: null, // {owner_id, csrf, expires_at, mode}
    mode: 'replay',
    page: 'home',
    params: {},
    point: null,
    watchId: null,
    incidentId: null,
    caseId: null,
    sightingId: null,
    escalationId: null,
    draftId: null,
    draftVersion: null,
    localWorkspace: false,
    selectedSighting: null,
    pairingStatus: { state: 'none' },
    comparison: null,
    layerFilters: { coverage: true, theft: true, from_vehicle: true, days: 90 },
    diagnostics: null,
    connection: 'connecting',
    openTarget: null,
    error: null,
  }),
  actions: {
    async restore() {
      try {
        const s = await request('session');
        this.signedIn(s);
      } catch {
        this.session = null;
      }
    },
    signedIn(s) {
      this.session = s;
      this.mode = s.mode || this.mode;
      setCsrf(s.csrf);
      this.refreshStatus();
      this.refreshPairing();
      this._stream?.();
      this._stream = subscribe((e) => this._dispatch(e), { onState: (st) => (this.connection = st) });
    },
    async signIn(code) {
      const s = await request('session', { method: 'POST', body: { code } });
      this.signedIn({ ...s, mode: this.mode });
      await this.restore();
    },
    async signOut() {
      try {
        await request('session', { method: 'DELETE' });
      } finally {
        this._stream?.();
        map.clearPrivate();
        this.$reset();
      }
    },
    async refreshStatus() {
      try {
        this.diagnostics = await request('status');
        this.mode = this.diagnostics.mode;
      } catch (err) {
        this.diagnostics = null;
      }
    },
    async refreshPairing() {
      try {
        this.pairingStatus = await request('asi/pairings/current');
      } catch {
        this.pairingStatus = { state: 'unknown' };
      }
    },
    _dispatch(event) {
      if (event.name === 'pairing.updated') this.refreshPairing();
      for (const fn of eventListeners.get(event.name) || []) fn(event);
      for (const fn of eventListeners.get('*') || []) fn(event);
    },
    go(page, params = {}) {
      if (!PAGES.includes(page)) throw new Error(`unknown AutoEye page ${page}`);
      this.page = page;
      this.params = params;
      const keys = { watch_id: 'watchId', incident_id: 'incidentId', case_id: 'caseId', sighting_id: 'sightingId', escalation_id: 'escalationId', draft_id: 'draftId', draft_version: 'draftVersion' };
      for (const [snake, camel] of Object.entries(keys)) {
        if (camel in params) this[camel] = params[camel];
        else if (snake in params) this[camel] = params[snake];
      }
      const url = new URL(location.href);
      url.searchParams.set('autoeye', page === 'home' ? '1' : page);
      history.replaceState(history.state, '', url.pathname + url.search);
    },
    focus(point, options) {
      this.point = point;
      return map.focus(point, options);
    },
    draw(layerId, geojson) {
      map.draw(layerId, geojson);
    },
    onPick(fn) {
      return map.onPick(fn);
    },
    onEvent(name, fn) {
      if (!eventListeners.has(name)) eventListeners.set(name, new Set());
      eventListeners.get(name).add(fn);
      return () => eventListeners.get(name)?.delete(fn);
    },
  },
});
