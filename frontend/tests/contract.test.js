import { describe, it, expect } from 'vitest'
import {
  normalizeInvoice,
  normalizeEvent,
  normalizeDashboard,
  normalizeReview,
  ensureUtcIso,
} from '../src/api.js'
import { timeAgo } from '../src/format.js'

// Import fixtures
import healthFixture from './fixtures/health.json'
import metaFixture from './fixtures/meta.json'
import dashboardFixture from './fixtures/dashboard_summary.json'
import dashboardAfterReviewFixture from './fixtures/dashboard_after_review.json'
import reviewsListFixture from './fixtures/reviews_list.json'
import invoice01Fixture from './fixtures/invoice_01.json'
import invoice02Fixture from './fixtures/invoice_02.json'
import invoice05Fixture from './fixtures/invoice_05.json'
import invoice08Fixture from './fixtures/invoice_08.json'
import events01Fixture from './fixtures/invoice_01_events.json'

describe('API Contract Tests — Response Normalization', () => {
  it('normalizes invoice_01 fixture correctly', () => {
    const inv = normalizeInvoice(invoice01Fixture)
    expect(inv.id).toBe(invoice01Fixture.id)
    expect(inv.decision).toBe('APPROVE')
    expect(inv.total).toBe(12312.0)
    expect(Number.isFinite(inv.total)).toBe(true)

    // PO normalization
    expect(inv.po).not.toBeNull()
    expect(inv.po.number).toBe('PO-2026-1001')
    expect(inv.po.total).toBe(12312.0)
    expect(Number.isFinite(inv.po.total)).toBe(true)
    expect(inv.po.inferred).toBe(false)

    // Extracted fields
    expect(inv.extracted.total).toBe(12312.0)
    expect(Array.isArray(inv.checks)).toBe(true)
    expect(Array.isArray(inv.reasons)).toBe(true)
  })

  it('normalizes invoice_02 fixture (variance review)', () => {
    const inv = normalizeInvoice(invoice02Fixture)
    expect(inv.decision).toBe('REVIEW')
    expect(inv.final_status).toBe('PENDING_REVIEW')
    expect(Array.isArray(inv.reasons)).toBe(true)
  })

  it('normalizes invoice_05 fixture', () => {
    const inv = normalizeInvoice(invoice05Fixture)
    expect(inv.id).toBe(invoice05Fixture.id)
    expect(inv.decision).toBe(invoice05Fixture.decision)
    expect(inv.final_status).toBe(invoice05Fixture.final_status)
  })

  it('normalizes invoice_08 fixture (missing fields hold)', () => {
    const inv = normalizeInvoice(invoice08Fixture)
    expect(inv.decision).toBe('HOLD')
    expect(inv.final_status).toBe('ON_HOLD')
    expect(inv.po).toBeNull() // No PO matched
  })

  it('normalizes events list from invoice_01_events fixture', () => {
    const evs = events01Fixture.events.map(normalizeEvent)
    expect(evs.length).toBe(events01Fixture.events.length)
    evs.forEach(ev => {
      expect(typeof ev.stage).toBe('string')
      expect(typeof ev.status).toBe('string')
      expect(Number.isFinite(ev.seq)).toBe(true)
    })
  })

  it('normalizes dashboard_summary fixture into expected frontend shapes', () => {
    const dash = normalizeDashboard(dashboardFixture)
    expect(dash.total_invoices).toBe(dashboardFixture.total_invoices)
    expect(dash.touchless_rate).toBe(50) // 2 approved out of 4 total = 50%
    expect(dash.approved_total).toBe(27312.0)
    expect(Number.isFinite(dash.avg_processing_time_ms)).toBe(true)
    expect(dash.avg_processing_time_ms).toBeGreaterThan(0)
    expect(dash.by_decision.APPROVE).toBe(2)
  })

  it('calculates 100% approval rate and single approved total when 1 approved invoice', () => {
    const singleApproved = {
      total_invoices: 1,
      by_decision: { APPROVE: 1, REVIEW: 0, HOLD: 0, REJECT: 0 },
      auto_approve_rate: 1.0,
      total_amount_by_decision: { APPROVE: 12312.0, REVIEW: 0.0, HOLD: 0.0, REJECT: 0.0 },
      avg_processing_ms: 4272.0,
      top_reasons: [],
      recent_invoices: [],
    }
    const dash = normalizeDashboard(singleApproved)
    expect(dash.total_invoices).toBe(1)
    expect(dash.touchless_rate).toBe(100)
    expect(dash.approved_total).toBe(12312.0)
    expect(dash.avg_processing_time_ms).toBe(4272.0)
  })

  it('normalizes dashboard_after_review fixture with human outcomes and recent_reviews', () => {
    const dash = normalizeDashboard(dashboardAfterReviewFixture)
    expect(dash.by_outcome.APPROVED).toBe(2)
    expect(dash.approved_total).toBe(21274.5)
    expect(dash.touchless_rate).toBe(50)
    expect(dash.effective_approval_pct).toBe(100)
    expect(dash.human.reviewed_approved).toBe(1)
    expect(dash.amounts.auto_approved_amount).toBe(12312.0)
    expect(dash.amounts.human_approved_amount).toBe(8962.5)
    expect(dash.recent_reviews.length).toBe(1)
    expect(dash.recent_reviews[0].reviewed_by).toBe('Test Reviewer')
    expect(dash.recent_reviews[0].review_action).toBe('APPROVED')
  })

  it('normalizes reviews_list fixture via normalizeReview', () => {
    expect(reviewsListFixture.total).toBe(1)
    const rev = normalizeReview(reviewsListFixture.items[0])
    expect(rev.review_action).toBe('APPROVED')
    expect(rev.machine_decision).toBe('REVIEW')
    expect(rev.reviewed_by).toBe('Test Reviewer')
    expect(rev.vendor_name).toBe('Brightline Logistics LLC')
    expect(Number.isFinite(rev.total)).toBe(true)
  })

  it('normalizes naive UTC timestamps by appending Z and timeAgo treats them as UTC', () => {
    const naiveNow = new Date().toISOString().replace('Z', '')
    expect(ensureUtcIso(naiveNow)).toBe(naiveNow + 'Z')

    const inv = normalizeInvoice({ id: 'ts-1', created_at: naiveNow })
    expect(inv.created_at.endsWith('Z')).toBe(true)
    expect(timeAgo(inv.created_at)).toMatch(/^(0s ago|1s ago|just now)$/)
  })
})
