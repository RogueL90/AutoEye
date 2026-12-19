import { reactive } from 'vue'
const bus = new EventTarget()
const store = reactive({
  mode: 'live',
  localWorkspace: true,
  page: 'recovery',
  caseId: null,
  sightingId: null,
  point: null,
  layers: {},
  target: null,
  go(page, { caseId = null, sightingId = null } = {}) {
    Object.assign(store, { page, caseId, sightingId, target: null })
  },
  draw(layer, features) {
    store.layers[layer] = features
  },
  focus(point, options) {
    store.target = point
    options.onArrive?.()
  },
  onEvent(name, fn) {
    bus.addEventListener(name, fn)
    return () => bus.removeEventListener(name, fn)
  },
})
export const useAutoEye = () => store
export function connect() {
  const source = new EventSource('/ae/v1/events')
  source.onmessage = ({ data }) => {
    const event = JSON.parse(data)
    if (event.name === 'session.expired') window.dispatchEvent(new Event('autoeye-signout'))
    else bus.dispatchEvent(new CustomEvent(event.name, { detail: event.data }))
  }
  return () => source.close()
}
