import { describe, it, expect } from 'vitest'
import { getPoDisplayData, getRunOutcomeFeedback } from '../src/runUtils.js'

describe('getPoDisplayData', () => {
  it('handles null / undefined PO gracefully with informative empty state', () => {
    const res = getPoDisplayData(null, { po_number: 'PO-9999' })
    expect(res.hasPo).toBe(false)
    expect(res.emptyMessage).toBe('No purchase order matched for this invoice.')
    expect(res.poNumber).toBe('PO-9999')
  })

  it('normalizes backend PO format ({ number, total, approved_to_date, inferred })', () => {
    const backendPo = {
      number: 'PO-2026-1001',
      total: 12312.0,
      approved_to_date: 0.0,
      inferred: false,
    }
    const res = getPoDisplayData(backendPo, { currency: 'USD' })
    expect(res.hasPo).toBe(true)
    expect(res.poNumber).toBe('PO-2026-1001')
    expect(res.poTotal).toBe(12312.0)
    expect(res.currency).toBe('USD')
    expect(res.inferred).toBe(false)
  })

  it('normalizes legacy PO format ({ po_number, amount, status, lines })', () => {
    const legacyPo = {
      po_number: 'PO-2026-1002',
      amount: 5000.0,
      currency: 'EUR',
      status: 'Open',
      lines: [{ description: 'Item 1', qty: 2, unit_price: 2500 }],
    }
    const res = getPoDisplayData(legacyPo, {})
    expect(res.hasPo).toBe(true)
    expect(res.poNumber).toBe('PO-2026-1002')
    expect(res.poTotal).toBe(5000.0)
    expect(res.currency).toBe('EUR')
    expect(res.lines.length).toBe(1)
  })
})

describe('getRunOutcomeFeedback', () => {
  it('returns decision only when run was previously processing (live)', () => {
    expect(getRunOutcomeFeedback('APPROVE', true)).toBe('APPROVE')
    expect(getRunOutcomeFeedback('APPROVE', false)).toBe(null)
  })

  it('returns null if decision is missing', () => {
    expect(getRunOutcomeFeedback(null, true)).toBe(null)
  })
})
