import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { RefreshCw, TrendingUp, FileText, Clock, DollarSign } from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend
} from 'recharts'
import { getDashboard, adminReset } from '../api'
import { DecisionBadge } from '../components/DecisionBadge'
import { Card, CardHeader, CardBody, ErrorBanner, Skeleton, Badge } from '../components/UI'
import { ConfirmModal } from '../components/ConfirmModal'
import { formatMoney, formatDuration, formatDatetime } from '../format'

const DECISION_COLORS = {
  APPROVE: '#10b981',
  REVIEW: '#f59e0b',
  HOLD: '#f97316',
  REJECT: '#ef4444',
}

const REASON_LABELS = {
  VENDOR_UNKNOWN: 'Unknown Vendor',
  VENDOR_INACTIVE: 'Inactive Vendor',
  DUPLICATE: 'Duplicate Invoice',
  MISSING_CRITICAL: 'Missing Critical Fields',
  PO_NOT_FOUND: 'PO Not Found',
  PO_EXCEEDED: 'PO Budget Exceeded',
  LINE_VARIANCE: 'Line Price Variance',
  CURRENCY_MISMATCH: 'Currency Mismatch',
  MATH_ERROR: 'Math Error',
  OCR_LOW_CONFIDENCE: 'Low OCR Confidence',
  LINE_MISMATCH: 'Line Item Mismatch',
}

function KpiCard({ icon: Icon, label, value, sub, color = 'blue' }) {
  const colors = {
    blue: 'text-blue-600 bg-blue-50',
    green: 'text-emerald-600 bg-emerald-50',
    amber: 'text-amber-600 bg-amber-50',
    gray: 'text-gray-600 bg-gray-50',
  }
  return (
    <Card>
      <CardBody className="flex items-start gap-4">
        <div className={`rounded-xl p-3 ${colors[color]}`}>
          <Icon size={22} aria-hidden="true" />
        </div>
        <div>
          <p className="text-2xl font-bold text-gray-900">{value}</p>
          <p className="text-sm font-medium text-gray-600">{label}</p>
          {sub && <p className="text-xs text-gray-400 mt-0.5">{sub}</p>}
        </div>
      </CardBody>
    </Card>
  )
}

