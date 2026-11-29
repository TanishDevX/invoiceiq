// API fetch wrapper & comprehensive response normalizers

const BASE = ''  // same-origin; Vite proxies /api -> http://127.0.0.1:8000

async function request(path, options = {}) {
  const res = await fetch(BASE + path, options)
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      const rawDetail = body.detail || body.message
      if (typeof rawDetail === 'string') {
        detail = rawDetail
      } else if (Array.isArray(rawDetail)) {
        detail = rawDetail.map(d => d.msg || d.message || JSON.stringify(d)).join('; ')
      } else if (rawDetail && typeof rawDetail === 'object') {
        detail = rawDetail.error || rawDetail.message || JSON.stringify(rawDetail)
      }
    } catch (_) {}
    throw new Error(detail)
  }
  if (res.status === 204) return null
  return res.json()
}

export function ensureUtcIso(ts) {
  if (!ts || typeof ts !== 'string') return ts || null
  const s = ts.trim()
  if (!s) return null
  if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(s) && !/(Z|[+-]\d{2}:?\d{2})$/i.test(s)) {
    return s.replace(' ', 'T') + 'Z'
  }
  return s
}

/**
 * Normalizes a single invoice object ensuring all required UI properties exist
 * and numbers are finite numbers.
 */
export function normalizeInvoice(raw) {
  if (!raw || typeof raw !== 'object') return null

  // Normalize PO shape
  let po = null
  if (raw.po && typeof raw.po === 'object') {
    po = {
      number: raw.po.number || raw.po.po_number || raw.po_number || null,
      po_number: raw.po.po_number || raw.po.number || raw.po_number || null,
      total: Number.isFinite(Number(raw.po.total)) ? Number(raw.po.total) : (Number.isFinite(Number(raw.po.amount)) ? Number(raw.po.amount) : null),
      amount: Number.isFinite(Number(raw.po.amount)) ? Number(raw.po.amount) : (Number.isFinite(Number(raw.po.total)) ? Number(raw.po.total) : null),
      approved_to_date: Number.isFinite(Number(raw.po.approved_to_date)) ? Number(raw.po.approved_to_date) : 0,
      inferred: Boolean(raw.po.inferred ?? raw.po_inferred),
      status: raw.po.status || 'Active',
      description: raw.po.description || null,
      vendor_id: raw.po.vendor_id || raw.vendor_id || null,
      issued_date: raw.po.issued_date || null,
      currency: raw.po.currency || raw.currency || 'USD',
      lines: Array.isArray(raw.po.lines) ? raw.po.lines : [],
    }
  }

  // Normalize extracted fields
  const extracted = raw.extracted && typeof raw.extracted === 'object' ? raw.extracted : {}
  const checks = Array.isArray(raw.checks) ? raw.checks.map(c => ({
    ...c,
    status: c.status || 'pass',
    code: c.code || null,
    message: c.message || '',
    detail: c.detail || c.details || {},
    details: c.details || c.detail || {},
  })) : []

  const reasons = Array.isArray(raw.reasons) ? raw.reasons : []

  return {
    id: raw.id || '',
    filename: raw.filename || 'invoice.pdf',
    file_hash: raw.file_hash || null,
    status: raw.status || 'queued',
    decision: raw.decision || null,
    final_status: raw.final_status || null,
    vendor_id: raw.vendor_id || null,
    vendor_name: raw.vendor_name || extracted.vendor_name || null,
    po_number: raw.po_number || (po ? po.number : null),
    po,
    po_inferred: Boolean(raw.po_inferred ?? (po ? po.inferred : false)),
    duplicate_of: raw.duplicate_of || null,
    duplicate_of_id: raw.duplicate_of_id || (raw.duplicate_of ? raw.duplicate_of.id : null),
    invoice_number: raw.invoice_number || extracted.invoice_number || null,
    invoice_number_norm: raw.invoice_number_norm || null,
    invoice_date: raw.invoice_date || extracted.invoice_date || null,
    currency: raw.currency || extracted.currency || 'USD',
    total: Number.isFinite(Number(raw.total)) ? Number(raw.total) : (Number.isFinite(Number(extracted.total)) ? Number(extracted.total) : null),
    extracted: {
      ...extracted,
      invoice_number: extracted.invoice_number || raw.invoice_number || null,
      invoice_date: extracted.invoice_date || raw.invoice_date || null,
      due_date: extracted.due_date || null,
      po_reference: extracted.po_reference || raw.po_number || null,
      vendor_name: extracted.vendor_name || raw.vendor_id || null,
      vendor_tax_id: extracted.vendor_tax_id || null,
      currency: extracted.currency || raw.currency || 'USD',
      subtotal: Number.isFinite(Number(extracted.subtotal)) ? Number(extracted.subtotal) : null,
      tax: Number.isFinite(Number(extracted.tax)) ? Number(extracted.tax) : null,
      total: Number.isFinite(Number(extracted.total)) ? Number(extracted.total) : (Number.isFinite(Number(raw.total)) ? Number(raw.total) : null),
      payment_terms: extracted.payment_terms || null,
      confidence_scores: extracted.confidence_scores || {},
      line_items: Array.isArray(extracted.line_items) ? extracted.line_items : [],
    },
    checks,
    reasons,
    explanation: raw.explanation || null,
    explanation_source: raw.explanation_source || null,
    email_draft: raw.email_draft || null,
    error: raw.error || null,
    reviewed_by: raw.reviewed_by || null,
    reviewed_at: ensureUtcIso(raw.reviewed_at),
    review_action: raw.review_action || null,
    review_note: raw.review_note || null,
    events_count: Number(raw.events_count) || 0,
    created_at: ensureUtcIso(raw.created_at),
    finished_at: ensureUtcIso(raw.finished_at),
    processing_ms: Number.isFinite(Number(raw.processing_ms)) ? Number(raw.processing_ms) : null,
  }
}

