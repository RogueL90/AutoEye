// AutoEye layers on the existing God's Eye View Cesium viewer.
// One CustomDataSource per stable key; replacing a layer never touches others.

import * as Cesium from 'cesium';

export const LAYER_KEYS = ['coverage', 'report_grid', 'coverage_grid', 'lots', 'spaces', 'cameras', 'area', 'sightings', 'comparison'];

const COLORS = {
  coverage: Cesium.Color.fromCssColorString('#3b82f6'),
  incident: Cesium.Color.fromCssColorString('#f59e0b'),
  you: Cesium.Color.fromCssColorString('#22c55e'),
  observed: Cesium.Color.fromCssColorString('#ef4444'),
  area: Cesium.Color.fromCssColorString('#a855f7'),
  neutral: Cesium.Color.WHITE,
};

let viewer = null;
const sources = new Map();
const pickHandlers = new Set();
let pickHandler = null;
let flightToken = 0;

export function attach(v) {
  viewer = v;
  if (!viewer || pickHandler) return;
  pickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
  pickHandler.setInputAction((movement) => {
    const picked = viewer.scene.pick(movement.position);
    const entity = picked?.id;
    const id = entity?.properties?.ae_id?.getValue?.();
    if (id) {
      pickHandlers.forEach((fn) => fn({ layer: entity.properties.ae_layer.getValue(), id }));
      return;
    }
    const cartesian = viewer.scene.pickPosition?.(movement.position) || viewer.camera.pickEllipsoid(movement.position);
    if (!cartesian) return;
    const c = Cesium.Cartographic.fromCartesian(cartesian);
    const point = { lat: Cesium.Math.toDegrees(c.latitude), lon: Cesium.Math.toDegrees(c.longitude) };
    pickHandlers.forEach((fn) => fn({ layer: null, point }));
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK);
}

export function detach() {
  for (const ds of sources.values()) viewer?.dataSources.remove(ds, true);
  sources.clear();
  pickHandler?.destroy();
  pickHandler = null;
  pickHandlers.clear();
  viewer = null;
}

export const hasViewer = () => Boolean(viewer);

export function onPick(fn) {
  pickHandlers.add(fn);
  return () => pickHandlers.delete(fn);
}

function source(key) {
  let ds = sources.get(key);
  if (!ds) {
    ds = new Cesium.CustomDataSource(`autoeye:${key}`);
    sources.set(key, ds);
    viewer?.dataSources.add(ds);
  }
  return ds;
}

const validPoint = (p) => p && Number.isFinite(p.lat) && Number.isFinite(p.lon) && Math.abs(p.lat) <= 90 && Math.abs(p.lon) <= 180;

function ringToPositions(ring) {
  return Cesium.Cartesian3.fromDegreesArray(ring.flatMap(([lon, lat]) => [lon, lat]));
}

function styleFor(layer, props) {
  if (layer === 'coverage') {
    return props.estimated
      ? { fill: COLORS.observed.withAlpha(0.22), outline: COLORS.observed.withAlpha(0.85) }
      : { fill: COLORS.observed.withAlpha(0.5), outline: COLORS.observed };
  }
  if (layer === 'area') return { fill: COLORS.area.withAlpha(0.12), outline: COLORS.area };
  if (layer === 'report_grid') {
    const n = Number(props.report_count || 0);
    return { fill: COLORS.incident.withAlpha(Math.min(0.5, 0.05 + n * 0.04)), outline: COLORS.incident.withAlpha(0.6) };
  }
  if (layer === 'coverage_grid' || layer === 'spaces') {
    const pct = props.visible === false ? 0 : Number(props.coverage_pct ?? (props.visible ? 100 : 0));
    return { fill: COLORS.coverage.withAlpha(0.1 + (pct / 100) * 0.45), outline: COLORS.coverage };
  }
  return { fill: COLORS.neutral.withAlpha(0.15), outline: COLORS.neutral };
}

/** Replace one layer with a GeoJSON FeatureCollection ([lon, lat] coordinates). */
export function draw(layer, geojson) {
  if (!viewer) return;
  const ds = source(layer);
  ds.entities.removeAll();
  for (const feature of geojson?.features || []) {
    const props = feature.properties || {};
    const geom = feature.geometry;
    if (!geom) continue;
    const base = {
      properties: { ae_id: props.id || props.cell_id || props.lot_id || '', ae_layer: layer, ...props },
      description: props.label || props.name || '',
    };
    if (geom.type === 'Point') {
      const [lon, lat] = geom.coordinates;
      if (!validPoint({ lat, lon })) continue;
      const color = props.color ? Cesium.Color.fromCssColorString(props.color) : layer === 'cameras' ? COLORS.coverage : COLORS.incident;
      if (props.radius_m) {
        ds.entities.add({
          ...base,
          position: Cesium.Cartesian3.fromDegrees(lon, lat),
          ellipse: { semiMajorAxis: props.radius_m, semiMinorAxis: props.radius_m, material: color.withAlpha(0.12), outline: false, classificationType: Cesium.ClassificationType.BOTH },
        });
      }
      ds.entities.add({
        ...base,
        position: Cesium.Cartesian3.fromDegrees(lon, lat),
        point: { pixelSize: props.size || 12, color, outlineColor: Cesium.Color.BLACK, outlineWidth: 2, heightReference: Cesium.HeightReference.CLAMP_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY },
        label: props.label
          ? { text: props.label, font: '600 13px system-ui, sans-serif', fillColor: Cesium.Color.WHITE, outlineColor: Cesium.Color.BLACK, outlineWidth: 3, style: Cesium.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new Cesium.Cartesian2(0, -22), heightReference: Cesium.HeightReference.CLAMP_TO_GROUND, disableDepthTestDistance: Number.POSITIVE_INFINITY, showBackground: true, backgroundColor: Cesium.Color.BLACK.withAlpha(0.55) }
          : undefined,
      });
    } else if (geom.type === 'Polygon' || geom.type === 'MultiPolygon') {
      const polys = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
      const { fill, outline } = styleFor(layer, props);
      for (const rings of polys) {
        ds.entities.add({
          ...base,
          polygon: {
            hierarchy: new Cesium.PolygonHierarchy(ringToPositions(rings[0]), rings.slice(1).map((r) => new Cesium.PolygonHierarchy(ringToPositions(r)))),
            material: fill,
            classificationType: Cesium.ClassificationType.BOTH,
          },
          polyline: { positions: ringToPositions(rings[0]), width: props.estimated ? 1.5 : 2.5, material: props.estimated ? new Cesium.PolylineDashMaterialProperty({ color: outline }) : outline, clampToGround: true },
        });
      }
    } else if (geom.type === 'LineString') {
      ds.entities.add({ ...base, polyline: { positions: ringToPositions(geom.coordinates), width: 2, material: new Cesium.PolylineDashMaterialProperty({ color: COLORS.neutral }), clampToGround: true } });
    }
  }
  viewer.scene.requestRender?.();
}

export function clear(layer) {
  sources.get(layer)?.entities.removeAll();
  viewer?.scene.requestRender?.();
}

export function clearPrivate() {
  for (const key of ['sightings', 'area', 'comparison', 'spaces']) clear(key);
}

/** Straight-line geodesic distance in metres. */
export function distanceM(a, b) {
  const g = new Cesium.EllipsoidGeodesic(Cesium.Cartographic.fromDegrees(a.lon, a.lat), Cesium.Cartographic.fromDegrees(b.lon, b.lat));
  return g.surfaceDistance;
}

const reducedMotion = () => globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/**
 * focus(point, {from, onArrive, reduced, height})
 * With `from`: frame both endpoints for ~1 s, then an oblique ~1.8 s flight to `point`.
 * Without: a single oblique flight. Newer calls cancel older flights.
 * Returns a cancel function. Never draws a route between the points.
 */
export function focus(point, { from = null, onArrive, reduced = reducedMotion(), height = 450 } = {}) {
  if (!viewer || !validPoint(point)) return () => {};
  const token = ++flightToken;
  const camera = viewer.camera;
  const target = Cesium.Cartesian3.fromDegrees(point.lon, point.lat - 0.0032, height);
  const orientation = { heading: 0, pitch: Cesium.Math.toRadians(-35), roll: 0 };
  const arrive = () => token === flightToken && onArrive?.();
  if (reduced) {
    camera.setView({ destination: target, orientation });
    arrive();
    return () => {};
  }
  const flyToPoint = () => {
    if (token !== flightToken) return;
    camera.flyTo({ destination: target, orientation, duration: 1.8, complete: arrive, cancel: () => {} });
  };
  if (from && validPoint(from)) {
    const rect = Cesium.Rectangle.fromDegrees(
      Math.min(from.lon, point.lon) - 0.004, Math.min(from.lat, point.lat) - 0.004,
      Math.max(from.lon, point.lon) + 0.004, Math.max(from.lat, point.lat) + 0.004,
    );
    camera.flyTo({ destination: rect, duration: 1.0, complete: () => setTimeout(flyToPoint, 350), cancel: () => {} });
  } else {
    flyToPoint();
  }
  return () => {
    if (token === flightToken) {
      flightToken += 1;
      camera.cancelFlight();
    }
  };
}

export function skipFlight() {
  flightToken += 1;
  viewer?.camera.completeFlight();
}

export function overview(point, height = 1600) {
  if (!viewer || !validPoint(point)) return;
  viewer.camera.flyTo({
    destination: Cesium.Cartesian3.fromDegrees(point.lon, point.lat - 0.012, height),
    orientation: { heading: 0, pitch: Cesium.Math.toRadians(-50), roll: 0 },
    duration: reducedMotion() ? 0 : 1.6,
  });
}

/** Fly so every point is in view, looking down at `pitchDeg`, with at least `minRange` metres of distance. */
export function frame(points, { pitchDeg = -45, minRange = 250, pad = 2.2 } = {}) {
  const valid = (points || []).filter(validPoint);
  if (!viewer || !valid.length) return;
  const sphere = Cesium.BoundingSphere.fromPoints(valid.map((p) => Cesium.Cartesian3.fromDegrees(p.lon, p.lat)));
  const range = Math.max(minRange, sphere.radius * pad);
  viewer.camera.flyToBoundingSphere(sphere, {
    offset: new Cesium.HeadingPitchRange(0, Cesium.Math.toRadians(pitchDeg), range),
    duration: reducedMotion() ? 0 : 1.6,
  });
}
