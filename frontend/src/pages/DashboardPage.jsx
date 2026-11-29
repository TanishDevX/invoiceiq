import React, { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  RefreshCw,
  TrendingUp,
  FileText,
  Clock,
  DollarSign,
  AlertTriangle,
  UserCheck,
  CheckCircle2,
  XCircle,
  Flame,
  Award,
  Sparkles,
  Lock,
} from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend
} from 'recharts'
import { getDashboard, adminReset } from '../api'
import { Card, CardHeader, CardBody, ErrorBanner, Skeleton, Badge } from '../components/UI'
import { ConfirmModal } from '../components/ConfirmModal'
import { formatMoney, formatDuration, formatDatetime, timeAgo } from '../format'

const OUTCOME_COLORS = {
  APPROVED: '#10b981',
  PENDING_REVIEW: '#f59e0b',
  ON_HOLD: '#0284c7',
  REJECTED: '#f43f5e',
  APPROVE: '#10b981',
  REVIEW: '#f59e0b',
  HOLD: '#0284c7',
  REJECT: '#f43f5e',
}

const EXCEPTION_LABELS = {
  duplicate: 'Duplicate',
  vendor_unknown_blocked: 'Vendor Unknown / Blocked',
  po_mismatch: 'PO Mismatch',
  po_not_found: 'PO Not Found',
  amount_variance: 'Amount Variance',
  tax_or_line_mismatch: 'Tax / Line Mismatch',
  missing_fields: 'Missing Fields',
  low_confidence: 'Low Confidence',
  processing_error: 'Processing Error',
}

const DECISION_PILL_STYLES = {
  APPROVE: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  REVIEW: 'bg-amber-50 text-amber-700 border-amber-200',
  HOLD: 'bg-sky-50 text-sky-700 border-sky-200',
  REJECT: 'bg-rose-50 text-rose-700 border-rose-200',
}

function StpRing({ percent = 0 }) {
  const clamped = Math.max(0, Math.min(100, Number(percent) || 0))
  const r = 18
  const c = 2 * Math.PI * r
  const offset = c - (clamped / 100) * c
  return (
    <svg width="46" height="46" viewBox="0 0 46 46" className="shrink-0" aria-hidden="true">
      <circle cx="23" cy="23" r={r} fill="none" stroke="#e2e8f0" strokeWidth="4" />
      <circle
        cx="23"
        cy="23"
        r={r}
        fill="none"
        stroke="#2563eb"
        strokeWidth="4"
        strokeLinecap="round"
        strokeDasharray={c}
        strokeDashoffset={offset}
        transform="rotate(-90 23 23)"
      />
    </svg>
  )
}

function CountUp({ end, duration = 500, prefix = '', suffix = '' }) {
  const [val, setVal] = useState(0)

  useEffect(() => {
    if (typeof end !== 'number') return
    const prefersReduced = typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (prefersReduced) {
      setVal(end)
      return
    }

    let start = 0
    const stepTime = 16
    const totalSteps = Math.max(Math.floor(duration / stepTime), 1)
    const increment = end / totalSteps
    let currentStep = 0

    const timer = setInterval(() => {
      currentStep++
      if (currentStep >= totalSteps) {
        setVal(end)
        clearInterval(timer)
      } else {
        start += increment
        setVal(Math.round(start))
      }
    }, stepTime)

    return () => clearInterval(timer)
  }, [end, duration])

  if (typeof end !== 'number') return <span>{end}</span>
  return <span className="tabular-nums">{prefix}{val.toLocaleString()}{suffix}</span>
}

