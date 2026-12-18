import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { request } from '../client.js'
import { useAutoEye } from '../store.js'
import './recovery.css'

const pacific = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Los_Angeles',
  month: 'short',
  day: 'numeric',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  second: '2-digit',
  timeZoneName: 'short',
})
export function when(value, basis) {
  if (!value || basis === 'unknown') return 'Time unknown'
  return (basis === 'received' ? 'Received ' : '') + pacific.format(new Date(value))
}
export const save = (path, body, method = 'POST', key = crypto.randomUUID()) =>
  request(path, { body, method, key })
export async function list(path, signal) {
  let cursor,
    all = []
  do {
    const page = await request(
      path +
        (path.includes('?') ? '&' : '?') +
        'limit=100' +
        (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''),
      { signal },
    )
    all.push(...page.items)
    cursor = page.next_cursor
  } while (cursor)
  return all
}
export function useRefresh(load) {
  const store = useAutoEye(),
    error = ref('')
  let controller,
    interval,
    disposers = []
  async function refresh() {
    controller?.abort()
    const next = new AbortController()
    controller = next
    try {
      const apply = await load(next.signal)
      if (!next.signal.aborted) {
        apply?.()
        error.value = ''
      }
    } catch (err) {
      if (!next.signal.aborted) error.value = err.message
    }
  }
  onMounted(() => {
    refresh()
    interval = setInterval(refresh, 5000)
    disposers = [
      'case.updated',
      'source.updated',
      'alert.created',
      'alert.updated',
      'sighting.created',
      'sighting.reviewed',
      'area.ready',
      'export.ready',
      'export.review',
      'export.blocked',
    ].map((name) => store.onEvent(name, refresh))
  })
  watch(() => [store.caseId, store.sightingId], refresh)
  onBeforeUnmount(() => {
    controller?.abort()
    clearInterval(interval)
    disposers.forEach((fn) => fn?.())
  })
  return { refresh, error }
}
export function pin(point, id, properties = {}) {
  return {
    type: 'Feature',
    id,
    geometry: { type: 'Point', coordinates: [point.lon, point.lat] },
    properties: { id, ...properties },
  }
}
export const collection = (features) => ({ type: 'FeatureCollection', features })
