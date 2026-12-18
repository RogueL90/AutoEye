// The overlay uses the same renderer entry point as the application scene.
import { loadAutoEyeMap } from '../app/scene.js';

export let attach, detach, draw, clear, clearPrivate, onPick, focus,
  skipFlight, overview, distanceM, hasViewer, LAYER_KEYS;

export async function initialize() {
  const adapter = await loadAutoEyeMap();
  ({ attach, detach, draw, clear, clearPrivate, onPick, focus, skipFlight,
    overview, distanceM, hasViewer, LAYER_KEYS } = adapter);
}
