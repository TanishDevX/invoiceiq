// Formatting helpers

export function formatMoney(amount, currency = 'USD') {
  if (amount == null || isNaN(Number(amount))) return '—'
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      minimumFractionDigits: 2,
    }).format(Number(amount))
  } catch (_) {
    return `${currency || 'USD'} ${Number(amount).toFixed(2)}`
  }
}

export function formatDate(dateStr) {
  if (!dateStr) return '—'
  try {
    const d = new Date(dateStr)
    if (isNaN(d.getTime())) return String(dateStr)
    return d.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })
  } catch (_) {
    return String(dateStr)
  }
}

export function formatDatetime(dateStr) {
  if (!dateStr) return '—'
  try {
    const d = new Date(dateStr)
    if (isNaN(d.getTime())) return String(dateStr)
    return d.toLocaleString('en-US', {
      year: 'numeric', month: 'short', day: 'numeric',
      hour: '2-digit', minute: '2-digit',
    })
  } catch (_) {
    return String(dateStr)
  }
}

export function formatDuration(ms) {
  if (ms == null || isNaN(Number(ms)) || Number(ms) < 0) return '—'
  const val = Number(ms)
  if (val < 1000) return `${Math.round(val)} ms`
  return `${(val / 1000).toFixed(1)} s`
}

export function formatPercent(value, digits = 1) {
  if (value == null || isNaN(Number(value))) return '—'
  return `${Number(value).toFixed(digits)}%`
}

export function formatConfidence(score) {
  if (score == null || isNaN(Number(score))) return '—'
  return `${Math.round(Number(score) * 100)}%`
}

export function timeAgo(dateStr) {
  if (!dateStr) return '—'
  try {
    const d = new Date(dateStr)
    if (isNaN(d.getTime())) return '—'
    const diff = Date.now() - d.getTime()
    if (diff < 0) return 'just now'
    const s = Math.floor(diff / 1000)
    if (s < 60) return `${s}s ago`
    const m = Math.floor(s / 60)
    if (m < 60) return `${m}m ago`
    const h = Math.floor(m / 60)
    if (h < 24) return `${h}h ago`
    return formatDate(dateStr)
  } catch (_) {
    return '—'
  }
}
