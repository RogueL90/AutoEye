const api = '/ae/v1'
let csrf
export const contentUrl = (id) => api + '/media/' + encodeURIComponent(id) + '/content'
export async function request(path, { method = 'GET', body, key, signal } = {}) {
  const headers = { Accept: 'application/json' }
  if (method !== 'GET') {
    if (csrf) headers['X-CSRF-Token'] = csrf
    headers['Idempotency-Key'] = key || crypto.randomUUID()
  }
  if (body !== undefined && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  const response = await fetch(api + path, {
    method,
    body,
    headers,
    signal,
    credentials: 'same-origin',
    cache: 'no-store',
  })
  const result = response.status === 204 ? null : await response.json()
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('autoeye-signout'))
    throw Object.assign(new Error(result?.error?.message || 'Request failed'), result?.error, {
      status: response.status,
    })
  }
  if (path === '/session') csrf = result?.csrf
  return result
}
