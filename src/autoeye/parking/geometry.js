// Preview coordinates refer to the upright image, never the letterboxed container.
export function imageRect(containerWidth, containerHeight, width, height) {
  if (
    ![containerWidth, containerHeight, width, height].every(
      (n) => Number.isFinite(n) && n > 0,
    )
  )
    return null;
  const scale = Math.min(containerWidth / width, containerHeight / height);
  return {
    x: (containerWidth - width * scale) / 2,
    y: (containerHeight - height * scale) / 2,
    width: width * scale,
    height: height * scale,
  };
}
export function normalizedPoint(x, y, rect) {
  if (
    !rect ||
    x < rect.x ||
    y < rect.y ||
    x > rect.x + rect.width ||
    y > rect.y + rect.height
  )
    return null;
  return [(x - rect.x) / rect.width, (y - rect.y) / rect.height];
}
export function originalOffset(run, seconds) {
  return Math.min(
    run.end_ms,
    Math.max(run.start_ms, run.start_ms + seconds * 1000 * (run.speed || 1)),
  );
}
export function runAt(runs, ms) {
  return runs.find((r) => r.start_ms <= ms && ms < r.end_ms);
}
export function formatDuration(ms) {
  const seconds = Math.max(0, Math.floor((ms || 0) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}