/**
 * Normalizes an event item from GET /api/invoices/{id}/events
 */
export function normalizeEvent(ev) {
  if (!ev || typeof ev !== 'object') return null
  return {
    id: ev.id || String(ev.seq || Math.random()),
    seq: Number.isFinite(Number(ev.seq)) ? Number(ev.seq) : 0,
    stage: ev.stage || '',
    status: ev.status || 'pending',
    message: ev.message || '',
    detail: ev.detail || ev.details || null,
    details: ev.details || ev.detail || null,
    started_at: ensureUtcIso(ev.started_at || ev.created_at),
    ended_at: ensureUtcIso(ev.ended_at || ev.created_at),
    created_at: ensureUtcIso(ev.created_at || ev.started_at),
  }
}

/**
 * Normalizes a human review history item (from /api/reviews or dashboard recent_reviews)
 */
export function normalizeReview(item) {
  if (!item || typeof item !== 'object') return null
  const rawAction = (item.review_action || '').toString().trim().toUpperCase()
  const reviewAction = rawAction === 'APPROVE' || rawAction === 'APPROVED' ? 'APPROVED' : (rawAction === 'REJECT' || rawAction === 'REJECTED' ? 'REJECTED' : null)
  return {
    id: item.id || '',
    filename: item.filename || 'invoice.pdf',
    po_number: item.po_number || null,
    invoice_number: item.invoice_number || null,
    vendor_id: item.vendor_id || null,
    vendor_name: item.vendor_name || item.vendor_id || 'Unknown Vendor',
    total: Number.isFinite(Number(item.total)) ? Number(item.total) : null,
    currency: item.currency || 'USD',
    machine_decision: item.machine_decision || item.decision || null,
    review_action: reviewAction,
    reviewed_by: item.reviewed_by || null,
    review_note: item.review_note || null,
    reviewed_at: ensureUtcIso(item.reviewed_at),
  }
}

/**
 * Normalizes the dashboard summary response
 */
