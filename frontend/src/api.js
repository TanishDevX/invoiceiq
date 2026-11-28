// API fetch wrapper — surfaces 415/413 messages verbatim

const BASE = ''  // same-origin; Vite proxies /api -> http://127.0.0.1:8000

async function request(path, options = {}) {
  const res = await fetch(BASE + path, options)
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      detail = body.detail || body.message || detail
    } catch (_) {}
    throw new Error(detail)
  }
  if (res.status === 204) return null
  return res.json()
}

export function getHealth() {
  return request('/api/health')
}

export function getMeta() {
  return request('/api/meta')
}

export function getSamples() {
  return request('/api/samples')
}

export function getInvoices(params = {}) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') q.set(k, v)
  }
  const qs = q.toString() ? '?' + q.toString() : ''
  return request(`/api/invoices${qs}`)
}

export function getInvoice(id) {
  return request(`/api/invoices/${id}`)
}

export function getInvoiceEvents(id, afterSeq = 0) {
  return request(`/api/invoices/${id}/events?after_seq=${afterSeq}`)
}

export function uploadInvoice(file) {
  const fd = new FormData()
  fd.append('file', file)
  return request('/api/invoices', { method: 'POST', body: fd })
}

export function processSample(filename) {
  return request(`/api/samples/${encodeURIComponent(filename)}/process`, { method: 'POST' })
}

export function getDashboard() {
  return request('/api/dashboard/summary')
}

export function reviewInvoice(id, action, note = '', reviewer = 'demo-user') {
  return request(`/api/invoices/${id}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, note: note || null, reviewer }),
  })
}

export function adminReset() {
  return request('/api/admin/reset', { method: 'POST' })
}

export function invoiceFileUrl(id) {
  return `/api/invoices/${id}/file`
}
