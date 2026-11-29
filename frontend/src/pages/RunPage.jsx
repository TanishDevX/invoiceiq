import React, { useEffect, useRef, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  ArrowLeft,
  ExternalLink,
  Copy,
  Check,
  ChevronDown,
  ChevronUp,
  FileText,
  AlertCircle,
  Receipt,
  Mail,
  ShieldAlert,
  Sparkles,
  Info,
  UserCheck,
  CheckCircle2,
  XCircle
} from 'lucide-react'
import { useRun } from '../hooks/useRun.jsx'
import { useMeta, getStageList } from '../meta.jsx'
import { deriveStages } from '../deriveStages'
import { DecisionBadge, StatusDot } from '../components/DecisionBadge'
import { PipelineTimeline } from '../components/PipelineTimeline'
import { Card, CardHeader, CardBody, Badge, Skeleton, SkeletonText, ErrorBanner, ReconnectingBanner, Spinner } from '../components/UI'
import { formatMoney, formatDate, formatDatetime, formatDuration, formatConfidence } from '../format'
import { invoiceFileUrl } from '../api'
import { getPoDisplayData } from '../runUtils'

const REASON_CODE_LABELS = {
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

function SparkBurst() {
  const prefersReduced = typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (prefersReduced) return null

  const particles = Array.from({ length: 20 })
  return (
    <div className="absolute inset-0 pointer-events-none overflow-hidden flex items-center justify-center z-20">
      {particles.map((_, i) => {
        const angle = (i / 20) * 360
        const rad = (angle * Math.PI) / 180
        const dist = 50 + Math.random() * 60
        const x = Math.cos(rad) * dist
        const y = Math.sin(rad) * dist
        const color = i % 2 === 0 ? '#10b981' : '#34d399'

        return (
          <motion.div
            key={i}
            initial={{ scale: 0, opacity: 1, x: 0, y: 0 }}
            animate={{ scale: [0, 1.2, 0], opacity: [1, 0.8, 0], x, y }}
            transition={{ duration: 0.9, ease: 'easeOut' }}
            style={{
              position: 'absolute',
              width: 6,
              height: 6,
              borderRadius: '50%',
              backgroundColor: color,
            }}
          />
        )
      })}
    </div>
  )
}

function DecisionTracePanel({ checks }) {
  if (!checks || checks.length === 0) return null
  return (
    <Card>
      <CardHeader>
        <h2 className="font-semibold text-slate-800 text-sm">Decision trace</h2>
      </CardHeader>
      <CardBody className="p-0">
        <ol className="divide-y divide-slate-100">
          {checks.map((chk, idx) => {
            const st = (chk.status || '').toLowerCase()
            const isPass = st === 'passed' || st === 'pass'
            const isWarn = st === 'warning' || st === 'flag'
            const badgeText = isPass ? 'PASS' : isWarn ? 'FLAG' : 'FAIL'
            const badgeClass = isPass
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : isWarn
              ? 'bg-amber-50 text-amber-700 border-amber-200'
              : 'bg-rose-50 text-rose-700 border-rose-200'
            const Icon = isPass ? CheckCircle2 : isWarn ? AlertCircle : XCircle
            const iconClass = isPass ? 'text-emerald-600' : isWarn ? 'text-amber-500' : 'text-rose-600'
            const rawDetail = chk.detail ?? chk.message ?? chk.reason
            const detail = typeof rawDetail === 'string'
              ? rawDetail
              : (rawDetail && typeof rawDetail === 'object' && Object.keys(rawDetail).length > 0 ? JSON.stringify(rawDetail) : '')
            return (
              <li key={idx} className="flex items-start gap-3 px-4 py-2.5 text-xs">
                <Icon size={15} className={`${iconClass} shrink-0 mt-0.5`} aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800 truncate">
                      {REASON_CODE_LABELS[chk.code] || chk.name || chk.code || `Rule ${idx + 1}`}
                    </span>
                    <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold border shrink-0 ${badgeClass}`}>
                      {badgeText}
                    </span>
                  </div>
                  {detail && <p className="text-slate-500 mt-0.5 break-words">{detail}</p>}
                </div>
              </li>
            )
          })}
        </ol>
      </CardBody>
    </Card>
  )
}

function AuditTrailPanel({ events }) {
  const [open, setOpen] = useState(false)
  return (
    <Card>
      <CardHeader className="py-2.5">
        <button
          type="button"
          onClick={() => setOpen(v => !v)}
          aria-expanded={open}
          className="w-full flex items-center justify-between text-left cursor-pointer"
        >
          <span className="font-semibold text-slate-800 text-sm">
            Audit trail ({events?.length || 0} events)
          </span>
          {open ? <ChevronUp size={16} className="text-slate-400" /> : <ChevronDown size={16} className="text-slate-400" />}
        </button>
      </CardHeader>
      {open && (
        <CardBody className="p-0">
          {!events || events.length === 0 ? (
            <p className="p-4 text-xs text-slate-400 italic">No audit events recorded.</p>
          ) : (
            <ul className="divide-y divide-slate-100 max-h-72 overflow-y-auto">
              {events.map((ev, idx) => (
                <li key={ev.id || idx} className="flex items-center justify-between gap-3 px-4 py-2 text-xs">
                  <div className="min-w-0">
                    <span className="font-mono font-medium text-slate-700">{ev.stage}</span>
                    {ev.message && <p className="text-slate-500 truncate">{ev.message}</p>}
                  </div>
                  <div className="text-right shrink-0">
                    <span className="text-[11px] font-medium text-slate-500 uppercase">{ev.status}</span>
                    {ev.created_at && (
                      <p className="text-[10px] text-slate-400 tabular-nums">{formatDatetime(ev.created_at)}</p>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      )}
    </Card>
  )
}

function ConfidenceBar({ score }) {
  if (score == null) return <span className="text-slate-400 text-xs">—</span>
  const pct = Math.round(score * 100)
  const low = pct < 70
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-1.5 bg-slate-200 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full ${low ? 'bg-amber-400' : 'bg-emerald-500'}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className={`text-xs tabular-nums ${low ? 'text-amber-700 font-medium' : 'text-slate-500'}`}>{pct}%</span>
    </div>
  )
}

function FieldRow({ label, value, confidence, missing }) {
  return (
    <tr className={`border-b border-slate-100 ${missing ? 'bg-rose-50/50' : ''}`}>
      <td className="py-2.5 pr-4 text-sm text-slate-500 font-medium whitespace-nowrap">{label}</td>
      <td className={`py-2.5 pr-4 text-sm ${missing ? 'text-rose-600 font-medium' : 'text-slate-800'}`}>
        {missing ? '— missing' : (value ?? '—')}
      </td>
      <td className="py-2.5"><ConfidenceBar score={confidence} /></td>
    </tr>
  )
}

function CopyButton({ text, label = 'Copy' }) {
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
      aria-label="Copy to clipboard"
    >
      {copied ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
      <span>{copied ? 'Copied' : label}</span>
    </button>
  )
}

function BudgetBar({ poTotal, invoiceAmt, currency = 'USD', approvedToDate = 0 }) {
  if (!poTotal) return null
  const invoiceTotal = invoiceAmt || 0
  const pct = Math.min(Math.round((invoiceTotal / poTotal) * 100), 100)
  const over = invoiceTotal > poTotal

  return (
    <div className="mt-3 bg-slate-50 p-3 rounded-lg border border-slate-100">
      <div className="flex justify-between text-xs text-slate-600 mb-1.5 font-medium">
        <span>Invoice vs PO Budget</span>
        <span className={`tabular-nums ${over ? 'text-rose-600 font-bold' : 'text-slate-700'}`}>
          {Math.round((invoiceTotal / poTotal) * 100)}%
        </span>
      </div>
      <div className="h-2.5 bg-slate-200 rounded-full overflow-hidden relative">
        <div
          className={`h-full rounded-full transition-all duration-300 ${over ? 'bg-rose-500' : 'bg-blue-600'}`}
          style={{ width: `${Math.min(pct, 100)}%` }}
        />
      </div>
      <div className="flex justify-between text-xs text-slate-400 mt-1.5 tabular-nums">
        <span>{formatMoney(0, currency)}</span>
        <span>PO Total: {formatMoney(poTotal, currency)}</span>
      </div>
    </div>
  )
}

function ElapsedTimer({ startedAt }) {
  const [elapsed, setElapsed] = useState(0)
  useEffect(() => {
    if (!startedAt) return
    const start = new Date(startedAt).getTime()
    const tick = () => setElapsed(Date.now() - start)
    tick()
    const id = setInterval(tick, 100)
    return () => clearInterval(id)
  }, [startedAt])
  return <span className="font-mono text-blue-600 font-medium tabular-nums">{formatDuration(elapsed)}</span>
}

export default function RunPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { meta } = useMeta()
  const { invoice, events, loading, error, reconnecting, retry } = useRun(id)
  const [docExpanded, setDocExpanded] = useState(false)
  const [showCelebration, setShowCelebration] = useState(false)
  const [shakeDecision, setShakeDecision] = useState(false)
  const wasProcessingRef = useRef(false)

  const metaStages = getStageList(meta)
  const stages = deriveStages(events, metaStages)

  const isDone = invoice?.status === 'completed' || invoice?.status === 'failed'
  const isProcessing = invoice?.status === 'processing' || invoice?.status === 'queued'

  // Track if this run was seen live processing to celebrate only on live completion
  useEffect(() => {
    if (isProcessing) {
      wasProcessingRef.current = true
    } else if (isDone && wasProcessingRef.current) {
      wasProcessingRef.current = false
      if (invoice?.decision === 'APPROVE') {
        setShowCelebration(true)
        const t = setTimeout(() => setShowCelebration(false), 1200)
        return () => clearTimeout(t)
      } else if (invoice?.decision === 'REJECT') {
        setShakeDecision(true)
        const t = setTimeout(() => setShakeDecision(false), 500)
        return () => clearTimeout(t)
      }
    }
  }, [isProcessing, isDone, invoice?.decision])

  // Find when processing started
  const startEvent = events.find(e => e.stage === 'read_document' && e.status === 'running')
  const startedAt = startEvent?.created_at || invoice?.created_at

  if (error && !invoice) {
    const is404 = error.includes('404') || error.toLowerCase().includes('not found')
    return (
      <div className="text-center py-24">
        <h1 className="text-2xl font-bold text-slate-800 mb-2">{is404 ? 'Run not found' : 'Error loading run'}</h1>
        <p className="text-slate-500 mb-6">{error}</p>
        <button onClick={() => navigate('/runs')} className="text-blue-600 hover:underline">← Back to runs</button>
      </div>
    )
  }

  const filename = invoice?.filename || 'Loading…'
  const decision = invoice?.decision
  const extracted = invoice?.extracted || {}
  const checks = invoice?.checks || []
  const reasons = invoice?.reasons || []
  const poData = getPoDisplayData(invoice?.po, invoice)
  const duplicateId = invoice?.duplicate_of_id || invoice?.duplicate_of?.id

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start gap-4 justify-between">
        <div className="flex items-start gap-3">
          <button
            onClick={() => navigate('/runs')}
            className="mt-1 p-1 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-slate-700 focus-visible:ring-blue-500"
            aria-label="Back to runs"
          >
            <ArrowLeft size={20} />
          </button>
          <div>
            <h1 className="text-xl font-bold text-slate-900">{filename}</h1>
            <div className="flex flex-wrap items-center gap-2 mt-1.5">
              {invoice?.status && (
                <Badge color={invoice.status === 'processing' ? 'blue' : invoice.status === 'completed' ? 'green' : 'gray'}>
                  {invoice.status}
                </Badge>
              )}
              {decision && <DecisionBadge decision={decision} />}
              {invoice?.processing_ms != null && (
                <span className="text-xs text-slate-400 tabular-nums">
                  {formatDuration(invoice.processing_ms)}
                </span>
              )}
              {isProcessing && startedAt && <ElapsedTimer startedAt={startedAt} />}
            </div>
          </div>
        </div>
        {invoice && (
          <a
            href={invoiceFileUrl(id)}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-700 font-medium hover:underline p-1.5 rounded"
            aria-label="Open original document"
          >
            <ExternalLink size={15} /> Open original
          </a>
        )}
      </div>

      {reconnecting && <ReconnectingBanner />}
      {error && invoice && <ErrorBanner message={error} onRetry={retry} />}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Left: Pipeline Timeline */}
        <div className="lg:col-span-2">
          <Card>
            <CardHeader className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-800 text-sm">Pipeline</h2>
              {events.length > 0 && (
                <span className="text-xs text-slate-400 font-mono tabular-nums">{events.length} events</span>
              )}
            </CardHeader>
            <CardBody className="p-3">
              {metaStages.length === 0 ? (
                <Skeleton className="h-64" />
              ) : (
                <PipelineTimeline
                  stages={stages}
                  elapsedMs={isProcessing ? undefined : null}
                />
              )}
            </CardBody>
          </Card>
        </div>

        {/* Right: Details (Decision, Extracted Fields, Rule Checks, PO, Email, Document) */}
        <div className="lg:col-span-3 space-y-5 min-h-0">

          {/* Decision Card */}
          {(decision || isProcessing || invoice) && (
            <Card className={`relative overflow-hidden ${shakeDecision ? 'animate-shake' : ''}`}>
              {showCelebration && <SparkBurst />}
              <CardBody>
                {!decision && isProcessing ? (
                  <SkeletonText lines={3} />
                ) : !decision ? (
                  <div className="flex items-center gap-2 text-slate-500 text-sm py-2">
                    <Info size={16} />
                    <span>No decision recorded for this invoice yet.</span>
                  </div>
                ) : (
                  <div className="space-y-3.5">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <motion.div
                        animate={showCelebration ? { scale: [1, 1.15, 1] } : {}}
                        transition={{ duration: 0.3 }}
                      >
                        <DecisionBadge decision={decision} size="lg" />
                      </motion.div>
                      {invoice?.reviewed_by && (
                        <Badge color={invoice.review_action === 'approve' ? 'green' : 'red'}>
                          Human: {invoice.review_action === 'approve' ? 'Approved' : 'Rejected'} by {invoice.reviewed_by}
                        </Badge>
                      )}
                      {invoice?.explanation_source && (
                        <Badge color={invoice.explanation_source === 'llm' ? 'blue' : 'gray'}>
                          {invoice.explanation_source === 'llm' ? '✦ AI-written' : 'Template'}
                        </Badge>
                      )}
                    </div>

                    {reasons.length > 0 && (
                      <div className="space-y-1.5 pt-1">
                        {reasons.map((r, i) => (
                          <div key={i} className="flex items-start gap-2">
                            <Badge color={r.severity === 'REJECT' ? 'red' : r.severity === 'HOLD' ? 'orange' : r.severity === 'REVIEW' ? 'amber' : 'gray'}>
                              {REASON_CODE_LABELS[r.code] || r.code}
                            </Badge>
                            <span className="text-sm text-slate-700 leading-snug">{r.message}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {invoice?.explanation ? (
                      <p className="text-sm text-slate-700 leading-relaxed border-t border-slate-100 pt-3">
                        {invoice.explanation}
                      </p>
                    ) : (
                      <p className="text-sm text-slate-400 italic border-t border-slate-100 pt-3">
                        No explanation available.
                      </p>
                    )}

                    {duplicateId && (
                      <div className="pt-2 border-t border-slate-100 flex items-center gap-1.5 text-sm">
                        <span className="text-slate-600">Duplicate of: </span>
                        <Link to={`/runs/${duplicateId}`} className="text-blue-600 font-medium hover:underline">
                          view original run #{duplicateId.slice(0, 8)}
                        </Link>
                      </div>
                    )}
                  </div>
                )}
              </CardBody>
            </Card>
          )}

          {/* Human review card (shown only when review_action is set) */}
          {invoice?.review_action && (
            <Card className={invoice.final_status === 'APPROVED' ? 'border-emerald-200' : 'border-rose-200'}>
              <CardHeader className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <UserCheck size={16} className="text-slate-600" />
                  <h2 className="font-semibold text-slate-800 text-sm">Human review</h2>
                </div>
                <Badge color={invoice.final_status === 'APPROVED' ? 'green' : 'red'}>
                  {invoice.final_status === 'APPROVED' ? <CheckCircle2 size={12} /> : <XCircle size={12} />}
                  <span>{invoice.final_status || invoice.review_action.toUpperCase()}</span>
                </Badge>
              </CardHeader>
              <CardBody className="space-y-2.5 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                  <span>
                    Reviewed by <strong className="text-slate-900">{invoice.reviewed_by || 'Unknown'}</strong>
                  </span>
                  {invoice.reviewed_at && (
                    <span className="text-slate-400">{formatDatetime(invoice.reviewed_at)}</span>
                  )}
                </div>
                {invoice.decision && (
                  <p className="text-xs text-slate-500">
                    System recommended: <span className="font-semibold text-slate-700">{invoice.decision}</span>
                  </p>
                )}
                {invoice.review_note && (
                  <div className="bg-slate-50 border border-slate-100 rounded-lg p-3 text-xs text-slate-700">
                    {invoice.review_note}
                  </div>
                )}
              </CardBody>
            </Card>
          )}

          {/* Extracted Fields */}
          <Card>
            <CardHeader>
              <h2 className="font-semibold text-slate-800 text-sm">Extracted Fields</h2>
            </CardHeader>
            <CardBody className="p-0">
              {!invoice ? (
                <div className="p-4"><SkeletonText lines={6} /></div>
              ) : (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm" aria-label="Extracted invoice fields">
                      <thead className="sr-only">
                        <tr><th>Field</th><th>Value</th><th>Confidence</th></tr>
                      </thead>
                      <tbody className="px-6 divide-y divide-slate-100">
                        {[
                          ['Invoice Number', extracted.invoice_number || invoice.invoice_number, extracted.confidence_scores?.invoice_number],
                          ['Invoice Date', formatDate(extracted.invoice_date || invoice.invoice_date), null],
                          ['Due Date', formatDate(extracted.due_date), null],
                          ['PO Reference', extracted.po_reference || invoice.po_number, null],
                          ['Vendor', extracted.vendor_name || invoice.vendor_id, extracted.confidence_scores?.vendor_name],
                          ['Vendor Tax ID', extracted.vendor_tax_id, null],
                          ['Currency', extracted.currency || invoice.currency, null],
                          ['Subtotal', formatMoney(extracted.subtotal, extracted.currency || invoice.currency), null],
                          ['Tax', formatMoney(extracted.tax, extracted.currency || invoice.currency), null],
                          ['Total', formatMoney(extracted.total != null ? extracted.total : invoice.total, extracted.currency || invoice.currency), extracted.confidence_scores?.total],
                          ['Payment Terms', extracted.payment_terms, null],
                        ].map(([label, value, confidence]) => (
                          <FieldRow
                            key={label}
                            label={label}
                            value={value}
                            confidence={confidence}
                            missing={value == null || value === '—'}
                          />
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {/* Line items */}
                  {extracted.line_items && extracted.line_items.length > 0 && (
                    <div className="border-t border-slate-100 px-6 py-3.5">
                      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">Line Items</p>
                      <div className="overflow-x-auto">
                        <table className="w-full text-xs" aria-label="Line items">
                          <thead>
                            <tr className="text-slate-400 border-b border-slate-100">
                              <th className="text-left pb-1.5 font-medium">Description</th>
                              <th className="text-right pb-1.5 font-medium">Qty</th>
                              <th className="text-right pb-1.5 font-medium">Unit</th>
                              <th className="text-right pb-1.5 font-medium">Amount</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-50 tabular-nums">
                            {extracted.line_items.map((li, i) => (
                              <tr key={i}>
                                <td className="py-1.5 text-slate-700">{li.description}</td>
                                <td className="py-1.5 text-right text-slate-500">{li.quantity}</td>
                                <td className="py-1.5 text-right text-slate-500">{formatMoney(li.unit_price, extracted.currency || invoice.currency)}</td>
                                <td className="py-1.5 text-right font-medium text-slate-800">{formatMoney(li.amount, extracted.currency || invoice.currency)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
                </>
              )}
            </CardBody>
          </Card>

          {/* Rule Checks */}
          <Card>
            <CardHeader>
              <h2 className="font-semibold text-slate-800 text-sm">Rule Checks</h2>
            </CardHeader>
            <CardBody className="p-3 space-y-2">
              {!invoice && <SkeletonText lines={4} />}
              {invoice && checks.length === 0 && (
                <p className="text-sm text-slate-400 italic p-2">No rule checks performed yet.</p>
              )}
              {checks.map((check, i) => (
                <CheckItem key={i} check={check} />
              ))}
            </CardBody>
          </Card>

          <DecisionTracePanel checks={checks} />

          <AuditTrailPanel events={events} />

          {/* PO & Budget */}
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <h2 className="font-semibold text-slate-800 text-sm">Purchase Order</h2>
                {poData.inferred && <Badge color="amber">Inferred</Badge>}
              </div>
            </CardHeader>
            <CardBody>
              {!invoice ? (
                <SkeletonText lines={3} />
              ) : !poData.hasPo ? (
                <div className="flex items-center gap-2 text-slate-500 text-sm py-2">
                  <Receipt size={16} className="text-slate-400" />
                  <span>{poData.emptyMessage}</span>
                </div>
              ) : (
                <>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5 text-sm">
                    <dt className="text-slate-500">PO Number</dt>
                    <dd className="font-medium text-slate-800">{poData.poNumber}</dd>
                    {poData.description && (
                      <>
                        <dt className="text-slate-500">Description</dt>
                        <dd className="text-slate-800">{poData.description}</dd>
                      </>
                    )}
                    {poData.vendor && (
                      <>
                        <dt className="text-slate-500">Vendor</dt>
                        <dd className="text-slate-800">{poData.vendor}</dd>
                      </>
                    )}
                    <dt className="text-slate-500">PO Total</dt>
                    <dd className="font-medium text-slate-800 tabular-nums">
                      {poData.poTotal != null ? formatMoney(poData.poTotal, poData.currency) : '—'}
                    </dd>
                    <dt className="text-slate-500">Status</dt>
                    <dd><Badge color="blue">{poData.status}</Badge></dd>
                    {poData.issuedDate && (
                      <>
                        <dt className="text-slate-500">Issued</dt>
                        <dd className="text-slate-800">{formatDate(poData.issuedDate)}</dd>
                      </>
                    )}
                  </dl>

                  {poData.poTotal != null && (
                    <BudgetBar
                      poTotal={poData.poTotal}
                      invoiceAmt={extracted.total != null ? extracted.total : invoice.total}
                      currency={poData.currency}
                      approvedToDate={poData.approvedToDate}
                    />
                  )}

                  {poData.lines && poData.lines.length > 0 && (
                    <div className="mt-4 border-t border-slate-100 pt-3">
                      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">PO Lines</p>
                      <table className="w-full text-xs">
                        <tbody className="divide-y divide-slate-50 tabular-nums">
                          {poData.lines.map((line, i) => (
                            <tr key={i}>
                              <td className="py-1 text-slate-700">{line.description}</td>
                              <td className="py-1 text-right text-slate-500">× {line.qty}</td>
                              <td className="py-1 text-right font-medium">{formatMoney(line.unit_price, poData.currency)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </>
              )}
            </CardBody>
          </Card>

          {/* Email Draft */}
          {invoice?.email_draft && (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Mail size={16} className="text-slate-500" />
                    <h2 className="font-semibold text-slate-800 text-sm">Vendor Email Draft</h2>
                  </div>
                  <CopyButton text={invoice.email_draft} label="Copy Draft" />
                </div>
              </CardHeader>
              <CardBody>
                <pre className="text-sm text-slate-700 whitespace-pre-wrap font-sans leading-relaxed bg-slate-50 rounded-lg p-3.5 border border-slate-100">
                  {invoice.email_draft}
                </pre>
              </CardBody>
            </Card>
          )}

          {/* Document Preview */}
          {invoice && (
            <Card>
              <button
                type="button"
                className="w-full flex items-center justify-between px-6 py-4 text-sm font-semibold text-slate-800 hover:bg-slate-50 rounded-xl cursor-pointer"
                onClick={() => setDocExpanded(e => !e)}
                aria-expanded={docExpanded}
                aria-controls="doc-preview"
              >
                <div className="flex items-center gap-2">
                  <FileText size={16} className="text-slate-500" />
                  <span>Document Preview</span>
                </div>
                {docExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </button>
              <AnimatePresence>
                {docExpanded && (
                  <motion.div
                    id="doc-preview"
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.2 }}
                    className="border-t border-slate-100 overflow-hidden"
                  >
                    <iframe
                      src={invoiceFileUrl(id)}
                      title="Invoice document preview"
                      className="w-full h-96 rounded-b-xl"
                    />
                  </motion.div>
                )}
              </AnimatePresence>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}

function CheckItem({ check }) {
  const [expanded, setExpanded] = useState(false)
  const details = check.details || check.detail
  const hasDetail = details && typeof details === 'object' && Object.keys(details).length > 0
  const statusColor = check.status === 'pass' ? 'green' : check.status === 'warning' ? 'amber' : check.status === 'failed' ? 'red' : 'gray'

  return (
    <div className={`rounded-xl border transition-colors ${
      check.status === 'failed' ? 'border-rose-200 bg-rose-50/40' :
      check.status === 'warning' ? 'border-amber-200 bg-amber-50/40' :
      'border-slate-100 bg-white hover:border-slate-200'
    }`}>
      <button
        type="button"
        className={`w-full text-left px-3.5 py-2.5 flex items-center gap-2.5 rounded-xl ${hasDetail ? 'cursor-pointer' : 'cursor-default'}`}
        onClick={() => hasDetail && setExpanded(e => !e)}
        aria-expanded={hasDetail ? expanded : undefined}
      >
        <StatusDot status={check.status === 'pass' ? 'passed' : check.status} size={16} />
        <span className="text-sm font-medium text-slate-800 flex-1">{check.name}</span>
        {check.code && <Badge color={statusColor}>{check.code}</Badge>}
        {hasDetail && (
          <span className="text-slate-400 p-0.5">
            {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </span>
        )}
      </button>

      {check.message && (
        <p className="text-xs text-slate-500 px-3.5 pb-2.5 ml-6">{check.message}</p>
      )}

      <AnimatePresence>
        {expanded && hasDetail && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="overflow-hidden border-t border-slate-100/80 px-3.5 py-2 bg-slate-50/60 rounded-b-xl"
          >
            <dl className="ml-6 space-y-1">
              {Object.entries(details).map(([k, v]) => (
                <div key={k} className="flex gap-2 text-xs">
                  <dt className="text-slate-400 shrink-0 font-medium">{k}:</dt>
                  <dd className="text-slate-700 font-mono break-all">{JSON.stringify(v)}</dd>
                </div>
              ))}
            </dl>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
