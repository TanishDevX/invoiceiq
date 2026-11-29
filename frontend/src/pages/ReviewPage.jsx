import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  CheckCircle2,
  XCircle,
  AlertTriangle,
  PauseCircle,
  Copy,
  Check,
  ChevronDown,
  ChevronUp,
  FileText,
  CheckSquare,
  UserCheck,
  Clock,
} from 'lucide-react'
import { getInvoices, getReviews, reviewInvoice, invoiceFileUrl } from '../api'
import { filterReviewItems } from '../reviewUtils'
import { Card, CardBody, Badge, ErrorBanner, Skeleton } from '../components/UI'
import { ConfirmModal } from '../components/ConfirmModal'
import { formatMoney, formatDate, formatDatetime, timeAgo } from '../format'

const REVIEWER_STORAGE_KEY = 'invoiceiq.reviewer'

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

        {inv.po_number && (
          <div className="flex items-center gap-2 text-xs text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
            <span className="font-medium text-slate-700">Matched PO:</span>
            <span className="font-mono">{inv.po_number}</span>
            {inv.po_inferred && <Badge color="amber">Inferred</Badge>}
          </div>
        )}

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

function ReviewedItemRow({ item }) {
  const [expanded, setExpanded] = useState(false)
  const isApproved = item.review_action === 'APPROVED'
  const noteText = item.review_note || ''
  const isLongNote = noteText.length > 120

  return (
    <Card className="border-slate-200 shadow-xs hover:border-slate-300 transition-colors">
      <CardBody className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge color={isApproved ? 'green' : 'red'}>
                {isApproved ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                <span>{isApproved ? 'Approved' : 'Rejected'}</span>
              </Badge>
              <span className="font-bold text-slate-900 text-sm">{item.vendor_name || item.vendor_id || 'Unknown Vendor'}</span>
              <span className="text-xs text-slate-500 font-mono">#{item.invoice_number || 'N/A'}</span>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1">
                <UserCheck size={12} className="text-slate-400" />
                <span>Reviewed by <strong className="text-slate-700">{item.reviewed_by || 'Unknown'}</strong></span>
              </span>
              <span className="inline-flex items-center gap-1" title={formatDatetime(item.reviewed_at)}>
                <Clock size={12} className="text-slate-400" />
                <span>{timeAgo(item.reviewed_at)}</span>
              </span>
              {item.machine_decision && (
                <span className="text-slate-400">System recommended: {item.machine_decision}</span>
              )}
            </div>
          </div>

          <div className="text-right space-y-1">
            <div className="text-base font-bold text-slate-900 tabular-nums">
              {formatMoney(item.total, item.currency)}
            </div>
            <Link
              to={`/runs/${item.id}`}
              className="text-xs text-blue-600 hover:underline font-medium inline-block"
            >
              View run →
            </Link>
          </div>
        </div>

        {noteText && (
          <div className="bg-slate-50 border border-slate-100 rounded-lg px-3 py-2 text-xs text-slate-700">
            <p className={expanded || !isLongNote ? '' : 'line-clamp-2'}>
              {noteText}
            </p>
            {isLongNote && (
              <button
                type="button"
                onClick={() => setExpanded(e => !e)}
                className="text-blue-600 hover:underline font-medium mt-1"
              >
                {expanded ? 'Show less' : 'Expand note'}
              </button>
            )}
          </div>
        )}
      </CardBody>
    </Card>
  )
}

function OnHoldCard({ inv }) {
  return (
    <Card className="border-sky-200 shadow-xs">
      <CardBody className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-slate-900 text-base">{inv.vendor_name || inv.vendor_id || 'Unknown Vendor'}</span>
              <Badge color="blue">
                <PauseCircle size={12} />
                <span>ON HOLD</span>
              </Badge>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Invoice #{inv.invoice_number || 'N/A'} • {formatDate(inv.invoice_date)} • {inv.filename}
            </p>
          </div>
          <div className="text-right">
            <span className="text-lg font-bold text-slate-900 tabular-nums">
              {formatMoney(inv.total, inv.currency)}
            </span>
          </div>
        </div>

        {inv.reasons && inv.reasons.length > 0 && (
          <ul className="space-y-1 text-xs text-sky-950 bg-sky-50 border border-sky-200/80 rounded-lg p-3 pl-6 list-disc">
            {inv.reasons.map((r, i) => (
              <li key={i}>
                <span className="font-medium">{r.code}:</span> {r.message}
              </li>
            ))}
          </ul>
        )}

        <div className="flex justify-end pt-1">
          <Link
            to={`/runs/${inv.id}`}
            className="text-xs text-blue-600 hover:underline font-medium"
          >
            View full run details →
          </Link>
        </div>
      </CardBody>
    </Card>
  )
}

export default function ReviewPage() {
  const [tab, setTab] = useState('pending') // 'pending' | 'reviewed' | 'hold'
  const [reviewActionFilter, setReviewActionFilter] = useState('') // '' | 'APPROVED' | 'REJECTED'

  const [invoices, setInvoices] = useState(null)
  const [reviewsData, setReviewsData] = useState({ items: [], total: 0 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [activeModal, setActiveModal] = useState(null) // { action, invoice }
  const [note, setNote] = useState('')
  const [reviewer, setReviewer] = useState(() => {
    try {
      return localStorage.getItem(REVIEWER_STORAGE_KEY) || ''
    } catch (_) {
      return ''
    }
  })
  const [submitting, setSubmitting] = useState(false)
  const [modalError, setModalError] = useState(null)
  const [actionError, setActionError] = useState({})
  const [toast, setToast] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [invRes, revRes] = await Promise.all([
        getInvoices({ limit: 100 }),
        getReviews({ action: reviewActionFilter || undefined, limit: 50 }).catch(() => ({ items: [], total: 0 })),
      ])
      setInvoices(invRes || [])
      setReviewsData(revRes || { items: [], total: 0 })
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [reviewActionFilter])

  useEffect(() => { load() }, [load])

  function openModal(action, invoice) {
    setModalError(null)
    setNote('')
    try {
      const saved = localStorage.getItem(REVIEWER_STORAGE_KEY)
      if (saved) setReviewer(saved)
    } catch (_) {}
    setActiveModal({ action, invoice })
  }

  const trimmedReviewer = reviewer.trim()
  const trimmedNote = note.trim()
  const isReviewerValid = trimmedReviewer.length >= 2 && trimmedReviewer.length <= 60
  const isNoteValid = activeModal?.action === 'reject'
    ? (trimmedNote.length >= 1 && trimmedNote.length <= 500)
    : trimmedNote.length <= 500
  const canSubmit = isReviewerValid && isNoteValid && !submitting

  async function handleConfirmAction() {
    if (!activeModal || !canSubmit) return
    const { action, invoice } = activeModal
    setSubmitting(true)
    setModalError(null)
    try {
      await reviewInvoice(invoice.id, {
        action,
        note: trimmedNote || undefined,
        reviewer: trimmedReviewer,
      })
      try {
        localStorage.setItem(REVIEWER_STORAGE_KEY, trimmedReviewer)
      } catch (_) {}
      setActiveModal(null)
      setNote('')
      setToast({
        message: `Invoice ${invoice.invoice_number || invoice.filename} successfully ${action === 'approve' ? 'approved' : 'rejected'}.`,
        type: 'success',
      })
      setInvoices(prev => prev ? prev.filter(i => i.id !== invoice.id) : [])
      await load()
    } catch (err) {
      setModalError(err.message)
      setActionError(prev => ({ ...prev, [invoice.id]: err.message }))
    } finally {
      setSubmitting(false)
    }
  }

  const reviewFilter = filterReviewItems(invoices)
  const pendingItems = Array.isArray(reviewFilter)
    ? reviewFilter
    : (Array.isArray(reviewFilter?.pendingReview) ? reviewFilter.pendingReview : [])
  const onHoldItems = Array.isArray(reviewFilter?.onHold) ? reviewFilter.onHold : []
  const reviewedItems = reviewsData.items || []
  const reviewedCount = reviewsData.total ?? reviewedItems.length

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Review Centre</h1>
        <p className="text-slate-500 text-sm mt-0.5">Invoices requiring human review, completed audit trail, and on-hold items.</p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-3" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'pending'}
          onClick={() => setTab('pending')}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
            tab === 'pending'
              ? 'bg-slate-900 text-white'
              : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-50'
          }`}
        >
          Pending review ({pendingItems.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'reviewed'}
          onClick={() => setTab('reviewed')}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
            tab === 'reviewed'
              ? 'bg-slate-900 text-white'
              : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-50'
          }`}
        >
          Reviewed ({reviewedCount})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'hold'}
          onClick={() => setTab('hold')}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
            tab === 'hold'
              ? 'bg-slate-900 text-white'
              : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-50'
          }`}
        >
          On hold ({onHoldItems.length})
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {loading && !invoices ? (
        <div className="space-y-4">
          {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-44" />)}
        </div>
      ) : tab === 'pending' ? (
        pendingItems.length === 0 ? (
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
              {pendingItems.map(inv => (
                <motion.div
                  key={inv.id}
                  layout
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, x: -30, transition: { duration: 0.25 } }}
                >
                  <ReviewCard
                    inv={inv}
                    onApprove={() => openModal('approve', inv)}
                    onReject={() => openModal('reject', inv)}
                    errorMsg={actionError[inv.id]}
                  />
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        )
      ) : tab === 'reviewed' ? (
        <div className="space-y-4">
          {/* Filter chips */}
          <div className="flex items-center gap-2">
            {[
              { label: 'All', value: '' },
              { label: 'Approved', value: 'APPROVED' },
              { label: 'Rejected', value: 'REJECTED' },
            ].map(chip => (
              <button
                key={chip.value || 'all'}
                type="button"
                onClick={() => setReviewActionFilter(chip.value)}
                className={`px-3 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer ${
                  reviewActionFilter === chip.value
                    ? 'bg-blue-600 text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {chip.label}
              </button>
            ))}
          </div>

          {reviewedItems.length === 0 ? (
            <Card className="text-center py-12">
              <CardBody className="space-y-2">
                <h2 className="text-base font-bold text-slate-800">No reviewed invoices yet</h2>
                <p className="text-xs text-slate-500">Manual approvals and rejections will appear here.</p>
              </CardBody>
            </Card>
          ) : (
            <div className="space-y-3">
              {reviewedItems.map(item => (
                <ReviewedItemRow key={item.id} item={item} />
              ))}
            </div>
          )}
        </div>
      ) : (
        onHoldItems.length === 0 ? (
          <Card className="text-center py-12">
            <CardBody className="space-y-2">
              <h2 className="text-base font-bold text-slate-800">No invoices on hold</h2>
              <p className="text-xs text-slate-500">Invoices missing critical fields will appear here.</p>
            </CardBody>
          </Card>
        ) : (
          <div className="space-y-3">
            {onHoldItems.map(inv => (
              <OnHoldCard key={inv.id} inv={inv} />
            ))}
          </div>
        )
      )}

      {/* Confirmation modal */}
      {activeModal && (
        <ConfirmModal
          title={activeModal.action === 'approve' ? 'Approve Invoice with Override' : 'Reject Invoice'}
          confirmLabel={activeModal.action === 'approve' ? 'Approve' : 'Reject'}
          confirmClass={activeModal.action === 'approve'
            ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
            : 'bg-rose-600 hover:bg-rose-700 text-white'}
          disabled={!canSubmit}
          loading={submitting}
          error={modalError}
          body={
            <div className="space-y-3 text-sm">
              <p className="text-slate-600">
                Are you sure you want to {activeModal.action === 'approve' ? 'approve' : 'reject'} invoice{' '}
                <span className="font-semibold text-slate-800">{activeModal.invoice.invoice_number || activeModal.invoice.filename}</span>?
              </p>
              <div>
                <label htmlFor="reviewer-name-input" className="block text-xs font-semibold text-slate-700 mb-1">
                  Reviewer name <span className="text-rose-600">*</span>
                </label>
                <input
                  id="reviewer-name-input"
                  type="text"
                  value={reviewer}
                  onChange={e => setReviewer(e.target.value)}
                  placeholder="Enter your name (2–60 chars)"
                  className="w-full border border-slate-200 rounded-lg px-3 py-1.5 text-xs bg-white text-slate-800"
                />
                {!isReviewerValid && reviewer.length > 0 && (
                  <p className="text-[11px] text-rose-600 mt-1">Reviewer name must be 2–60 characters.</p>
                )}
              </div>
              <div>
                <label htmlFor="review-note-input" className="block text-xs font-semibold text-slate-700 mb-1">
                  Note / description {activeModal.action === 'reject' ? <span className="text-rose-600">*</span> : '(optional)'}
                </label>
                <textarea
                  id="review-note-input"
                  rows={3}
                  value={note}
                  onChange={e => setNote(e.target.value)}
                  placeholder={activeModal.action === 'reject'
                    ? 'Explain why this invoice is being rejected (required)…'
                    : 'Optional note or approval justification…'}
                  className="w-full border border-slate-200 rounded-lg px-3 py-1.5 text-xs bg-white text-slate-800"
                />
              </div>
            </div>
          }
          onConfirm={handleConfirmAction}
          onCancel={() => {
            setActiveModal(null)
            setModalError(null)
          }}
        />
      )}

      <AnimatePresence>
        {toast && (
          <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} />
        )}
      </AnimatePresence>
    </div>
  )
}
