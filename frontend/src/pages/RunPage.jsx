import React, { useEffect, useRef, useState } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { ArrowLeft, ExternalLink, Copy, Check, ChevronDown, ChevronUp } from 'lucide-react'
import { useRun } from '../hooks/useRun.jsx'
import { useMeta, getStageList } from '../meta.jsx'
import { deriveStages } from '../deriveStages'
import { DecisionBadge, StatusDot } from '../components/DecisionBadge'
import { PipelineTimeline } from '../components/PipelineTimeline'
import { Card, CardHeader, CardBody, Badge, Skeleton, SkeletonText, ErrorBanner, ReconnectingBanner, Spinner } from '../components/UI'
import { formatMoney, formatDate, formatDuration, formatConfidence } from '../format'
import { invoiceFileUrl } from '../api'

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

function ConfidenceBar({ score }) {
  if (score == null) return <span className="text-gray-400 text-xs">—</span>
  const pct = Math.round(score * 100)
  const low = pct < 70
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-1.5 bg-gray-200 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full ${low ? 'bg-amber-400' : 'bg-emerald-500'}`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className={`text-xs ${low ? 'text-amber-700 font-medium' : 'text-gray-500'}`}>{pct}%</span>
    </div>
  )
}

function FieldRow({ label, value, confidence, missing }) {
  return (
    <tr className={`border-b border-gray-100 ${missing ? 'bg-red-50' : ''}`}>
      <td className="py-2 pr-4 text-sm text-gray-500 font-medium whitespace-nowrap">{label}</td>
      <td className={`py-2 pr-4 text-sm ${missing ? 'text-red-500 font-medium' : 'text-gray-800'}`}>
        {missing ? '— missing' : (value ?? '—')}
      </td>
      <td className="py-2"><ConfidenceBar score={confidence} /></td>
    </tr>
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
      onClick={doCopy}
      className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-gray-800 border border-gray-200 rounded px-2 py-1"
      aria-label="Copy to clipboard"
    >
      {copied ? <Check size={12} className="text-emerald-500" /> : <Copy size={12} />}
      {copied ? 'Copied' : 'Copy'}
    </button>
  )
}

function BudgetBar({ po, invoiceTotal }) {
  if (!po) return null
  const poTotal = po.amount || 0
  if (!poTotal) return null

  const invoiceAmt = invoiceTotal || 0
  const approvedSoFar = 0 // Not returned by API, treat as just this invoice
  const pct = Math.min((invoiceAmt / poTotal) * 100, 100)
  const over = invoiceAmt > poTotal

  return (
    <div className="mt-3">
      <div className="flex justify-between text-xs text-gray-500 mb-1">
        <span>This invoice vs PO total</span>
        <span className={over ? 'text-red-600 font-medium' : ''}>{Math.round((invoiceAmt / poTotal) * 100)}%</span>
      </div>
      <div className="h-3 bg-gray-200 rounded-full overflow-hidden relative">
        <div
          className={`h-full rounded-full ${over ? 'bg-red-500' : 'bg-blue-500'}`}
          style={{ width: `${Math.min(pct, 100)}%` }}
        />
        {!over && (
          <div className="absolute right-0 top-0 h-full w-px bg-gray-400" title="100% of PO" />
        )}
      </div>
      <div className="flex justify-between text-xs text-gray-400 mt-1">
        <span>$0</span>
        <span>{formatMoney(po.amount, po.currency)}</span>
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
  return <span className="font-mono text-blue-600">{formatDuration(elapsed)}</span>
}

export default function RunPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { meta } = useMeta()
  const { invoice, events, loading, error, reconnecting, retry } = useRun(id)
  const [docExpanded, setDocExpanded] = useState(false)
  const metaStages = getStageList(meta)
  const stages = deriveStages(events, metaStages)

  const isDone = invoice?.status === 'completed' || invoice?.status === 'failed'
  const isProcessing = invoice?.status === 'processing' || invoice?.status === 'queued'

  // Find when processing started
  const startEvent = events.find(e => e.stage === 'read_document' && e.status === 'running')
  const startedAt = startEvent?.created_at || invoice?.created_at

  if (error && !invoice) {
    const is404 = error.includes('404') || error.toLowerCase().includes('not found')
    return (
      <div className="text-center py-24">
        <h1 className="text-2xl font-bold text-gray-800 mb-2">{is404 ? 'Run not found' : 'Error loading run'}</h1>
        <p className="text-gray-500 mb-6">{error}</p>
        <button onClick={() => navigate('/runs')} className="text-blue-600 hover:underline">← Back to runs</button>
      </div>
    )
  }

  const filename = invoice?.filename || 'Loading…'
  const decision = invoice?.decision
  const extracted = invoice?.extracted || {}
  const checks = invoice?.checks || []
  const reasons = invoice?.reasons || []
  const po = invoice?.po
  const vendor = invoice?.vendor
  const duplicateId = invoice?.duplicate_of_id

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start gap-4 justify-between">
        <div className="flex items-start gap-3">
          <button
            onClick={() => navigate('/runs')}
            className="mt-1 p-1 rounded hover:bg-gray-100 text-gray-400 hover:text-gray-700"
            aria-label="Back to runs"
          >
            <ArrowLeft size={20} />
          </button>
          <div>
            <h1 className="text-xl font-bold text-gray-900">{filename}</h1>
            <div className="flex flex-wrap items-center gap-2 mt-1">
              {invoice?.status && (
                <Badge color={invoice.status === 'processing' ? 'blue' : invoice.status === 'completed' ? 'green' : 'gray'}>
                  {invoice.status}
                </Badge>
              )}
              {decision && <DecisionBadge decision={decision} />}
              {invoice?.processing_ms != null && (
                <span className="text-xs text-gray-400">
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
            className="flex items-center gap-1.5 text-sm text-blue-600 hover:underline"
            aria-label="Open original document"
          >
            <ExternalLink size={14} /> Open original
          </a>
        )}
      </div>

      {reconnecting && <ReconnectingBanner />}
      {error && invoice && <ErrorBanner message={error} onRetry={retry} />}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Left: Pipeline Timeline */}
        <div className="lg:col-span-2">
          <Card>
            <CardHeader>
              <h2 className="font-semibold text-gray-800 text-sm">Pipeline</h2>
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

        {/* Right: Details */}
        <div className="lg:col-span-3 space-y-4">

          {/* Decision Card */}
          {(decision || isProcessing) && (
            <Card>
              <CardBody>
                {!decision ? (
                  <SkeletonText lines={3} />
                ) : (
                  <div className="space-y-3">
                    <div className="flex items-center gap-3">
                      <DecisionBadge decision={decision} size="lg" />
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
                      <div className="space-y-1.5">
                        {reasons.map((r, i) => (
                          <div key={i} className="flex items-start gap-2">
                            <Badge color={r.severity === 'REJECT' ? 'red' : r.severity === 'HOLD' ? 'orange' : r.severity === 'REVIEW' ? 'amber' : 'gray'}>
                              {REASON_CODE_LABELS[r.code] || r.code}
                            </Badge>
                            <span className="text-sm text-gray-700">{r.message}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {invoice?.explanation && (
                      <p className="text-sm text-gray-700 leading-relaxed border-t border-gray-100 pt-3">
                        {invoice.explanation}
                      </p>
                    )}

                    {duplicateId && (
                      <div className="pt-2 border-t border-gray-100">
                        <span className="text-sm text-gray-600">Duplicate of: </span>
                        <Link to={`/runs/${duplicateId}`} className="text-sm text-blue-600 hover:underline">
                          view original run
                        </Link>
                      </div>
                    )}
                  </div>
                )}
              </CardBody>
            </Card>
          )}

          {/* Extracted Fields */}
          <Card>
            <CardHeader>
              <h2 className="font-semibold text-gray-800 text-sm">Extracted Fields</h2>
            </CardHeader>
            <CardBody className="p-0">
              {!invoice ? (
                <div className="p-4"><SkeletonText lines={6} /></div>
              ) : (
                <>
                  <table className="w-full text-sm" aria-label="Extracted invoice fields">
                    <thead className="sr-only">
                      <tr><th>Field</th><th>Value</th><th>Confidence</th></tr>
                    </thead>
                    <tbody className="px-6 divide-y divide-gray-50">
                      {[
                        ['Invoice Number', extracted.invoice_number, extracted.confidence_scores?.invoice_number],
                        ['Invoice Date', formatDate(extracted.invoice_date), null],
                        ['Due Date', formatDate(extracted.due_date), null],
                        ['PO Reference', extracted.po_reference, null],
                        ['Vendor', extracted.vendor_name, extracted.confidence_scores?.vendor_name],
                        ['Vendor Tax ID', extracted.vendor_tax_id, null],
                        ['Currency', extracted.currency, null],
                        ['Subtotal', formatMoney(extracted.subtotal, extracted.currency), null],
                        ['Tax', formatMoney(extracted.tax, extracted.currency), null],
                        ['Total', formatMoney(extracted.total, extracted.currency), extracted.confidence_scores?.total],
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

                  {/* Line items */}
                  {extracted.line_items && extracted.line_items.length > 0 && (
                    <div className="border-t border-gray-100 px-6 py-3">
                      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Line Items</p>
                      <table className="w-full text-xs" aria-label="Line items">
                        <thead>
                          <tr className="text-gray-400">
                            <th className="text-left pb-1 font-medium">Description</th>
                            <th className="text-right pb-1 font-medium">Qty</th>
                            <th className="text-right pb-1 font-medium">Unit</th>
                            <th className="text-right pb-1 font-medium">Amount</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-gray-50">
                          {extracted.line_items.map((li, i) => (
                            <tr key={i}>
                              <td className="py-1 text-gray-700">{li.description}</td>
                              <td className="py-1 text-right text-gray-500">{li.quantity}</td>
                              <td className="py-1 text-right text-gray-500">{formatMoney(li.unit_price, extracted.currency)}</td>
                              <td className="py-1 text-right font-medium text-gray-800">{formatMoney(li.amount, extracted.currency)}</td>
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

          {/* Checks */}
          {(checks.length > 0 || isProcessing) && (
            <Card>
              <CardHeader>
                <h2 className="font-semibold text-gray-800 text-sm">Rule Checks</h2>
              </CardHeader>
              <CardBody className="p-3 space-y-2">
                {checks.length === 0 && isProcessing && <SkeletonText lines={4} />}
                {checks.map((check, i) => (
                  <CheckItem key={i} check={check} />
                ))}
              </CardBody>
            </Card>
          )}

          {/* PO & Budget */}
          {(po || isProcessing) && (
            <Card>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <h2 className="font-semibold text-gray-800 text-sm">Purchase Order</h2>
                  {invoice?.po_inferred && <Badge color="amber">Inferred</Badge>}
                </div>
              </CardHeader>
              <CardBody>
                {!po ? (
                  <SkeletonText lines={3} />
                ) : (
                  <>
                    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                      <dt className="text-gray-500">PO Number</dt><dd className="font-medium">{po.po_number}</dd>
                      <dt className="text-gray-500">Description</dt><dd>{po.description}</dd>
                      <dt className="text-gray-500">Vendor</dt><dd>{po.vendor_id}</dd>
                      <dt className="text-gray-500">PO Total</dt><dd className="font-medium">{formatMoney(po.amount, po.currency)}</dd>
                      <dt className="text-gray-500">Status</dt><dd><Badge>{po.status}</Badge></dd>
                      <dt className="text-gray-500">Issued</dt><dd>{formatDate(po.issued_date)}</dd>
                    </dl>
                    <BudgetBar po={po} invoiceTotal={extracted.total} />
                    {po.lines && po.lines.length > 0 && (
                      <div className="mt-3 border-t border-gray-100 pt-3">
                        <p className="text-xs font-semibold text-gray-500 uppercase mb-2">PO Lines</p>
                        <table className="w-full text-xs">
                          <tbody className="divide-y divide-gray-50">
                            {po.lines.map((line, i) => (
                              <tr key={i}>
                                <td className="py-1 text-gray-700">{line.description}</td>
                                <td className="py-1 text-right text-gray-500">× {line.qty}</td>
                                <td className="py-1 text-right font-medium">{formatMoney(line.unit_price, po.currency)}</td>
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
          )}

          {/* Email Draft */}
          {invoice?.email_draft && (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold text-gray-800 text-sm">Vendor Email Draft</h2>
                  <CopyButton text={invoice.email_draft} />
                </div>
              </CardHeader>
              <CardBody>
                <pre className="text-sm text-gray-700 whitespace-pre-wrap font-sans leading-relaxed bg-gray-50 rounded p-3">
                  {invoice.email_draft}
                </pre>
              </CardBody>
            </Card>
          )}

          {/* Document Preview */}
          {invoice && (
            <Card>
              <button
                className="w-full flex items-center justify-between px-6 py-4 text-sm font-semibold text-gray-800"
                onClick={() => setDocExpanded(e => !e)}
                aria-expanded={docExpanded}
                aria-controls="doc-preview"
              >
                Document Preview
                {docExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </button>
              {docExpanded && (
                <div id="doc-preview" className="border-t border-gray-100">
                  {invoice.content_type === 'application/pdf' ? (
                    <iframe
                      src={invoiceFileUrl(id)}
                      title="Invoice document"
                      className="w-full h-96 rounded-b-xl"
                    />
                  ) : (
                    <img
                      src={invoiceFileUrl(id)}
                      alt="Invoice document"
                      className="w-full object-contain max-h-96 p-4"
                    />
                  )}
                </div>
              )}
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}

function CheckItem({ check }) {
  const [expanded, setExpanded] = useState(false)
  const hasDetail = check.details && Object.keys(check.details).length > 0
  const statusColor = check.status === 'pass' ? 'green' : check.status === 'warning' ? 'amber' : check.status === 'failed' ? 'red' : 'gray'

  return (
    <div className={`rounded-lg border px-3 py-2 ${
      check.status === 'failed' ? 'border-red-100 bg-red-50' :
      check.status === 'warning' ? 'border-amber-100 bg-amber-50' :
      'border-gray-100 bg-white'
    }`}>
      <div
        className={`flex items-center gap-2 ${hasDetail ? 'cursor-pointer' : ''}`}
        onClick={() => hasDetail && setExpanded(e => !e)}
      >
        <StatusDot status={check.status === 'pass' ? 'passed' : check.status} size={15} />
        <span className="text-sm font-medium text-gray-700 flex-1">{check.name}</span>
        {check.code && <Badge color={statusColor}>{check.code}</Badge>}
        {hasDetail && (expanded ? <ChevronUp size={13} className="text-gray-400" /> : <ChevronDown size={13} className="text-gray-400" />)}
      </div>
      {check.message && (
        <p className="text-xs text-gray-500 mt-0.5 ml-6">{check.message}</p>
      )}
      {expanded && hasDetail && (
        <dl className="mt-2 ml-6 space-y-0.5">
          {Object.entries(check.details).map(([k, v]) => (
            <div key={k} className="flex gap-2 text-xs">
              <dt className="text-gray-400 shrink-0">{k}:</dt>
              <dd className="text-gray-700 font-mono">{JSON.stringify(v)}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  )
}
