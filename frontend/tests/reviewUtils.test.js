import { describe, it, expect } from 'vitest'
import { filterReviewItems } from '../src/reviewUtils.js'

describe('filterReviewItems', () => {
  it('correctly partitions invoices into pendingReview and onHold', () => {
    const invoices = [
      { id: '1', decision: 'REVIEW', final_status: 'PENDING_REVIEW' },
      { id: '2', decision: 'APPROVE', final_status: 'APPROVED' },
      { id: '3', decision: 'HOLD', final_status: 'ON_HOLD' },
      { id: '4', decision: 'REJECT', final_status: 'REJECTED' },
      { id: '5', decision: 'REVIEW', final_status: 'APPROVED', reviewed_by: 'alice' }, // human approved
      { id: '6', decision: 'REVIEW', final_status: 'REJECTED', reviewed_by: 'bob' },   // human rejected
    ]

    const { pendingReview, onHold } = filterReviewItems(invoices)

    expect(pendingReview.map(i => i.id)).toEqual(['1'])
    expect(onHold.map(i => i.id)).toEqual(['3'])
  })

  it('handles empty or non-array inputs safely', () => {
    expect(filterReviewItems([])).toEqual({ pendingReview: [], onHold: [] })
    expect(filterReviewItems(null)).toEqual({ pendingReview: [], onHold: [] })
  })
})
