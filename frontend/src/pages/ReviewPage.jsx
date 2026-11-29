import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { CheckCircle2, XCircle, AlertTriangle, Clock, Copy, Check, ChevronDown, ChevronUp, FileText, CheckSquare } from 'lucide-react'
import { getInvoices, reviewInvoice, invoiceFileUrl } from '../api'
import { filterReviewItems } from '../reviewUtils'
import { Card, CardHeader, CardBody, Badge, ErrorBanner, Skeleton } from '../components/UI'
import { ConfirmModal } from '../components/ConfirmModal'
import { formatMoney, formatDate } from '../format'

function Toast({ message, type = 'success', onClose }) {
  useEffect(() => {
    const t = setTimeout(onClose, 3000)
    return () => clearTimeout(t)
  }, [onClose])

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 20 }}
      className={`fixed bottom-6 right-6 z-50 flex items-center gap-2 px-4 py-2.5 rounded-xl shadow-lg border text-sm font-medium ${
        type === 'success'
          ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
          : 'bg-rose-50 text-rose-800 border-rose-200'
      }`}
      role="alert"
    >
      {type === 'success' ? <CheckCircle2 size={16} className="text-emerald-600" /> : <XCircle size={16} className="text-rose-600" />}
      <span>{message}</span>
    </motion.div>
  )
}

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
      type="button"
      onClick={doCopy}
      className="inline-flex items-center gap-1.5 text-xs text-slate-600 hover:text-slate-900 border border-slate-200 bg-white hover:bg-slate-50 rounded-lg px-2.5 py-1 transition-colors shadow-2xs"
      aria-label="Copy email draft"
    >
      {copied ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
      <span>{copied ? 'Copied' : 'Copy email draft'}</span>
    </button>
  )
}

