import { inject } from 'vue';

// A provides its Pinia useAutoEye() store and authenticated client at the shell.
// Components also accept a host prop, useful for previews and integration tests.
export function useParkingHost(explicit) {
  const injected = inject('autoeye-parking', null);
  const host = explicit || injected;
  if (!host?.request || !host?.store)
    throw new Error(
      'Provide autoeye-parking with {store: useAutoEye(), request, contentUrl, previewUrl}.',
    );
  return host;
}
export function cameraPreview(host, id) {
  return (
    host.cameraPreviewUrl?.(id) ||
    `/ae/v1/cameras/${encodeURIComponent(id)}/preview`
  );
}
export function key() {
  return crypto.randomUUID();
}
export const emptyCollection = () => ({
  type: 'FeatureCollection',
  features: [],
});
