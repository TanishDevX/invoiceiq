import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { FileText, ChevronRight, Filter } from 'lucide-react'
import { getInvoices } from '../api'
import { DecisionBadge } from '../components/DecisionBadge'
import { Card, ErrorBanner, Skeleton, Badge } from '../components/UI'
import { formatMoney, formatDuration, formatDatetime } from '../format'

const DECISIONS = ['APPROVE', 'REVIEW', 'HOLD', 'REJECT']
const STATUSES = ['queued', 'processing', 'completed', 'failed']
const LIMIT = 20

function FilterSelect({ label, value, options, onChange }) {
  return (
    <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
      <span>{label}:</span>
      <select
        value={value}
        onChange={e => onChange(e.target.value)}
        className="border border-slate-200 rounded-lg px-2.5 py-1 text-xs bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 shadow-2xs"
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

  useEffect(() => {
    load()
    if (refreshRef.current) clearInterval(refreshRef.current)
    refreshRef.current = setInterval(load, 5000)
    return () => {
      if (refreshRef.current) clearInterval(refreshRef.current)
    }
  }, [load])

  function setFilter(key, val) {
    const next = new URLSearchParams(searchParams)
    if (val) next.set(key, val)
    else next.delete(key)
    next.set('offset', '0')
    setSearchParams(next)
  }

  function setPage(newOffset) {
    const next = new URLSearchParams(searchParams)
    next.set('offset', String(newOffset))
    setSearchParams(next)
  }

  const items = data || []
  const hasMore = items.length === LIMIT
  const page = Math.floor(offset / LIMIT) + 1

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Invoice Runs</h1>
          <p className="text-slate-500 text-sm mt-0.5">History of all processed invoices and decisions.</p>
        </div>

        {/* Filters */}
        <div className="flex items-center gap-3 bg-white border border-slate-200 rounded-xl px-3.5 py-2 shadow-2xs">
          <Filter size={14} className="text-slate-400" />
          <FilterSelect
            label="Decision"
            value={decision}
            options={DECISIONS}
            onChange={v => setFilter('decision', v)}
          />
          <div className="w-px h-4 bg-slate-200" />
          <FilterSelect
            label="Status"
            value={status}
            options={STATUSES}
            onChange={v => setFilter('status', v)}
          />
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <Card className="overflow-hidden shadow-xs">
        <div className="overflow-x-auto max-h-[70vh] overflow-y-auto">
          <table className="w-full text-sm text-left" aria-label="Invoice runs list">
            {/* Sticky table header */}
            <thead className="bg-slate-50 text-slate-600 font-semibold text-xs border-b border-slate-200 sticky top-0 z-10 shadow-xs">
              <tr>
                <th className="px-6 py-3.5 whitespace-nowrap">File / Vendor</th>
                <th className="px-4 py-3.5 whitespace-nowrap">Date</th>
                <th className="px-4 py-3.5 whitespace-nowrap text-right">Total</th>
                <th className="px-4 py-3.5 whitespace-nowrap">Status</th>
                <th className="px-4 py-3.5 whitespace-nowrap">Decision</th>
                <th className="px-4 py-3.5 whitespace-nowrap text-right">Duration</th>
                <th className="px-4 py-3.5"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && !data ? (
                Array.from({ length: 6 }).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    <td className="px-6 py-4"><Skeleton className="h-4 w-40" /></td>
                    <td className="px-4 py-4"><Skeleton className="h-4 w-20" /></td>
                    <td className="px-4 py-4 text-right"><Skeleton className="h-4 w-16 ml-auto" /></td>
                    <td className="px-4 py-4"><Skeleton className="h-4 w-16" /></td>
                    <td className="px-4 py-4"><Skeleton className="h-4 w-20" /></td>
                    <td className="px-4 py-4 text-right"><Skeleton className="h-4 w-12 ml-auto" /></td>
                    <td className="px-4 py-4"></td>
                  </tr>
                ))
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-12 text-slate-400 italic">
                    No runs found matching current filters.
                  </td>
                </tr>
              ) : (
                items.map((row, idx) => {
                  const duration = row.finished_at && row.created_at
                    ? new Date(row.finished_at) - new Date(row.created_at)
                    : null

                  return (
                    <motion.tr
                      key={row.id}
                      initial={idx < 8 ? { opacity: 0, y: 4 } : false}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.15, delay: idx < 8 ? idx * 0.03 : 0 }}
                      onClick={() => navigate(`/runs/${row.id}`)}
                      className="hover:bg-blue-50/40 cursor-pointer transition-colors"
                      tabIndex={0}
                      role="button"
                      onKeyDown={e => e.key === 'Enter' && navigate(`/runs/${row.id}`)}
                      aria-label={`View run for ${row.filename}`}
                    >
                      <td className="px-6 py-3.5">
                        <div className="flex items-center gap-2.5">
                          <FileText size={15} className="text-slate-400 shrink-0" />
                          <div className="min-w-0">
                            <p className="font-semibold text-slate-800 text-xs truncate max-w-xs">{row.filename}</p>
                            <p className="text-2xs text-slate-500 truncate">{row.vendor_name || row.vendor_id || '—'}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 text-xs text-slate-500 whitespace-nowrap tabular-nums">
                        {formatDatetime(row.created_at)}
                      </td>
                      <td className="px-4 py-3.5 text-xs font-semibold text-slate-800 text-right whitespace-nowrap tabular-nums">
                        {row.total != null ? formatMoney(row.total, row.currency) : '—'}
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <Badge color={row.status === 'completed' ? 'green' : row.status === 'processing' ? 'blue' : 'gray'}>
                          {row.final_status || row.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <div className="space-y-0.5">
                          {row.decision ? (
                            <DecisionBadge decision={row.decision} size="sm" />
                          ) : (
                            <span className="text-xs text-slate-400">—</span>
                          )}
                          {row.reviewed_by && (
                            <p className="text-[11px] text-slate-500">
                              Reviewed by {row.reviewed_by}
                            </p>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3.5 text-xs text-slate-500 font-mono text-right whitespace-nowrap tabular-nums">
                        {duration != null ? formatDuration(duration) : '—'}
                      </td>
                      <td className="px-4 py-3.5 text-right text-slate-400">
                        <ChevronRight size={15} />
                      </td>
                    </motion.tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between px-6 py-3 border-t border-slate-100 bg-white text-xs text-slate-500">
          <span>Page {page}</span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setPage(Math.max(0, offset - LIMIT))}
              className="px-3 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-40 disabled:pointer-events-none transition-colors"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={!hasMore}
              onClick={() => setPage(offset + LIMIT)}
              className="px-3 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-40 disabled:pointer-events-none transition-colors"
            >
              Next
            </button>
          </div>
        </div>
      </Card>
    </div>
  )
}