function ReviewCard({ inv, onApprove, onReject, errorMsg }) {
  const [showPdf, setShowPdf] = useState(false)

  return (
    <Card className="border-amber-200 shadow-xs hover:border-amber-300 transition-colors">
      <CardBody className="space-y-4">
        {/* Top Info Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-slate-900 text-base">{inv.vendor_name || inv.vendor_id || 'Unknown Vendor'}</span>
              <Badge color="amber">PENDING REVIEW</Badge>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Invoice #{inv.invoice_number || 'N/A'} • {formatDate(inv.invoice_date)} • {inv.filename}
            </p>
          </div>
          <div className="text-right">
            <span className="text-xl font-bold text-slate-900 tabular-nums">
              {formatMoney(inv.total, inv.currency)}
            </span>
          </div>
        </div>

        {/* Reasons & Discrepancy details */}
        {inv.reasons && inv.reasons.length > 0 && (
          <div className="bg-amber-50/60 border border-amber-200/80 rounded-xl p-3.5 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-900">
              <AlertTriangle size={14} className="text-amber-600" />
              <span>Flagged Issues</span>
            </div>
            <ul className="space-y-1 text-xs text-amber-950 pl-5 list-disc">
              {inv.reasons.map((r, i) => (
                <li key={i}>
                  <span className="font-medium">{r.code}:</span> {r.message}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* PO & Inferred details */}
        {inv.po_number && (
          <div className="flex items-center gap-2 text-xs text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
            <span className="font-medium text-slate-700">Matched PO:</span>
            <span className="font-mono">{inv.po_number}</span>
            {inv.po_inferred && <Badge color="amber">Inferred</Badge>}
          </div>
        )}

        {/* Vendor Email Draft */}
        {inv.email_draft && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Suggested Resolution Email:</span>
              <CopyButton text={inv.email_draft} />
            </div>
            <pre className="text-xs text-slate-700 bg-slate-50 border border-slate-200 p-3 rounded-lg whitespace-pre-wrap font-sans leading-relaxed">
              {inv.email_draft}
            </pre>
          </div>
        )}

        {/* Document toggle */}
        <div>
          <button
            type="button"
            onClick={() => setShowPdf(s => !s)}
            className="text-xs font-medium text-blue-600 hover:text-blue-700 hover:underline flex items-center gap-1 cursor-pointer"
          >
            <FileText size={13} />
            <span>{showPdf ? 'Hide document' : 'View original document'}</span>
            {showPdf ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
          </button>
          {showPdf && (
            <div className="mt-2 border border-slate-200 rounded-lg overflow-hidden h-72">
              <iframe
                src={invoiceFileUrl(inv.id)}
                title="Invoice Preview"
                className="w-full h-full"
              />
            </div>
          )}
        </div>

        {errorMsg && <p className="text-xs text-rose-600 font-medium">{errorMsg}</p>}

        {/* Action Buttons */}
        <div className="flex items-center justify-between pt-2 border-t border-slate-100">
          <Link
            to={`/runs/${inv.id}`}
            className="text-xs text-slate-500 hover:text-slate-800 font-medium hover:underline"
          >
            View full run details →
          </Link>
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => onReject(inv)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 transition-colors shadow-2xs cursor-pointer focus-visible:ring-rose-500"
            >
              <XCircle size={14} />
              <span>Reject</span>
            </button>
            <button
              type="button"
              onClick={() => onApprove(inv)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white transition-colors shadow-2xs cursor-pointer focus-visible:ring-emerald-500"
            >
              <CheckCircle2 size={14} />
              <span>Approve Overrides</span>
            </button>
          </div>
        </div>
      </CardBody>
    </Card>
  )
}

export default function ReviewPage() {
  const [invoices, setInvoices] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [activeModal, setActiveModal] = useState(null) // { action, invoice }
  const [note, setNote] = useState('')
  const [reviewer, setReviewer] = useState('human_reviewer')
  const [actionError, setActionError] = useState({})
  const [toast, setToast] = useState(null) // { message, type }

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await getInvoices({ limit: 100 })
      setInvoices(res || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  async function handleConfirmAction() {
    if (!activeModal) return
    const { action, invoice } = activeModal
    try {
      await reviewInvoice(invoice.id, {
        action,
        note: note.trim() || undefined,
        reviewer: reviewer.trim() || 'human_reviewer',
      })
      setActiveModal(null)
      setNote('')
      setToast({
        message: `Invoice ${invoice.invoice_number || invoice.filename} successfully ${action === 'approve' ? 'approved' : 'rejected'}.`,
        type: 'success',
      })
      // Optimistically remove from list
      setInvoices(prev => prev ? prev.filter(i => i.id !== invoice.id) : [])
      load()
    } catch (err) {
      setActionError(prev => ({ ...prev, [invoice.id]: err.message }))
      setActiveModal(null)
      setToast({ message: `Action failed: ${err.message}`, type: 'error' })
    }
  }

  const reviewFilter = filterReviewItems(invoices)
  // Handles either an array or object { pendingReview, onHold }
  const reviewItems = Array.isArray(reviewFilter)
    ? reviewFilter
    : (Array.isArray(reviewFilter?.pendingReview) ? reviewFilter.pendingReview : [])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Review Centre</h1>
        <p className="text-slate-500 text-sm mt-0.5">Invoices requiring human review or variance approvals.</p>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {loading && !invoices ? (
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-44" />)}
        </div>
      ) : reviewItems.length === 0 ? (
        <Card className="text-center py-16">
          <CardBody className="space-y-3">
            <div className="w-12 h-12 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto shadow-xs">
              <CheckSquare size={22} />
            </div>
            <h2 className="text-base font-bold text-slate-800">No invoices awaiting review</h2>
            <p className="text-xs text-slate-500 max-w-sm mx-auto">
              All processed invoices have either been approved, resolved, or placed on hold.
            </p>
          </CardBody>
        </Card>
      ) : (
        <div className="space-y-4">
          <AnimatePresence>
            {reviewItems.map(inv => (
              <motion.div
                key={inv.id}
                layout
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, x: -30, transition: { duration: 0.25 } }}
              >
                <ReviewCard
                  inv={inv}
                  onApprove={() => setActiveModal({ action: 'approve', invoice: inv })}
                  onReject={() => setActiveModal({ action: 'reject', invoice: inv })}
                  errorMsg={actionError[inv.id]}
                />
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      )}

      {/* Confirmation modal */}
      {activeModal && (
        <ConfirmModal
          title={activeModal.action === 'approve' ? 'Approve Invoice with Override' : 'Reject Invoice'}
          body={
            <div className="space-y-3 text-sm">
              <p className="text-slate-600">
                Are you sure you want to {activeModal.action === 'approve' ? 'approve' : 'reject'} invoice{' '}
                <span className="font-semibold text-slate-800">{activeModal.invoice.invoice_number || activeModal.invoice.filename}</span>?
              </p>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Reviewer Name:</label>
                <input
                  type="text"
                  value={reviewer}
                  onChange={e => setReviewer(e.target.value)}
                  className="w-full border border-slate-200 rounded-lg px-3 py-1.5 text-xs bg-white text-slate-800"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Reason / Note (optional):</label>
                <textarea
                  rows={2}
                  value={note}
                  onChange={e => setNote(e.target.value)}
                  placeholder="e.g., Line variance approved by manager."
                  className="w-full border border-slate-200 rounded-lg p-2 text-xs bg-white text-slate-800"
                />
              </div>
            </div>
          }
          confirmLabel={activeModal.action === 'approve' ? 'Confirm Approval' : 'Confirm Rejection'}
          confirmClass={activeModal.action === 'approve' ? 'bg-emerald-600 hover:bg-emerald-700 text-white' : 'bg-rose-600 hover:bg-rose-700 text-white'}
          onConfirm={handleConfirmAction}
          onCancel={() => { setActiveModal(null); setNote('') }}
        />
      )}

      {/* Custom Toast feedback */}
      <AnimatePresence>
        {toast && (
          <Toast
            message={toast.message}
            type={toast.type}
            onClose={() => setToast(null)}
          />
        )}
      </AnimatePresence>
    </div>
  )
}
