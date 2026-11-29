/**
 * Helper to determine section visibility and fallback reasons for RunPage.
 * Pure logic — easy to test and verify.
 */

export function getPoDisplayData(po, invoice) {
  if (!po) {
    return {
      hasPo: false,
      emptyMessage: 'No purchase order matched for this invoice.',
      poNumber: invoice?.po_number || null,
      poTotal: null,
      inferred: invoice?.po_inferred || false,
      approvedToDate: 0,
      lines: [],
    }
  }

  const poNumber = po.po_number || po.number || invoice?.po_number || 'Unknown PO'
  const poTotal = po.amount != null ? po.amount : po.total != null ? po.total : null
  const currency = po.currency || invoice?.currency || 'USD'
  const description = po.description || null
  const vendor = po.vendor_id || invoice?.vendor_id || null
  const status = po.status || 'Active'
  const issuedDate = po.issued_date || null
  const approvedToDate = po.approved_to_date || 0
  const lines = po.lines || []
  const inferred = po.inferred ?? invoice?.po_inferred ?? false

  return {
    hasPo: true,
    poNumber,
    poTotal,
    currency,
    description,
    vendor,
    status,
    issuedDate,
    approvedToDate,
    lines,
    inferred,
  }
}

export function getRunOutcomeFeedback(decision, wasProcessing) {
  // If we just completed a live run (wasProcessing -> finished)
  if (!wasProcessing || !decision) return null
  return decision
}