export function normalizeDashboard(raw) {
  const d = raw && typeof raw === 'object' ? raw : {}

  const byDecision = {
    APPROVE: Number(d.by_decision?.APPROVE ?? d.decisions?.APPROVE ?? 0),
    REVIEW: Number(d.by_decision?.REVIEW ?? d.decisions?.REVIEW ?? 0),
    HOLD: Number(d.by_decision?.HOLD ?? d.decisions?.HOLD ?? 0),
    REJECT: Number(d.by_decision?.REJECT ?? d.decisions?.REJECT ?? 0),
  }

  const rawOutcome = d.by_outcome || d.by_final_status || {}
  const byOutcome = {
    APPROVED: Number(rawOutcome.APPROVED ?? byDecision.APPROVE ?? 0),
    PENDING_REVIEW: Number(rawOutcome.PENDING_REVIEW ?? byDecision.REVIEW ?? 0),
    ON_HOLD: Number(rawOutcome.ON_HOLD ?? byDecision.HOLD ?? 0),
    REJECTED: Number(rawOutcome.REJECTED ?? byDecision.REJECT ?? 0),
  }

  const rawAmountOutcome = d.total_amount_by_outcome || {}
  const totalAmountByOutcome = {
    APPROVED: Number(rawAmountOutcome.APPROVED ?? d.approved_total ?? d.total_amount_by_decision?.APPROVE ?? 0),
    PENDING_REVIEW: Number(rawAmountOutcome.PENDING_REVIEW ?? d.total_amount_by_decision?.REVIEW ?? 0),
    ON_HOLD: Number(rawAmountOutcome.ON_HOLD ?? d.total_amount_by_decision?.HOLD ?? 0),
    REJECTED: Number(rawAmountOutcome.REJECTED ?? d.total_amount_by_decision?.REJECT ?? 0),
  }

  const totalInvoices = Number.isFinite(Number(d.total_invoices)) ? Number(d.total_invoices) : 0

  // Auto approve rate (machine-only): backend returns 0.0 - 1.0 (float) or percentage
  let touchlessRate = 0
  if (d.touchless_rate != null && Number.isFinite(Number(d.touchless_rate))) {
    touchlessRate = Number(d.touchless_rate)
  } else if (d.auto_approve_rate != null && Number.isFinite(Number(d.auto_approve_rate))) {
    const rawRate = Number(d.auto_approve_rate)
    touchlessRate = rawRate <= 1.0 ? Math.round(rawRate * 100) : Math.round(rawRate)
  } else if (totalInvoices > 0) {
    touchlessRate = Math.round((byDecision.APPROVE / totalInvoices) * 100)
  }

  // Effective approval rate (final outcome APPROVED / total)
  let effectiveApprovalPct = 0
  if (d.effective_approval_rate != null && Number.isFinite(Number(d.effective_approval_rate))) {
    const rawEff = Number(d.effective_approval_rate)
    effectiveApprovalPct = rawEff <= 1.0 ? Math.round(rawEff * 100) : Math.round(rawEff)
  } else if (totalInvoices > 0) {
    effectiveApprovalPct = Math.round((byOutcome.APPROVED / totalInvoices) * 100)
  }

  // Approved total dollars (reflects human-approved invoices)
  const approvedTotal = Number.isFinite(totalAmountByOutcome.APPROVED) ? totalAmountByOutcome.APPROVED : 0

  // Avg processing duration ms
  let avgProcessingMs = 0
  if (d.avg_processing_time_ms != null && Number.isFinite(Number(d.avg_processing_time_ms))) {
    avgProcessingMs = Number(d.avg_processing_time_ms)
  } else if (d.avg_processing_ms != null && Number.isFinite(Number(d.avg_processing_ms))) {
    avgProcessingMs = Number(d.avg_processing_ms)
  }

  // Human review breakdown
  const human = {
    pending_review: Number(d.human?.pending_review ?? d.pending_review_count ?? byOutcome.PENDING_REVIEW ?? 0),
    reviewed_approved: Number(d.human?.reviewed_approved ?? 0),
    reviewed_rejected: Number(d.human?.reviewed_rejected ?? 0),
    total_reviewed: Number(d.human?.total_reviewed ?? ((Number(d.human?.reviewed_approved) || 0) + (Number(d.human?.reviewed_rejected) || 0))),
  }

  // Amounts breakdown
  const amounts = {
    auto_approved_amount: Number(d.amounts?.auto_approved_amount ?? d.total_amount_by_decision?.APPROVE ?? 0),
    human_approved_amount: Number(d.amounts?.human_approved_amount ?? 0),
  }

  // Reasons breakdown for chart
  const reasonsBreakdown = {}
  if (d.reasons_breakdown && typeof d.reasons_breakdown === 'object') {
    Object.entries(d.reasons_breakdown).forEach(([k, v]) => {
      reasonsBreakdown[k] = Number(v) || 0
    })
  } else if (Array.isArray(d.top_reasons)) {
    d.top_reasons.forEach(r => {
      if (r && r.code) reasonsBreakdown[r.code] = Number(r.count) || 0
    })
  }

  const recentReviews = Array.isArray(d.recent_reviews)
    ? d.recent_reviews.map(normalizeReview).filter(Boolean)
    : []

  return {
    total_invoices: totalInvoices,
    by_decision: byDecision,
    decisions: byDecision,
    by_outcome: byOutcome,
    by_final_status: byOutcome,
    total_amount_by_outcome: totalAmountByOutcome,
    human,
    amounts,
    touchless_rate: touchlessRate,
    auto_approve_rate: totalInvoices > 0 ? touchlessRate / 100 : 0,
    effective_approval_rate: totalInvoices > 0 ? effectiveApprovalPct / 100 : 0,
    effective_approval_pct: effectiveApprovalPct,
    approved_total: approvedTotal,
    avg_processing_time_ms: avgProcessingMs,
    avg_processing_ms: avgProcessingMs,
    pending_review_count: human.pending_review,
    human_overrides: Number(d.human_overrides) || 0,
    reasons_breakdown: reasonsBreakdown,
    recent_invoices: Array.isArray(d.recent_invoices) ? d.recent_invoices.map(normalizeInvoice) : [],
    recent_reviews: recentReviews,
  }
}

