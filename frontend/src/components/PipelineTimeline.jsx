import React, { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  FileText,
  ScanText,
  ShieldCheck,
  Building2,
  Copy,
  Receipt,
  Calculator,
  Gavel,
  Sparkles,
  Save,
  ChevronDown,
  ChevronRight,
  CheckCircle2,
  XCircle,
  Loader2,
  MinusCircle
} from 'lucide-react'
import { formatDuration } from '../format'

const STAGE_ICONS = {
  read_document: FileText,
  extract_fields: ScanText,
  validate_fields: ShieldCheck,
  check_vendor: Building2,
  check_duplicate: Copy,
  match_po: Receipt,
  check_amounts: Calculator,
  decide: Gavel,
  explain: Sparkles,
  save_result: Save,
}

function DetailValue({ value }) {
  if (value === null || value === undefined) return <span className="text-slate-400">—</span>
  if (typeof value === 'boolean') return <span>{value ? 'Yes' : 'No'}</span>
  if (typeof value === 'object') return (
    <code className="text-xs bg-slate-100 text-slate-800 px-1 py-0.5 rounded font-mono">{JSON.stringify(value)}</code>
  )
  return <span>{String(value)}</span>
}

function StageDetail({ detail }) {
  const [showRaw, setShowRaw] = useState(false)
  if (!detail || Object.keys(detail).length === 0) return null
  return (
    <div className="mt-2.5 ml-9 border-t border-slate-100 pt-2">
      {!showRaw ? (
        <dl className="space-y-1">
          {Object.entries(detail).map(([k, v]) => (
            <div key={k} className="flex gap-2 text-xs">
              <dt className="text-slate-500 shrink-0 font-medium">{k}:</dt>
              <dd className="text-slate-700 font-mono break-all"><DetailValue value={v} /></dd>
            </div>
          ))}
        </dl>
      ) : (
        <pre className="text-xs bg-slate-50 border border-slate-200 p-2 rounded overflow-auto font-mono text-slate-700">{JSON.stringify(detail, null, 2)}</pre>
      )}
      <button
        type="button"
        onClick={() => setShowRaw(r => !r)}
        className="mt-1.5 text-xs text-blue-600 hover:underline cursor-pointer"
        aria-label={showRaw ? 'Show formatted view' : 'Show raw JSON'}
      >
        {showRaw ? 'Formatted view' : 'Raw JSON'}
      </button>
    </div>
  )
}

export function PipelineTimeline({ stages, elapsedMs }) {
  const [expanded, setExpanded] = useState({})

  const toggle = (name) => setExpanded(e => ({ ...e, [name]: !e[name] }))

  return (
    <div className="space-y-2 relative" role="list" aria-label="Pipeline stages">
      {stages.map((stage, i) => {
        const isExpanded = expanded[stage.name]
        const hasDetail = stage.detail && Object.keys(stage.detail).length > 0
        const isActive = stage.status === 'running'
        const isCompleted = stage.status === 'passed'
        const isFailed = stage.status === 'failed'
        const isSkipped = stage.status === 'skipped'
        const isWarning = stage.status === 'warning'
        const isPending = stage.status === 'pending' || !stage.status

        const IconComponent = STAGE_ICONS[stage.name] || FileText
        const isLast = i === stages.length - 1

        return (
          <div key={stage.name} className="relative">
            {/* Connecting line to next stage */}
            {!isLast && (
              <div
                className={`absolute left-[19px] top-[38px] w-0.5 h-[calc(100%-28px)] transition-colors duration-300 z-0 ${
                  isCompleted ? 'bg-emerald-400' : isSkipped ? 'bg-slate-200 border-l border-dashed border-slate-300' : 'bg-slate-200'
                }`}
                aria-hidden="true"
              />
            )}

            <div
              className={`rounded-xl border transition-all duration-200 relative z-10 ${
                isActive
                  ? 'border-blue-400 bg-blue-50/70 shadow-sm ring-2 ring-blue-100'
                  : isFailed
                  ? 'border-rose-200 bg-rose-50/50 animate-shake'
                  : isSkipped
                  ? 'border-dashed border-slate-200 bg-slate-50/50 opacity-60'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
              role="listitem"
              aria-live={isActive ? 'polite' : 'off'}
            >
              <button
                type="button"
                className={`w-full flex items-start gap-3 p-3 text-left rounded-xl ${
                  hasDetail ? 'cursor-pointer hover:bg-slate-50/80' : 'cursor-default'
                }`}
                onClick={() => hasDetail && toggle(stage.name)}
                aria-expanded={hasDetail ? isExpanded : undefined}
                aria-label={`Stage ${stage.label}: ${stage.status}`}
              >
                {/* Stage Icon / Status Indicator */}
                <div className="mt-0.5 shrink-0 relative flex items-center justify-center">
                  <div
                    className={`w-7 h-7 rounded-full flex items-center justify-center text-xs transition-transform duration-200 ${
                      isActive
                        ? 'bg-blue-600 text-white ring-4 ring-blue-100 animate-pulse'
                        : isCompleted
                        ? 'bg-emerald-500 text-white shadow-xs'
                        : isFailed
                        ? 'bg-rose-500 text-white shadow-xs'
                        : isWarning
                        ? 'bg-amber-500 text-white shadow-xs'
                        : isSkipped
                        ? 'bg-slate-200 text-slate-500'
                        : 'bg-slate-100 text-slate-400 border border-slate-200'
                    }`}
                  >
                    {isActive ? (
                      <Loader2 size={15} className="animate-spin text-white" />
                    ) : isCompleted ? (
                      <motion.div
                        initial={{ scale: 0 }}
                        animate={{ scale: 1 }}
                        transition={{ duration: 0.2, ease: 'easeOut' }}
                      >
                        <CheckCircle2 size={16} />
                      </motion.div>
                    ) : isFailed ? (
                      <XCircle size={16} />
                    ) : (
                      <IconComponent size={14} />
                    )}
                  </div>
                </div>

                {/* Stage Info */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`text-sm font-semibold truncate ${
                        isActive
                          ? 'text-blue-900 font-bold'
                          : isFailed
                          ? 'text-rose-900'
                          : isSkipped
                          ? 'text-slate-500 line-through'
                          : 'text-slate-800'
                      }`}
                    >
                      {stage.label}
                    </span>
                    <div className="flex items-center gap-1.5 shrink-0 text-xs tabular-nums">
                      {stage.durationMs != null && (
                        <span className="text-slate-400 font-mono">{formatDuration(stage.durationMs)}</span>
                      )}
                      {isActive && elapsedMs != null && (
                        <span className="text-blue-600 font-mono font-medium">{formatDuration(elapsedMs)}</span>
                      )}
                      {hasDetail && (
                        <span className="text-slate-400 hover:text-slate-600 p-0.5">
                          {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        </span>
                      )}
                    </div>
                  </div>

                  {stage.message && (
                    <p
                      className={`text-xs mt-0.5 leading-relaxed ${
                        isFailed
                          ? 'text-rose-700 font-medium'
                          : isWarning
                          ? 'text-amber-700'
                          : isSkipped
                          ? 'text-slate-400 italic'
                          : 'text-slate-500'
                      }`}
                    >
                      {stage.message}
                    </p>
                  )}
                </div>
              </button>

              {/* Expandable stage details with AnimatePresence */}
              <AnimatePresence>
                {isExpanded && hasDetail && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    transition={{ duration: 0.2, ease: 'easeOut' }}
                    className="overflow-hidden px-3 pb-3"
                  >
                    <StageDetail detail={stage.detail} />
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        )
      })}
    </div>
  )
}
