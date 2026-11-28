import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { FileText, ChevronRight } from 'lucide-react'
import { getInvoices } from '../api'
import { DecisionBadge } from '../components/DecisionBadge'
import { Card, ErrorBanner, Skeleton, Badge } from '../components/UI'
import { formatMoney, formatDuration, formatDatetime } from '../format'

const DECISIONS = ['APPROVE', 'REVIEW', 'HOLD', 'REJECT']
const STATUSES = ['queued', 'processing', 'completed', 'failed']
const LIMIT = 20

function FilterSelect({ label, value, options, onChange }) {
  return (
    <label className="flex items-center gap-2 text-sm text-gray-600">
      {label}:
      <select
        value={value}
        onChange={e => onChange(e.target.value)}
        className="border border-gray-200 rounded px-2 py-1 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-400"
        aria-label={label}
      >
        <option value="">All</option>
        {options.map(o => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  )
}

export default function RunsPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const refreshRef = useRef(null)

  const decision = searchParams.get('decision') || ''
  const status = searchParams.get('status') || ''
  const offset = parseInt(searchParams.get('offset') || '0', 10)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const d = await getInvoices({ decision: decision || undefined, status: status || undefined, limit: LIMIT, offset })
      setData(d)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [decision, status, offset])

  // Initial load + auto-refresh if any rows are active
  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!data) return
    const hasActive = data.invoices?.some(inv => inv.status === 'queued' || inv.status === 'processing')
    if (hasActive) {
      refreshRef.current = setTimeout(() => load(), 3000)
    }
    return () => { if (refreshRef.current) clearTimeout(refreshRef.current) }
  }, [data, load])

  function setFilter(key, val) {
    const p = new URLSearchParams(searchParams)
    if (val) p.set(key, val)
    else p.delete(key)
    p.delete('offset')
    setSearchParams(p)
  }

  function setOffset(newOffset) {
    const p = new URLSearchParams(searchParams)
    p.set('offset', String(newOffset))
    setSearchParams(p)
  }

  const invoices = data?.invoices || []
  const total = data?.total ?? 0
  const totalPages = Math.ceil(total / LIMIT)
  const currentPage = Math.floor(offset / LIMIT) + 1

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Runs</h1>
          <p className="text-sm text-gray-500 mt-1">{total} total run{total !== 1 ? 's' : ''}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <FilterSelect label="Decision" value={decision} options={DECISIONS} onChange={v => setFilter('decision', v)} />
          <FilterSelect label="Status" value={status} options={STATUSES} onChange={v => setFilter('status', v)} />
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <Card>
        {loading && !data ? (
          <div className="p-6 space-y-3">
            {Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-12" />)}
          </div>
        ) : invoices.length === 0 ? (
          <div className="text-center py-16">
            <FileText size={40} className="mx-auto text-gray-300 mb-3" />
            <p className="text-gray-500">No runs yet.</p>
            <button onClick={() => navigate('/')} className="mt-2 text-blue-600 hover:underline text-sm">Process an invoice →</button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm" aria-label="Invoice runs table">
              <thead className="border-b border-gray-100">
                <tr className="text-left">
                  <th className="px-4 py-3 font-medium text-gray-500">Time</th>
                  <th className="px-4 py-3 font-medium text-gray-500">File</th>
                  <th className="px-4 py-3 font-medium text-gray-500">Vendor</th>
                  <th className="px-4 py-3 font-medium text-gray-500">Invoice #</th>
                  <th className="px-4 py-3 font-medium text-gray-500 text-right">Total</th>
                  <th className="px-4 py-3 font-medium text-gray-500">Decision</th>
                  <th className="px-4 py-3 font-medium text-gray-500">Status</th>
                  <th className="px-4 py-3 font-medium text-gray-500 text-right">Time</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {invoices.map(inv => (
                  <tr
                    key={inv.id}
                    onClick={() => navigate(`/runs/${inv.id}`)}
                    className="hover:bg-blue-50 cursor-pointer transition-colors"
                    tabIndex={0}
                    onKeyDown={e => e.key === 'Enter' && navigate(`/runs/${inv.id}`)}
                    aria-label={`Run: ${inv.filename}`}
                  >
                    <td className="px-4 py-3 text-gray-400 text-xs whitespace-nowrap">{formatDatetime(inv.created_at)}</td>
                    <td className="px-4 py-3 text-gray-800 font-medium max-w-xs truncate">{inv.filename}</td>
                    <td className="px-4 py-3 text-gray-600 max-w-xs truncate">{inv.vendor_name || '—'}</td>
                    <td className="px-4 py-3 text-gray-600 font-mono text-xs">{inv.invoice_number || '—'}</td>
                    <td className="px-4 py-3 text-right text-gray-800">{inv.total != null ? formatMoney(inv.total, inv.currency) : '—'}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-col gap-1">
                        {inv.decision ? <DecisionBadge decision={inv.decision} size="sm" /> : <span className="text-gray-400">—</span>}
                        {inv.reviewed_by && (
                          <span className={`text-[10px] font-semibold ${inv.review_action === 'approve' ? 'text-emerald-700' : 'text-red-700'}`}>
                            Human: {inv.review_action === 'approve' ? 'Approved' : 'Rejected'}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge color={inv.status === 'processing' || inv.status === 'queued' ? 'blue' : inv.status === 'completed' ? 'green' : 'gray'}>
                        {inv.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-right text-gray-400 text-xs">{inv.processing_ms != null ? formatDuration(inv.processing_ms) : '—'}</td>
                    <td className="px-4 py-3"><ChevronRight size={16} className="text-gray-300" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="border-t border-gray-100 px-4 py-3 flex items-center justify-between text-sm text-gray-600">
            <span>Page {currentPage} of {totalPages}</span>
            <div className="flex gap-2">
              <button
                onClick={() => setOffset(Math.max(0, offset - LIMIT))}
                disabled={offset === 0}
                className="px-3 py-1 rounded border border-gray-200 disabled:opacity-40"
                aria-label="Previous page"
              >
                ← Prev
              </button>
              <button
                onClick={() => setOffset(offset + LIMIT)}
                disabled={offset + LIMIT >= total}
                className="px-3 py-1 rounded border border-gray-200 disabled:opacity-40"
                aria-label="Next page"
              >
                Next →
              </button>
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}