/**
 * Normalizes a review item
 */
export function normalizeReviewItem(item) {
  return normalizeInvoice(item)
}

// ---------------------------------------------------------
// API Methods with Integrated Normalization
// ---------------------------------------------------------

export async function getHealth() {
  return request('/api/health')
}

export async function getMeta() {
  return request('/api/meta')
}

export async function getSamples() {
  return request('/api/samples')
}

export async function getInvoices(params = {}) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') q.set(k, v)
  }
  const qs = q.toString() ? '?' + q.toString() : ''
  const list = await request(`/api/invoices${qs}`)
  return Array.isArray(list) ? list.map(normalizeInvoice) : []
}

export async function getInvoice(id) {
  const raw = await request(`/api/invoices/${id}`)
  return normalizeInvoice(raw)
}

export async function getInvoiceEvents(id, afterSeq = 0) {
  const res = await request(`/api/invoices/${id}/events?after_seq=${afterSeq}`)
  return {
    invoice_id: res?.invoice_id || id,
    status: res?.status || 'queued',
    decision: res?.decision || null,
    events: Array.isArray(res?.events) ? res.events.map(normalizeEvent) : [],
  }
}

export async function uploadInvoice(file) {
  const fd = new FormData()
  fd.append('file', file)
  return request('/api/invoices', { method: 'POST', body: fd })
}

export async function processSample(filename) {
  return request(`/api/samples/${encodeURIComponent(filename)}/process`, { method: 'POST' })
}

export async function getDashboard() {
  const raw = await request('/api/dashboard/summary')
  return normalizeDashboard(raw)
}

export async function getReviews(params = {}) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') q.set(k, v)
  }
  const qs = q.toString() ? '?' + q.toString() : ''
  const res = await request(`/api/reviews${qs}`)
  const items = Array.isArray(res?.items) ? res.items.map(normalizeReview).filter(Boolean) : []
  return {
    items,
    total: Number.isFinite(Number(res?.total)) ? Number(res.total) : items.length,
  }
}

export async function reviewInvoice(id, payload = {}) {
  const action = typeof payload === 'string' ? payload : payload.action
  const note = typeof payload === 'object' && payload.note ? String(payload.note).trim() : ''
  const reviewer = typeof payload === 'object' && payload.reviewer ? String(payload.reviewer).trim() : ''

  return request(`/api/invoices/${id}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, note: note || null, reviewer }),
  })
}

export async function adminReset() {
  return request('/api/admin/reset', { method: 'POST' })
}

export function invoiceFileUrl(id) {
  return `/api/invoices/${id}/file`
}
