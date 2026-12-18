// AutoEye owner API client. Same origin; Vite proxies /ae/v1 to FastAPI.

const PREFIX = '/ae/v1';
let csrf = null;

export function setCsrf(value) {
  csrf = value;
}

export class ApiError extends Error {
  constructor({ code, message, retryable, fields, request_id }, status) {
    super(message || code || 'Request failed');
    this.code = code || 'error';
    this.status = status;
    this.retryable = Boolean(retryable);
    this.fields = fields || null;
    this.requestId = request_id || null;
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * request('parking/compare?lat=..', {method, body, key, signal})
 * Writes carry X-CSRF-Token and an Idempotency-Key (reuse `key` to retry safely).
 * Transient GETs and keyed writes retry after 1, 2 and 4 s with jitter.
 */
export async function request(path, { method = 'GET', body, key, signal, retries = 3 } = {}) {
  const url = `${PREFIX}/${String(path).replace(/^\//, '')}`;
  const headers = {};
  const write = method !== 'GET' && method !== 'HEAD';
  if (write) {
    if (csrf) headers['X-CSRF-Token'] = csrf;
    headers['Idempotency-Key'] = key || crypto.randomUUID();
  }
  let payload = body;
  if (body !== undefined && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  for (let attempt = 0; ; attempt += 1) {
    let response;
    try {
      response = await fetch(url, { method, headers, body: payload, signal, credentials: 'same-origin' });
    } catch (err) {
      if (signal?.aborted || attempt >= retries) throw new ApiError({ code: 'network', message: 'AutoEye host is unreachable.', retryable: true }, 0);
      await sleep(2 ** attempt * 1000 + Math.random() * 250);
      continue;
    }
    if (response.status === 204) return null;
    const type = response.headers.get('content-type') || '';
    const data = type.includes('application/json') ? await response.json() : await response.text();
    if (response.ok) return data;
    const err = new ApiError(data?.error || { code: 'http_' + response.status, message: String(data).slice(0, 200) }, response.status);
    const transient = err.retryable && (method === 'GET' || headers['Idempotency-Key']) && response.status !== 429;
    if (!transient || attempt >= retries) throw err;
    await sleep(2 ** attempt * 1000 + Math.random() * 250);
  }
}

export const contentUrl = (id) => `${PREFIX}/media/${encodeURIComponent(id)}/content`;
export const previewUrl = (id) => `${PREFIX}/cameras/${encodeURIComponent(id)}/preview`;

/**
 * Owner event stream. handler(event) gets {seq,name,entity_id,trace_id,at,data}.
 * Dedupes by seq, resumes after reconnect, and reports connection state via
 * onState('live'|'disconnected'). Returns a dispose function.
 */
export function subscribe(handler, { onState } = {}) {
  let last = 0;
  let source = null;
  let closed = false;
  let retry = null;
  const open = () => {
    if (closed) return;
    source = new EventSource(`${PREFIX}/events?after=${last}`, { withCredentials: true });
    source.onopen = () => onState?.('live');
    source.onmessage = (msg) => {
      let event;
      try {
        event = JSON.parse(msg.data);
      } catch {
        return;
      }
      if (event.seq <= last && event.name !== 'resync') return;
      last = Math.max(last, event.seq);
      handler(event);
    };
    source.onerror = () => {
      onState?.('disconnected');
      source.close();
      clearTimeout(retry);
      retry = setTimeout(open, 3000);
    };
  };
  open();
  return () => {
    closed = true;
    clearTimeout(retry);
    source?.close();
  };
}
