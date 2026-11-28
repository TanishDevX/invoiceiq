import React, { useState } from 'react'
import { StatusDot } from './DecisionBadge'
import { formatDuration } from '../format'
import { ChevronDown, ChevronRight } from 'lucide-react'

function DetailValue({ value }) {
  if (value === null || value === undefined) return <span className="text-gray-400">—</span>
  if (typeof value === 'boolean') return <span>{value ? 'Yes' : 'No'}</span>
  if (typeof value === 'object') return (
    <code className="text-xs bg-gray-50 px-1 rounded">{JSON.stringify(value)}</code>
  )
  return <span>{String(value)}</span>
}

function StageDetail({ detail }) {
  const [showRaw, setShowRaw] = useState(false)
  if (!detail || Object.keys(detail).length === 0) return null
  return (
    <div className="mt-2 ml-6">
      {!showRaw ? (
        <dl className="space-y-1">
          {Object.entries(detail).map(([k, v]) => (
            <div key={k} className="flex gap-2 text-xs">
              <dt className="text-gray-500 shrink-0">{k}:</dt>
              <dd className="text-gray-700 font-mono"><DetailValue value={v} /></dd>
            </div>
          ))}
        </dl>
      ) : (
        <pre className="text-xs bg-gray-50 p-2 rounded overflow-auto">{JSON.stringify(detail, null, 2)}</pre>
      )}
      <button
        onClick={() => setShowRaw(r => !r)}
        className="mt-1 text-xs text-blue-500 hover:underline"
        aria-label={showRaw ? 'Show formatted' : 'Show raw JSON'}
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
    <div className="space-y-1" role="list" aria-label="Pipeline stages">
      {stages.map((stage, i) => {
        const isExpanded = expanded[stage.name]
        const hasDetail = stage.detail && Object.keys(stage.detail).length > 0
        const isActive = stage.status === 'running'

        return (
          <div
            key={stage.name}
            className={`rounded-lg border transition-all ${
              isActive ? 'border-blue-200 bg-blue-50' : 'border-gray-100 bg-white'
            }`}
            role="listitem"
          >
            <button
              className="w-full flex items-start gap-3 px-4 py-3 text-left"
              onClick={() => hasDetail && toggle(stage.name)}
              aria-expanded={hasDetail ? isExpanded : undefined}
              aria-label={`Stage ${stage.label}: ${stage.status}`}
            >
              <div className="mt-0.5 shrink-0">
                <StatusDot status={stage.status} size={18} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <span className={`text-sm font-medium ${isActive ? 'text-blue-800' : 'text-gray-800'}`}>
                    {stage.label}
                  </span>
                  <div className="flex items-center gap-2 shrink-0">
                    {stage.durationMs != null && (
                      <span className="text-xs text-gray-400">{formatDuration(stage.durationMs)}</span>
                    )}
                    {isActive && elapsedMs != null && (
                      <span className="text-xs text-blue-500 font-mono">{formatDuration(elapsedMs)}</span>
                    )}
                    {hasDetail && (
                      isExpanded
                        ? <ChevronDown size={14} className="text-gray-400" />
                        : <ChevronRight size={14} className="text-gray-400" />
                    )}
                  </div>
                </div>
                {stage.message && (
                  <p className={`text-xs mt-0.5 ${
                    stage.status === 'failed' ? 'text-red-600' :
                    stage.status === 'warning' ? 'text-amber-700' :
                    stage.status === 'skipped' ? 'text-gray-400 italic' :
                    'text-gray-500'
                  }`}>
                    {stage.message}
                  </p>
                )}
              </div>
            </button>
            {isExpanded && hasDetail && <StageDetail detail={stage.detail} />}
          </div>
        )
      })}
    </div>
  )
}