export default function DashboardPage() {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [showResetConfirm, setShowResetConfirm] = useState(false)
  const [resetting, setResetting] = useState(false)

  const load = useCallback(async () => {
    setError(null)
    try {
      const d = await getDashboard()
      setData(d)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
    const id = setInterval(() => {
      if (!document.hidden) load()
    }, 5000)
    const onVisibility = () => { if (!document.hidden) load() }
    document.addEventListener('visibilitychange', onVisibility)
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', onVisibility) }
  }, [load])

  async function handleReset() {
    setResetting(true)
    setShowResetConfirm(false)
    try {
      await adminReset()
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setResetting(false)
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24" />)}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </div>
    )
  }

  const total = data?.total_invoices || 0
  const byDecision = data?.by_decision || {}
  const reasons = data?.top_reasons || []
  const recentInvoices = data?.recent_invoices || []

  const approveCount = byDecision.APPROVE || 0
  const approveRate = total ? Math.round((approveCount / total) * 100) : 0

  // Avg processing — computed from recent invoices
  const withTime = recentInvoices.filter(inv => inv.created_at && inv.finished_at)
  const avgMs = withTime.length
    ? Math.round(withTime.reduce((sum, inv) => {
        return sum + (new Date(inv.finished_at) - new Date(inv.created_at))
      }, 0) / withTime.length)
    : null

  // Total amount processed
  const totalAmount = recentInvoices.reduce((sum, inv) => sum + (inv.total || 0), 0)

  const decisionChartData = Object.entries(byDecision).map(([name, count]) => ({ name, count }))
  const reasonChartData = reasons.map(r => ({ name: REASON_LABELS[r.code] || r.code, count: r.count }))

  const isEmpty = total === 0

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-sm text-gray-500 mt-1">AP analytics overview</p>
        </div>
        <button
          onClick={() => setShowResetConfirm(true)}
          disabled={resetting}
          className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-red-600 border border-red-200 rounded-lg hover:bg-red-50 disabled:opacity-50 transition-colors"
          aria-label="Reset demo data"
        >
          <RefreshCw size={14} className={resetting ? 'animate-spin' : ''} />
          Reset demo data
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {isEmpty ? (
        <div className="text-center py-24">
          <TrendingUp size={48} className="mx-auto text-gray-300 mb-4" />
          <h2 className="text-xl font-semibold text-gray-700 mb-2">No data yet</h2>
          <p className="text-gray-400 mb-6">Process the sample invoices to see analytics here.</p>
          <button
            onClick={() => navigate('/')}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 font-medium text-sm"
          >
            Process invoices →
          </button>
        </div>
      ) : (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
            <KpiCard icon={FileText} label="Total Invoices" value={total} color="blue" />
            <KpiCard icon={TrendingUp} label="Auto-Approve Rate" value={`${approveRate}%`} sub={`${approveCount} approved`} color="green" />
            <KpiCard icon={Clock} label="Avg Processing Time" value={avgMs != null ? formatDuration(avgMs) : '—'} color="gray" />
            <KpiCard icon={DollarSign} label="Amount Processed" value={formatMoney(totalAmount)} sub="recent 10 runs" color="amber" />
            <KpiCard icon={FileText} label="Pending Review" value={data?.pending_review_count ?? 0} sub="in review queue" color="amber" />
            <KpiCard icon={TrendingUp} label="Human Overrides" value={data?.human_overrides ?? 0} sub="approved or rejected" color="blue" />
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Decision breakdown */}
            <Card>
              <CardHeader><h2 className="font-semibold text-gray-800 text-sm">Decisions</h2></CardHeader>
              <CardBody>
                {decisionChartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={decisionChartData} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                      <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(v) => [v, 'Count']} />
                      <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                        {decisionChartData.map(entry => (
                          <Cell key={entry.name} fill={DECISION_COLORS[entry.name] || '#6b7280'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : <p className="text-sm text-gray-400 text-center py-10">No data</p>}
              </CardBody>
            </Card>

            {/* Top reason codes */}
            <Card>
              <CardHeader><h2 className="font-semibold text-gray-800 text-sm">Top Reason Codes</h2></CardHeader>
              <CardBody>
                {reasonChartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart data={reasonChartData} layout="vertical" margin={{ top: 4, right: 8, left: 8, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                      <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                      <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} width={130} />
                      <Tooltip formatter={(v) => [v, 'Count']} />
                      <Bar dataKey="count" fill="#6366f1" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : <p className="text-sm text-gray-400 text-center py-10">No flags raised</p>}
              </CardBody>
            </Card>
          </div>

          {/* Recent runs table */}
          <Card>
            <CardHeader><h2 className="font-semibold text-gray-800 text-sm">Recent Runs</h2></CardHeader>
            <div className="overflow-x-auto">
              <table className="w-full text-sm" aria-label="Recent invoice runs">
                <thead className="border-b border-gray-100">
                  <tr className="text-left">
                    <th className="px-4 py-3 font-medium text-gray-500">Time</th>
                    <th className="px-4 py-3 font-medium text-gray-500">File</th>
                    <th className="px-4 py-3 font-medium text-gray-500 text-right">Total</th>
                    <th className="px-4 py-3 font-medium text-gray-500">Decision</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {recentInvoices.map(inv => (
                    <tr
                      key={inv.id}
                      onClick={() => navigate(`/runs/${inv.id}`)}
                      className="hover:bg-blue-50 cursor-pointer transition-colors"
                      tabIndex={0}
                      onKeyDown={e => e.key === 'Enter' && navigate(`/runs/${inv.id}`)}
                    >
                      <td className="px-4 py-3 text-xs text-gray-400">{formatDatetime(inv.created_at)}</td>
                      <td className="px-4 py-3 text-gray-800 font-medium max-w-xs truncate">{inv.filename}</td>
                      <td className="px-4 py-3 text-right text-gray-700">{inv.total != null ? formatMoney(inv.total, inv.currency) : '—'}</td>
                      <td className="px-4 py-3">{inv.decision ? <DecisionBadge decision={inv.decision} size="sm" /> : <Badge>—</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}

      {showResetConfirm && (
        <ConfirmModal
          title="Reset demo data?"
          body="This will delete all processed invoices, stage events, and reviews. Vendors, POs, and the LLM extraction cache are preserved. This cannot be undone."
          confirmLabel="Reset now"
          onConfirm={handleReset}
          onCancel={() => setShowResetConfirm(false)}
        />
      )}
    </div>
  )
}
