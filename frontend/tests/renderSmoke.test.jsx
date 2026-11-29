import React from 'react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

import RunPage from '../src/pages/RunPage.jsx'
import ReviewPage from '../src/pages/ReviewPage.jsx'
import DashboardPage from '../src/pages/DashboardPage.jsx'
import { MetaProvider } from '../src/meta.jsx'

// Import live fixtures
import metaFixture from './fixtures/meta.json'
import invoice01Fixture from './fixtures/invoice_01.json'
import invoice02ReviewedFixture from './fixtures/invoice_02_reviewed.json'
import events01Fixture from './fixtures/invoice_01_events.json'
import dashboardFixture from './fixtures/dashboard_summary.json'
import dashboardAfterReviewFixture from './fixtures/dashboard_after_review.json'
import reviewsListFixture from './fixtures/reviews_list.json'

describe('Render Smoke Tests with Mocked API Responses', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('renders RunPage for sample 01 without NaN, without persistent skeletons, showing PO and total', async () => {
    // Mock fetch for RunPage endpoints
    vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
      const u = String(url)
      if (u.includes('/api/meta')) {
        return { ok: true, status: 200, json: async () => metaFixture }
      }
      if (u.includes('/api/invoices/3bfb20ef-9bd7-4aec-ac9f-717d9a630529/events')) {
        return { ok: true, status: 200, json: async () => events01Fixture }
      }
      if (u.includes('/api/invoices/3bfb20ef-9bd7-4aec-ac9f-717d9a630529')) {
        return { ok: true, status: 200, json: async () => invoice01Fixture }
      }
      return { ok: true, status: 200, json: async () => ({}) }
    })

    const { container } = render(
      <MemoryRouter initialEntries={['/runs/3bfb20ef-9bd7-4aec-ac9f-717d9a630529']}>
        <MetaProvider>
          <Routes>
            <Route path="/runs/:id" element={<RunPage />} />
          </Routes>
        </MetaProvider>
      </MemoryRouter>
    )

    // Wait for the invoice number or filename to render
    await waitFor(() => {
      expect(screen.getByText('01_inv_northwind_clean.pdf')).toBeInTheDocument()
    })

    // Assert cards have populated
    expect(screen.getByText('Extracted Fields')).toBeInTheDocument()
    expect(screen.getByText('Rule Checks')).toBeInTheDocument()
    expect(screen.getByText('Purchase Order')).toBeInTheDocument()

    // Assert specific values from sample 01
    expect(screen.getAllByText('$12,312.00').length).toBeGreaterThan(0)
    expect(screen.getAllByText('PO-2026-1001').length).toBeGreaterThanOrEqual(1)

    // Assert no "NaN" text anywhere in the rendered DOM
    expect(container.textContent).not.toMatch(/\bNaN\b/)
    expect(container.textContent).not.toMatch(/NaN\s*s/)
  })

  it('renders ReviewPage with empty list without crashing', async () => {
    vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
      const u = String(url)
      if (u.includes('/api/invoices')) {
        return { ok: true, status: 200, json: async () => [] }
      }
      return { ok: true, status: 200, json: async () => ({}) }
    })

    const { container } = render(
      <MemoryRouter>
        <ReviewPage />
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('No invoices awaiting review')).toBeInTheDocument()
    })

    expect(container.textContent).not.toMatch(/\bNaN\b/)
  })

  it('renders ReviewPage with items without crashing', async () => {
    const reviewItem = {
      ...invoice01Fixture,
      decision: 'REVIEW',
      final_status: 'PENDING_REVIEW',
      reasons: [{ code: 'LINE_VARIANCE', message: 'Price variance detected.' }],
    }

    vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
      const u = String(url)
      if (u.includes('/api/invoices')) {
        return { ok: true, status: 200, json: async () => [reviewItem] }
      }
      return { ok: true, status: 200, json: async () => ({}) }
    })

    const { container } = render(
      <MemoryRouter>
        <ReviewPage />
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText(/Approve Overrides/i)).toBeInTheDocument()
      expect(screen.getByText(/Reject/i)).toBeInTheDocument()
    })

    expect(container.textContent).not.toMatch(/\bNaN\b/)
  })

  it('renders DashboardPage with calculated KPIs correctly', async () => {
    vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
      const u = String(url)
      if (u.includes('/api/dashboard/summary')) {
        return { ok: true, status: 200, json: async () => dashboardFixture }
      }
      return { ok: true, status: 200, json: async () => ({}) }
    })

    const { container } = render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Dashboard & Metrics')).toBeInTheDocument()
      expect(screen.getByText('Total Invoices')).toBeInTheDocument()
    })

    // Assert no "NaN" text
    expect(container.textContent).not.toMatch(/\bNaN\b/)
  })

  it('renders ReviewPage tabs (Pending, Reviewed) and enforces modal validation', async () => {
    const reviewItem = {
      ...invoice01Fixture,
      id: 'pending-inv-1',
      decision: 'REVIEW',
      final_status: 'PENDING_REVIEW',
      reasons: [{ code: 'LINE_VARIANCE', message: 'Price variance detected.' }],
    }

    vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
      const u = String(url)
      if (u.includes('/api/invoices')) {
        return { ok: true, status: 200, json: async () => [reviewItem] }
      }
      if (u.includes('/api/reviews')) {
        return { ok: true, status: 200, json: async () => reviewsListFixture }
      }
      return { ok: true, status: 200, json: async () => ({}) }
    })

    const { container } = render(
      <MemoryRouter>
        <ReviewPage />
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText(/Pending review \(1\)/i)).toBeInTheDocument()
      expect(screen.getByText(/Reviewed \(1\)/i)).toBeInTheDocument()
    })

    // Open Reject modal and verify validation: submit disabled without reviewer & note
    fireEvent.click(screen.getByRole('button', { name: /Reject/i }))
    const dialog = screen.getByRole('dialog')
    const rejectSubmit = within(dialog).getByRole('button', { name: /^Reject$/i })
    expect(rejectSubmit).toBeDisabled()

    // Enter reviewer only -> still disabled for Reject because note is required
    fireEvent.change(screen.getByLabelText(/Reviewer name/i), { target: { value: 'Jane Doe' } })
    expect(rejectSubmit).toBeDisabled()

    // Enter note -> enabled
    fireEvent.change(screen.getByLabelText(/Note \/ description/i), { target: { value: 'Missing PO backup' } })
    expect(rejectSubmit).not.toBeDisabled()

    // Cancel modal and switch to Reviewed tab
    fireEvent.click(screen.getByRole('button', { name: /Cancel/i }))
    fireEvent.click(screen.getByRole('tab', { name: /Reviewed \(1\)/i }))

    await waitFor(() => {
      expect(screen.getByText('Test Reviewer')).toBeInTheDocument()
      expect(screen.getByText(/Approved variance within 5% tolerance/i)).toBeInTheDocument()
    })

    expect(container.textContent).not.toMatch(/\bNaN\b/)
    expect(container.textContent).not.toMatch(/\bundefined\b/)
  })

  it('renders DashboardPage with post-review outcomes and recent human reviews', async () => {
    vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
      const u = String(url)
      if (u.includes('/api/dashboard/summary')) {
        return { ok: true, status: 200, json: async () => dashboardAfterReviewFixture }
      }
      return { ok: true, status: 200, json: async () => ({}) }
    })

    const { container } = render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('$21,274.50')).toBeInTheDocument()
      expect(screen.getByText('Recent human reviews')).toBeInTheDocument()
      expect(screen.getByText('Test Reviewer')).toBeInTheDocument()
    })

    expect(container.textContent).not.toMatch(/\bNaN\b/)
    expect(container.textContent).not.toMatch(/\bundefined\b/)
  })

  it('renders RunPage Human review card for a reviewed invoice', async () => {
    vi.spyOn(global, 'fetch').mockImplementation(async (url) => {
      const u = String(url)
      if (u.includes('/api/meta')) {
        return { ok: true, status: 200, json: async () => metaFixture }
      }
      if (u.includes('/events')) {
        return { ok: true, status: 200, json: async () => events01Fixture }
      }
      if (u.includes('/api/invoices/')) {
        return { ok: true, status: 200, json: async () => invoice02ReviewedFixture }
      }
      return { ok: true, status: 200, json: async () => ({}) }
    })

    const { container } = render(
      <MemoryRouter initialEntries={[`/runs/${invoice02ReviewedFixture.id}`]}>
        <MetaProvider>
          <Routes>
            <Route path="/runs/:id" element={<RunPage />} />
          </Routes>
        </MetaProvider>
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('Human review')).toBeInTheDocument()
      expect(screen.getByText('Test Reviewer')).toBeInTheDocument()
      expect(screen.getByText(/System recommended:/i)).toBeInTheDocument()
    })

    expect(container.textContent).not.toMatch(/\bNaN\b/)
    expect(container.textContent).not.toMatch(/\bundefined\b/)
  })
})
