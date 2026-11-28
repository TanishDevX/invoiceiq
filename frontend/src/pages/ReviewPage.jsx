import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle, XCircle, AlertTriangle, Clock, Copy, Check, ChevronDown, ChevronUp, FileText } from 'lucide-react'
import { getInvoices, reviewInvoice, invoiceFileUrl } from '../api'
import { filterReviewItems } from '../reviewUtils'
import { Card, CardHeader, CardBody, Badge, ErrorBanner, Skeleton } from '../components/UI'
import { ConfirmModal } from '../components/ConfirmModal'
import { formatMoney, formatDate } from '../format'

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false)
  async function doCopy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch (_) {}
  }
  return (
    <button
      onClick={doCopy}
      className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-gray-800 border border-gray-200 rounded px-2 py-1"
      aria-label="Copy to clipboard"
    >
      {copied ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
      {copied ? 'Copied' : 'Copy email draft'}
    </button>
  )
}

function ReviewCard({ inv, onApprove, onReject, errorMsg }) {
  const [showPdf, setShowPdf] = useState(false)

  return (
    <Card className="border-amber-200 shadow-sm">
      <CardBody className="space-y-4">
        {/* Top Info Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-gray-900 text-base">{inv.vendor_name || 'Unknown Vendor'}</span>
              <Badge color="amber">PENDING REVIEW</Badge>
            </div>
            <p className="text-sm text-gray-500 mt-0.5">
              Invoice #{inv.invoice_number || 'N/A'} • {formatDate(inv.invoice_date)} • {inv.filename}
            </p>
          </div>
          <div className="text-right">
            <span className="text-xl font-bold text-gray-900">
              {formatMoney(inv.total, inv.currency)}
            </span>
            <div className="mt-1">
              <Link to={`/runs/${inv.id}`} className="text-xs text-blue-600 hover:underline">
                View run details →
              </Link>
            </div>
          </div>
        </div>

        {/* Reason / Variance summary */}
        {inv.reasons && inv.reasons.length > 0 && (
          <div className="bg-amber-50 border border-amber-100 rounded-lg p-3 text-sm text-amber-900 space-y-1">
            <p className="font-semibold text-xs text-amber-700 uppercase tracking-wide">Review Triggers</p>
            {inv.reasons.map((r, i) => (
              <p key={i}>• {r.message}</p>
            ))}
          </div>
        )}

        {inv.explanation && (
          <p className="text-sm text-gray-700 italic border-l-2 border-amber-300 pl-3">
            "{inv.explanation}"
          </p>
        )}

        {/* PO Variance Summary */}
        {inv.po && (
          <div className="text-xs text-gray-600 bg-gray-50 rounded p-2 flex flex-wrap gap-4">
            <span>PO: <strong>{inv.po.number || inv.po.po_number}</strong></span>
            <span>PO Total: <strong>{formatMoney(inv.po.total || inv.po.amount, inv.currency)}</strong></span>
            {inv.po.approved_to_date != null && (
              <span>Approved to Date: <strong>{formatMoney(inv.po.approved_to_date, inv.currency)}</strong></span>
            )}
          </div>
        )}

        {errorMsg && <ErrorBanner message={errorMsg} />}

        {/* Action Buttons & Toggle PDF */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-gray-100">
          <button
            onClick={() => setShowPdf(s => !s)}
            className="text-xs text-gray-500 hover:text-gray-800 flex items-center gap-1 font-medium"
          >
            {showPdf ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            {showPdf ? 'Hide Document' : 'View Document'}
          </button>
          <div className="flex items-center gap-3">
            <button
              onClick={() => onReject(inv)}
              className="px-4 py-1.5 text-sm font-medium rounded-lg text-red-600 border border-red-200 hover:bg-red-50"
            >
              Reject…
            </button>
            <button
              onClick={() => onApprove(inv)}
              className="px-4 py-1.5 text-sm font-medium rounded-lg text-white bg-emerald-600 hover:bg-emerald-700 shadow-sm"
            >
              Approve
            </button>
          </div>
        </div>

        {/* Embedded PDF iframe */}
        {showPdf && (
          <div className="mt-3 border rounded-lg overflow-hidden">
            <iframe
              src={invoiceFileUrl(inv.id)}
              title={`Invoice document ${inv.filename}`}
              className="w-full h-96"
            />
          </div>
        )}
      </CardBody>
    </Card>
  )
}

function OnHoldCard({ inv }) {
  const [showPdf, setShowPdf] = useState(false)

  return (
    <Card className="border-gray-200 bg-gray-50/50">
      <CardBody className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-semibold text-gray-800">{inv.vendor_name || 'Unknown Vendor'}</span>
              <Badge color="orange">ON HOLD</Badge>
            </div>
            <p className="text-xs text-gray-500 mt-0.5">
              Invoice #{inv.invoice_number || 'N/A'} • {inv.filename}
            </p>
          </div>
          <div className="text-right">
            <span className="font-semibold text-gray-900">{formatMoney(inv.total, inv.currency)}</span>
            <div>
              <Link to={`/runs/${inv.id}`} className="text-xs text-blue-600 hover:underline">
                View run details →
              </Link>
            </div>
          </div>
        </div>

        {inv.reasons && inv.reasons.length > 0 && (
          <div className="text-xs text-orange-900 bg-orange-50 p-2 rounded">
            <strong>Hold reason:</strong> {inv.reasons.map(r => r.message).join('; ')}
          </div>
        )}

        {inv.email_draft && (
          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-gray-500 uppercase">Drafted Vendor Email</span>
              <CopyButton text={inv.email_draft} />
            </div>
            <pre className="text-xs text-gray-700 bg-white p-3 border rounded font-sans whitespace-pre-wrap leading-relaxed">
              {inv.email_draft}
            </pre>
          </div>
        )}

        <button
          onClick={() => setShowPdf(s => !s)}
          className="text-xs text-gray-500 hover:text-gray-800 flex items-center gap-1 font-medium"
        >
          {showPdf ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          {showPdf ? 'Hide Document' : 'View Document'}
        </button>

        {showPdf && (
          <div className="mt-2 border rounded-lg overflow-hidden bg-white">
            <iframe
              src={invoiceFileUrl(inv.id)}
              title={`Invoice document ${inv.filename}`}
              className="w-full h-80"
            />
          </div>
        )}
      </CardBody>
    </Card>
  )
}

export default function ReviewPage() {
  const [invoices, setInvoices] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [rejectModalInv, setRejectModalInv] = useState(null)
  const [rejectNote, setRejectNote] = useState('')
  const [rejectError, setRejectError] = useState(null)
  const [actionErrors, setActionErrors] = useState({})
  const [holdCollapsed, setHoldCollapsed] = useState(true)

  const load = useCallback(async () => {
    try {
      const data = await getInvoices({ limit: 100 })
      const list = data.invoices || data || []
      setInvoices(list)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
    const id = setInterval(load, 5000)
    return () => clearInterval(id)
  }, [load])

  const { pendingReview, onHold } = filterReviewItems(invoices)

  async function handleApprove(inv) {
    setActionErrors(e => ({ ...e, [inv.id]: null }))
    // Optimistic removal from pendingReview queue
    setInvoices(prev => prev.filter(i => i.id !== inv.id))
    try {
      await reviewInvoice(inv.id, 'approve')
      load()
    } catch (err) {
      // Put it back and show ErrorBanner
      load()
      setActionErrors(e => ({ ...e, [inv.id]: err.message }))
    }
  }

  async function handleRejectSubmit() {
    if (!rejectModalInv) return
    if (!rejectNote.trim()) {
      setRejectError('A note explaining the rejection is required.')
      return
    }

    const targetId = rejectModalInv.id
    setInvoices(prev => prev.filter(i => i.id !== targetId))
    setRejectModalInv(null)
    setRejectNote('')
    setRejectError(null)

    try {
      await reviewInvoice(targetId, 'reject', rejectNote)
      load()
    } catch (err) {
      load()
      setActionErrors(e => ({ ...e, [targetId]: err.message }))
    }
  }

  return (
    <div className="space-y-8 max-w-5xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Review Centre</h1>
        <p className="text-sm text-gray-500 mt-1">
          Review invoices flagged by business rules, manage PO budget consumption, and handle holds.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {/* PENDING REVIEW QUEUE */}
      <section className="space-y-4">
        <div className="flex items-center justify-between border-b pb-2">
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold text-gray-900">Queue: Pending Review</h2>
            <Badge color={pendingReview.length > 0 ? 'amber' : 'gray'}>
              {pendingReview.length}
            </Badge>
          </div>
        </div>

        {loading ? (
          <div className="space-y-4">
            <Skeleton className="h-44" />
            <Skeleton className="h-44" />
          </div>
        ) : pendingReview.length === 0 ? (
          <div className="text-center py-12 bg-white rounded-xl border border-gray-100">
            <CheckCircle size={36} className="mx-auto text-emerald-500 mb-2" />
            <p className="font-medium text-gray-800">Review queue is empty</p>
            <p className="text-xs text-gray-400 mt-1">All invoices have been cleared or approved automatically.</p>
          </div>
        ) : (
          <div className="space-y-4">
            {pendingReview.map(inv => (
              <ReviewCard
                key={inv.id}
                inv={inv}
                onApprove={handleApprove}
                onReject={item => {
                  setRejectModalInv(item)
                  setRejectNote('')
                  setRejectError(null)
                }}
                errorMsg={actionErrors[inv.id]}
              />
            ))}
          </div>
        )}
      </section>

      {/* ON HOLD SECTION */}
      <section className="space-y-4 pt-4 border-t border-gray-200">
        <button
          onClick={() => setHoldCollapsed(c => !c)}
          className="flex items-center justify-between w-full text-left"
        >
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold text-gray-700">Invoices On Hold (Read-only)</h2>
            <Badge color="orange">{onHold.length}</Badge>
          </div>
          <span className="text-sm text-gray-400 flex items-center gap-1">
            {holdCollapsed ? 'Expand' : 'Collapse'}
            {holdCollapsed ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
          </span>
        </button>

        {!holdCollapsed && (
          <div className="space-y-4 pt-2">
            {onHold.length === 0 ? (
              <p className="text-sm text-gray-400 py-4 text-center">No invoices currently on hold.</p>
            ) : (
              onHold.map(inv => <OnHoldCard key={inv.id} inv={inv} />)
            )}
          </div>
        )}
      </section>

      {/* REJECT CONFIRM MODAL */}
      {rejectModalInv && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" role="dialog" aria-modal="true">
          <div className="bg-white rounded-xl shadow-xl p-6 max-w-md w-full mx-4 space-y-4">
            <h2 className="text-lg font-semibold text-gray-900">
              Reject Invoice #{rejectModalInv.invoice_number || rejectModalInv.filename}?
            </h2>
            <p className="text-sm text-gray-600">
              Rejecting an invoice is final and updates status to REJECTED. A rejection note is required.
            </p>
            <div>
              <label className="block text-xs font-semibold text-gray-600 mb-1">
                Rejection Note / Reason <span className="text-red-500">*</span>
              </label>
              <textarea
                value={rejectNote}
                onChange={e => setRejectNote(e.target.value)}
                placeholder="e.g. Unit price variance unapproved by procurement."
                rows={3}
                className="w-full text-sm border border-gray-300 rounded-lg p-2.5 focus:ring-2 focus:ring-red-400 focus:outline-none"
              />
              {rejectError && <p className="text-xs text-red-600 mt-1">{rejectError}</p>}
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setRejectModalInv(null)}
                className="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200"
              >
                Cancel
              </button>
              <button
                onClick={handleRejectSubmit}
                className="px-4 py-2 text-sm font-medium rounded-lg bg-red-600 hover:bg-red-700 text-white"
              >
                Confirm Rejection
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
