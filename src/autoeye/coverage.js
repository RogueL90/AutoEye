// Red map zones for the ground cameras watch.
//   Monitored: a calibrated team camera footprint (solid red).
//   Estimated: an uncalibrated footprint, or a public camera's view cone built
//   from its catalog heading, field of view and range (faint red, dashed edge).

import { request } from './client.js';
import * as map from './map.js';

let catalog = null; // public camera catalog, fetched once per page

export async function publicCameras() {
  if (!catalog) {
    try {
      const r = await fetch('/api/cctv/sources', { cache: 'no-store' });
      catalog = r.ok ? (await r.json()).sources.filter((c) => Number.isFinite(c.lat) && Number.isFinite(c.lon)) : [];
    } catch {
      catalog = [];
    }
  }
  return catalog;
}

export function metersBetween(a, b) {
  const r = Math.PI / 180;
  const x = (b.lon - a.lon) * r * Math.cos(((a.lat + b.lat) / 2) * r);
  const y = (b.lat - a.lat) * r;
  return Math.sqrt(x * x + y * y) * 6371000;
}

/** Closed [lon, lat] ring for a view cone: apex at the camera, arc at `range` metres. */
export function cone({ lat, lon }, headingDeg, fovDeg = 60, range = 150, steps = 12) {
  const mLat = 111320;
  const mLon = 111320 * Math.cos((lat * Math.PI) / 180);
  const ring = [[lon, lat]];
  const half = Math.min(Math.max(fovDeg, 10), 360) / 2;
  for (let i = 0; i <= steps; i += 1) {
    const b = ((headingDeg - half + (2 * half * i) / steps) * Math.PI) / 180;
    ring.push([lon + (Math.sin(b) * range) / mLon, lat + (Math.cos(b) * range) / mLat]);
  }
  ring.push([lon, lat]);
  return ring;
}

/** GeoJSON zones for team cameras plus public cameras within `radiusM` of `center`. */
export async function coverageZones(center, radiusM = 1500) {
  const features = [];
  const team = await request('cameras?limit=100').then((p) => p.items).catch(() => []);
  for (const c of team) {
    if (!c.footprint) continue;
    features.push({ type: 'Feature', geometry: c.footprint, properties: { id: c.id, estimated: Boolean(c.estimated) } });
  }
  for (const c of await publicCameras()) {
    if (metersBetween(center, c) > radiusM) continue;
    const range = Math.min(Number(c.rangeM) || 150, 300);
    // Unknown direction: a small circle around the camera instead of a cone.
    const ring = Number.isFinite(c.headingDeg)
      ? cone(c, c.headingDeg, Number(c.fovDeg) || 60, range)
      : cone(c, 0, 360, Math.min(range, 90), 32).slice(1, -1); // arc only; its ends coincide
    features.push({
      type: 'Feature',
      geometry: { type: 'Polygon', coordinates: [ring] },
      properties: { id: 'cctv:' + c.id, estimated: true },
    });
  }
  return { type: 'FeatureCollection', features };
}

export async function drawCoverage(center, radiusM) {
  map.draw('coverage', await coverageZones(center, radiusM));
}

export const clearCoverage = () => map.clear('coverage');