function KpiCard({ icon: Icon, label, value, numericValue, sub, color = 'blue' }) {
  const colors = {
    blue: 'text-blue-600 bg-blue-50',
    green: 'text-emerald-600 bg-emerald-50',
    amber: 'text-amber-600 bg-amber-50',
    gray: 'text-slate-600 bg-slate-50',
  }
  return (
    <Card hover className="transition-all duration-200">
      <CardBody className="flex items-start gap-4">
        <div className={`rounded-xl p-3 ${colors[color]} shrink-0 shadow-xs`}>
          <Icon size={22} aria-hidden="true" />
        </div>
        <div>
          <p className="text-2xl font-bold text-slate-900 tracking-tight">
            {numericValue != null ? <CountUp end={numericValue} /> : value}
          </p>
          <p className="text-xs font-semibold text-slate-500 mt-0.5">{label}</p>
          {sub && <p className="text-2xs text-slate-400 mt-1">{sub}</p>}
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
  const [resetModal, setResetModal] = useState(false)
  const [resetting, setResetting] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await getDashboard()
      setData(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  async function handleReset() {
    setResetting(true)
    try {
      await adminReset()
      setResetModal(false)
      load()
    } catch (err) {
      setError(`Reset failed: ${err.message}`)
    } finally {
      setResetting(false)
    }
  }

  const byDecision = data?.by_decision || { APPROVE: 0, REVIEW: 0, HOLD: 0, REJECT: 0 }
  const byOutcome = data?.by_outcome || { APPROVED: 0, PENDING_REVIEW: 0, ON_HOLD: 0, REJECTED: 0 }
  const human = data?.human || { pending_review: 0, reviewed_approved: 0, reviewed_rejected: 0, total_reviewed: 0 }
  const amounts = data?.amounts || { auto_approved_amount: 0, human_approved_amount: 0 }
  const totalInvoices = data?.total_processed ?? data?.total_invoices ?? 0
  const approvedTotal = data?.approved_total || 0
  const avgDurationMs = data?.avg_processing_time_ms || data?.avg_processing_ms || 0
  const avgSeconds = data?.avg_processing_seconds != null
    ? `${data.avg_processing_seconds}s`
    : formatDuration(avgDurationMs)
  const stpRate = data?.stp_rate != null ? data.stp_rate : (data?.touchless_rate != null ? data.touchless_rate : 0)
  const manualMinutes = data?.manual_minutes_per_invoice ?? 8
  const estHoursSaved = ((data?.est_minutes_saved ?? 0) / 60).toFixed(1)
  const currentStreak = data?.current_stp_streak ?? 0
  const bestStreak = data?.best_streak ?? 0
  const achievements = data?.achievements || []
  const recentInvoices = data?.recent_invoices || []
  const recentReviews = data?.recent_reviews || []

  const pieData = Object.entries(byDecision)
    .map(([name, value]) => ({
      name,
      value: Number(value) || 0,
    }))
    .filter(d => d.value > 0)

  const exceptionsObj = data?.exceptions || data?.reasons_breakdown || {}
  const reasons = Object.entries(exceptionsObj)
    .map(([key, count]) => ({
      reason: EXCEPTION_LABELS[key] || key,
      count: Number(count) || 0,
    }))
    .filter(r => r.count > 0)

  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Dashboard &amp; Metrics</h1>
          <p className="text-slate-500 text-sm mt-0.5">Overview of invoice automation performance and decisions.</p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 transition-colors shadow-2xs cursor-pointer"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={() => setResetModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 transition-colors shadow-2xs cursor-pointer"
          >
            Reset Demo Data
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {/* KPI Tiles */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {loading && !data ? (
          Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-28" />)
        ) : (
          <>
            <KpiCard
              icon={FileText}
              label="Total Invoices"
              numericValue={totalInvoices}
              sub={`${human.pending_review} awaiting review`}
              color="blue"
            />
            <KpiCard
              icon={DollarSign}
              label="Total Approved"
              value={formatMoney(approvedTotal, 'USD')}
              sub={amounts.human_approved_amount > 0
                ? `${formatMoney(amounts.auto_approved_amount, 'USD')} auto + ${formatMoney(amounts.human_approved_amount, 'USD')} human`
                : 'final approved value'}
              color="green"
            />
            <Card hover className="transition-all duration-200">
              <CardBody className="flex items-center gap-4">
                <StpRing percent={stpRate} />
                <div>
                  <p className="text-2xl font-bold text-slate-900 tracking-tight tabular-nums">
                    {stpRate}%
                  </p>
                  <p className="text-xs font-semibold text-slate-500 mt-0.5">STP Rate</p>
                  <p className="text-2xs text-slate-400 mt-1">auto-approved, no human touch</p>
                </div>
              </CardBody>
            </Card>
            <KpiCard
              icon={Clock}
              label="Avg Processing Time"
              value={avgSeconds}
              sub="wall-clock per invoice"
              color="gray"
            />
            <div title={`Assumes ${manualMinutes} min manual effort per approved invoice`}>
              <KpiCard
                icon={TrendingUp}
                label="Est. Hours Saved"
                value={`${estHoursSaved} hrs`}
                sub={`Assumes ${manualMinutes} min / approved`}
                color="green"
              />
            </div>
          </>
        )}
      </div>

      {/* Streak & Achievements Strip */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-1">
          <CardBody className="flex items-center gap-3.5 py-4">
            <div className="rounded-xl p-2.5 bg-blue-50 text-blue-600 shrink-0">
              <Flame size={20} aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900">
                {currentStreak} straight-through in a row
              </p>
              <p className="text-xs text-slate-500 mt-0.5">
                Best streak: <span className="font-semibold text-slate-700 tabular-nums">{bestStreak}</span>
              </p>
            </div>
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardBody className="py-3.5">
            <div className="flex items-center gap-2 mb-2.5">
              <Award size={15} className="text-blue-600" aria-hidden="true" />
              <span className="text-xs font-semibold text-slate-700 uppercase tracking-wider">Achievements</span>
            </div>
            <div className="flex flex-wrap gap-2">
              {achievements.length === 0 ? (
                <span className="text-xs text-slate-400 italic">Process invoices to unlock achievements.</span>
              ) : (
                achievements.map((a) => (
                  <div
                    key={a.key}
                    title={a.description}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border transition-transform ${
                      a.unlocked
                        ? 'bg-blue-50 text-blue-700 border-blue-200 motion-safe:animate-[pulse_0.6s_ease-out_1]'
                        : 'bg-slate-100 text-slate-400 border-slate-200'
                    }`}
                  >
                    {a.unlocked ? <Sparkles size={12} aria-hidden="true" /> : <Lock size={11} aria-hidden="true" />}
                    <span>{a.label}</span>
                  </div>
                ))
              )}
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Final Outcomes breakdown */}
        <Card hover>
          <CardHeader className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-semibold text-slate-800 text-sm">
                Final Outcomes
                {human.total_reviewed > 0 && (
                  <span className="ml-2 text-xs font-normal text-slate-500">
                    (incl. {human.total_reviewed} human-reviewed)
                  </span>
                )}
              </h2>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Machine decisions: APPROVE {byDecision.APPROVE || 0} / REVIEW {byDecision.REVIEW || 0} / REJECT {byDecision.REJECT || 0}
              </p>
            </div>
          </CardHeader>
          <CardBody className="h-72 flex items-center justify-center">
            {loading && !data ? (
              <Skeleton className="w-full h-full" />
            ) : pieData.length === 0 ? (
              <p className="text-slate-400 text-sm italic">No outcome data available yet.</p>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={55}
                    outerRadius={85}
                    paddingAngle={4}
                    dataKey="value"
                  >
                    {pieData.map(entry => (
                      <Cell key={entry.name} fill={OUTCOME_COLORS[entry.name] || '#94a3b8'} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            )}
          </CardBody>
        </Card>

        {/* Reasons breakdown */}
        <Card hover>
          <CardHeader>
            <h2 className="font-semibold text-slate-800 text-sm">Review &amp; Flag Reasons</h2>
          </CardHeader>
          <CardBody className="h-72">
            {loading && !data ? (
              <Skeleton className="w-full h-full" />
            ) : reasons.length === 0 ? (
              <div className="h-full flex items-center justify-center">
                <p className="text-slate-400 text-sm italic">No review reasons flagged.</p>
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={reasons} layout="vertical" margin={{ left: 20, right: 20, top: 10, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f1f5f9" />
                  <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} />
                  <YAxis dataKey="reason" type="category" width={110} tick={{ fontSize: 10, fill: '#64748b' }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#f59e0b" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Recent runs table */}
      <Card>
        <CardHeader className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <FileText size={16} className="text-slate-500" />
            <h2 className="font-semibold text-slate-800 text-sm">Recent runs</h2>
          </div>
          <Link to="/runs" className="text-xs text-blue-600 hover:underline font-medium">
            View all runs →
          </Link>
        </CardHeader>
        <CardBody className="p-0">
          {loading && !data ? (
            <div className="p-4 space-y-2">
              <Skeleton className="h-10" />
              <Skeleton className="h-10" />
            </div>
          ) : recentInvoices.length === 0 ? (
            <div className="py-10 text-center text-sm text-slate-400">
              No runs yet. Upload an invoice to get started.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    <th className="py-2.5 px-4">Invoice</th>
                    <th className="py-2.5 px-4">Decision</th>
                    <th className="py-2.5 px-4">Total</th>
                    <th className="py-2.5 px-4 text-right">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {recentInvoices.slice(0, 10).map((inv) => {
                    const pillClass = DECISION_PILL_STYLES[inv.decision] || 'bg-slate-100 text-slate-600 border-slate-200'
                    return (
                      <tr key={inv.id} className="hover:bg-slate-50 transition-colors">
                        <td className="py-2.5 px-4 font-medium text-slate-800 max-w-[180px] truncate">
                          <Link to={`/runs/${inv.id}`} className="text-blue-600 hover:underline">
                            {inv.filename || inv.id}
                          </Link>
                        </td>
                        <td className="py-2.5 px-4">
                          <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold border ${pillClass}`}>
                            {inv.decision || inv.status}
                          </span>
                        </td>
                        <td className="py-2.5 px-4 tabular-nums text-slate-700">
                          {inv.total != null ? formatMoney(inv.total, inv.currency || 'USD') : '—'}
                        </td>
                        <td className="py-2.5 px-4 text-right text-slate-400 whitespace-nowrap" title={formatDatetime(inv.created_at)}>
                          {timeAgo(inv.created_at)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardBody>
      </Card>

      {/* Recent human reviews panel */}
      <Card>
        <CardHeader className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <UserCheck size={16} className="text-slate-500" />
            <h2 className="font-semibold text-slate-800 text-sm">Recent human reviews</h2>
          </div>
          <Link to="/review" className="text-xs text-blue-600 hover:underline font-medium">
            Open Review Centre →
          </Link>
        </CardHeader>
        <CardBody className="p-0">
          {loading && !data ? (
            <div className="p-4 space-y-2">
              <Skeleton className="h-10" />
              <Skeleton className="h-10" />
            </div>
          ) : recentReviews.length === 0 ? (
            <div className="py-10 text-center text-sm text-slate-400">
              No manual reviews yet
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {recentReviews.slice(0, 10).map(r => {
                const isApproved = r.review_action === 'APPROVED'
                return (
                  <Link
                    key={r.id}
                    to={`/runs/${r.id}`}
                    className="flex flex-wrap items-center justify-between gap-4 px-5 py-3 hover:bg-slate-50 transition-colors"
                  >
                    <div className="flex items-center gap-3 min-w-0 flex-1">
                      <Badge color={isApproved ? 'green' : 'red'}>
                        {isApproved ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                        <span>{isApproved ? 'Approved' : 'Rejected'}</span>
                      </Badge>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 text-xs">
                          <span className="font-semibold text-slate-800 truncate">{r.vendor_name}</span>
                          <span className="text-slate-400 font-mono">#{r.invoice_number || 'N/A'}</span>
                        </div>
                        {r.review_note && (
                          <p className="text-xs text-slate-500 truncate max-w-md">{r.review_note}</p>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-4 text-xs shrink-0">
                      <span className="font-bold text-slate-900 tabular-nums">
                        {formatMoney(r.total, r.currency)}
                      </span>
                      <span className="text-slate-600 font-medium">{r.reviewed_by || 'Unknown'}</span>
                      <span className="text-slate-400" title={formatDatetime(r.reviewed_at)}>
                        {timeAgo(r.reviewed_at)}
                      </span>
                    </div>
                  </Link>
                )
              })}
            </div>
          )}
        </CardBody>
      </Card>

      {resetModal && (
        <ConfirmModal
          title="Reset database to initial demo state?"
          body="This will re-seed sample purchase orders and master vendor data, and clear all past invoice runs. This action cannot be undone."
          confirmLabel={resetting ? 'Resetting…' : 'Confirm Reset'}
          confirmClass="bg-rose-600 hover:bg-rose-700 text-white"
          onConfirm={handleReset}
          onCancel={() => setResetModal(false)}
        />
      )}
    </div>
  )
}
