/**
 * Pure helpers for the Review Centre queue
 */

export function filterReviewItems(invoices) {
  if (!Array.isArray(invoices)) return { pendingReview: [], onHold: [] }

  const pendingReview = invoices.filter(
    inv => inv.final_status === 'PENDING_REVIEW' || (inv.decision === 'REVIEW' && !inv.final_status)
  )

  const onHold = invoices.filter(
    inv => inv.final_status === 'ON_HOLD' || inv.decision === 'HOLD'
  )

  return { pendingReview, onHold }
}
