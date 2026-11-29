import React from 'react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import DashboardPage from '../src/pages/DashboardPage'
import RunPage from '../src/pages/RunPage'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }) => <div data-testid="recharts-container">{children}</div>,
  PieChart: ({ children }) => <div>{children}</div>,
  Pie: ({ children }) => <div>{children}</div>,
  Cell: () => null,
  Tooltip: () => null,
  Legend: () => null,
  BarChart: ({ children }) => <div>{children}</div>,
  Bar: () => null,
  XAxis: () => null,
  YAxis: () => null,
  CartesianGrid: () => null,
}))

vi.mock('../src/api', () => ({
  getDashboard: vi.fn(),
  adminReset: vi.fn(),
  invoiceFileUrl: (id) => `/api/invoices/${id}/file`,
}))

vi.mock('../src/hooks/useRun.jsx', () => ({
  useRun: vi.fn(),
}))

vi.mock('../src/meta.jsx', () => ({
  useMeta: () => ({ stages: ['read_document', 'decide'] }),
  getStageList: () => ['read_document', 'decide'],
}))

import { getDashboard } from '../src/api'
import { useRun } from '../src/hooks/useRun.jsx'

describe('Phase 8A Dashboard & RunPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders DashboardPage with 0 runs', async () => {
    getDashboard.mockResolvedValueOnce({
      total_processed: 0,
      total_invoices: 0,
      by_decision: { APPROVE: 0, REVIEW: 0, HOLD: 0, REJECT: 0 },
      by_outcome: { APPROVED: 0, PENDING_REVIEW: 0, ON_HOLD: 0, REJECTED: 0 },
      stp_rate: 0,
      avg_processing_seconds: 0,
      est_minutes_saved: 0,
      manual_minutes_per_invoice: 8,
      current_stp_streak: 0,
      best_streak: 0,
      exceptions: { duplicate: 0 },
      achievements: [
        { key: 'first_stp', label: 'First STP', description: 'First auto-approval', unlocked: false },
      ],
      recent_invoices: [],
      recent_reviews: [],
    })

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('0%')).toBeInTheDocument()
    })
    expect(screen.getByText('0 straight-through in a row')).toBeInTheDocument()
    expect(screen.getByText('First STP')).toBeInTheDocument()
    expect(screen.getByText(/No runs yet/i)).toBeInTheDocument()
  })

  it('renders DashboardPage with populated metrics, achievements, and recent runs', async () => {
    getDashboard.mockResolvedValueOnce({
      total_processed: 10,
      total_invoices: 10,
      by_decision: { APPROVE: 6, REVIEW: 2, HOLD: 0, REJECT: 2 },
      by_outcome: { APPROVED: 7, PENDING_REVIEW: 1, ON_HOLD: 0, REJECTED: 2 },
      stp_rate: 60.0,
      avg_processing_seconds: 1.85,
      est_minutes_saved: 56,
      manual_minutes_per_invoice: 8,
      current_stp_streak: 3,
      best_streak: 5,
      exceptions: { duplicate: 1, amount_variance: 2 },
      achievements: [
        { key: 'first_stp', label: 'First STP', description: 'First auto-approval', unlocked: true },
        { key: 'streak_5', label: '5x STP Streak', description: '5 STP in a row', unlocked: true },
      ],
      recent_invoices: [
        {
          id: 'inv-1',
          filename: '01_inv_northwind.pdf',
          status: 'completed',
          decision: 'APPROVE',
          total: 1200,
          currency: 'USD',
          created_at: '2026-11-29T10:00:00Z',
        },
      ],
      recent_reviews: [],
    })

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    )

    await waitFor(() => {
      expect(screen.getByText('60%')).toBeInTheDocument()
    })
    expect(screen.getByText('1.85s')).toBeInTheDocument()
    expect(screen.getByText('0.9 hrs')).toBeInTheDocument()
    expect(screen.getByText('3 straight-through in a row')).toBeInTheDocument()
    expect(screen.getByText('First STP')).toBeInTheDocument()
    expect(screen.getByText('01_inv_northwind.pdf')).toBeInTheDocument()
  })

  it('renders RunPage Decision trace and toggles Audit trail', () => {
    useRun.mockReturnValue({
      invoice: {
        id: 'run-123',
        filename: 'sample.pdf',
        status: 'completed',
        decision: 'REVIEW',
        final_status: 'PENDING_REVIEW',
        total: 500,
        currency: 'USD',
        extracted: { vendor_name: 'Acme', invoice_number: 'INV-1', total: 500 },
        checks: [
          { code: 'VENDOR_ACTIVE', status: 'passed', detail: 'Vendor Acme active' },
          { code: 'LINE_VARIANCE', status: 'warning', detail: 'Variance 3.2% -> REVIEW band 1-5%' },
        ],
      },
      events: [
        { id: 1, stage: 'read_document', status: 'passed', message: 'Parsed PDF', created_at: '2026-11-29T10:00:00Z' },
        { id: 2, stage: 'decide', status: 'passed', message: 'Decision REVIEW', created_at: '2026-11-29T10:00:02Z' },
      ],
      loading: false,
      error: null,
      reconnecting: false,
      retry: vi.fn(),
    })

    render(
      <MemoryRouter initialEntries={['/runs/run-123']}>
        <Routes>
          <Route path="/runs/:id" element={<RunPage />} />
        </Routes>
      </MemoryRouter>
    )

    expect(screen.getByText('Decision trace')).toBeInTheDocument()
    expect(screen.getByText('PASS')).toBeInTheDocument()
    expect(screen.getByText('FLAG')).toBeInTheDocument()
    expect(screen.getByText('Variance 3.2% -> REVIEW band 1-5%')).toBeInTheDocument()

    // Audit trail is collapsed by default
    expect(screen.queryByText('Parsed PDF')).not.toBeInTheDocument()
    fireEvent.click(screen.getByText(/Audit trail \(2 events\)/i))
    expect(screen.getByText('Parsed PDF')).toBeInTheDocument()
  })
})
