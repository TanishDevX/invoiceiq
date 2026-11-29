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
  const totalInvoices = data?.total_invoices || 0
  const approvedTotal = data?.approved_total || 0
  const avgDurationMs = data?.avg_processing_time_ms || data?.avg_processing_ms || 0
  const touchlessRate = data?.touchless_rate != null ? data.touchless_rate : 0
  const recentReviews = data?.recent_reviews || []

  const pieData = Object.entries(byOutcome)
    .map(([name, value]) => ({
      name,
      value: Number(value) || 0,
    }))
    .filter(d => d.value > 0)

  const reasons = Object.entries(data?.reasons_breakdown || {}).map(([reason, count]) => ({
    reason,
    count: Number(count) || 0,
  }))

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
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {loading && !data ? (
          Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-28" />)
        ) : (
          <>
            <KpiCard
              icon={FileText}
              label="Total Invoices"
              numericValue={totalInvoices}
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
            <KpiCard
              icon={TrendingUp}
              label="Touchless Rate"
              value={`${touchlessRate}%`}
              numericValue={touchlessRate}
              sub="auto-approved with no human touch"
              color="green"
            />
            <Link to="/review" className="block focus:outline-none">
              <KpiCard
                icon={AlertTriangle}
                label="Awaiting Review"
                numericValue={human.pending_review}
                sub="click to open review queue"
                color="amber"
              />
            </Link>
            <KpiCard
              icon={UserCheck}
              label="Human-Reviewed"
              numericValue={human.total_reviewed}
              sub={`${human.reviewed_approved} approved / ${human.reviewed_rejected} rejected`}
              color="blue"
            />
            <KpiCard
              icon={Clock}
              label="Avg Pipeline Duration"
              value={formatDuration(avgDurationMs)}
              sub="wall-clock processing"
              color="gray"
            />
          </>
        )}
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
