import React from 'react'
import { CheckCircle, AlertTriangle, XCircle, Clock, MinusCircle, Loader2 } from 'lucide-react'

const DECISION_STYLES = {
  APPROVE: { bg: 'bg-emerald-100', text: 'text-emerald-800', border: 'border-emerald-200', icon: CheckCircle, label: 'Approved' },
  REVIEW:  { bg: 'bg-amber-100',   text: 'text-amber-800',   border: 'border-amber-200',   icon: AlertTriangle, label: 'Review' },
  HOLD:    { bg: 'bg-orange-100',  text: 'text-orange-800',  border: 'border-orange-200',  icon: Clock,  label: 'On Hold' },
  REJECT:  { bg: 'bg-red-100',     text: 'text-red-800',     border: 'border-red-200',     icon: XCircle, label: 'Rejected' },
}

export function DecisionBadge({ decision, size = 'md' }) {
  if (!decision) return null
  const style = DECISION_STYLES[decision] || DECISION_STYLES.HOLD
  const Icon = style.icon
  const textSize = size === 'lg' ? 'text-base font-bold' : size === 'sm' ? 'text-xs font-medium' : 'text-sm font-semibold'
  const padding = size === 'lg' ? 'px-4 py-2' : size === 'sm' ? 'px-2 py-0.5' : 'px-3 py-1'
  const iconSize = size === 'lg' ? 20 : size === 'sm' ? 12 : 15

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border ${style.bg} ${style.text} ${style.border} ${padding} ${textSize}`}
      aria-label={`Decision: ${style.label}`}
    >
      <Icon size={iconSize} aria-hidden="true" />
      {style.label}
    </span>
  )
}

const STATUS_DOT_STYLES = {
  pending:  { icon: null,          cls: 'text-gray-400',   label: 'Pending' },
  running:  { icon: Loader2,       cls: 'text-blue-500 animate-spin', label: 'Running' },
  passed:   { icon: CheckCircle,   cls: 'text-emerald-500', label: 'Passed' },
  warning:  { icon: AlertTriangle, cls: 'text-amber-500',   label: 'Warning' },
  failed:   { icon: XCircle,       cls: 'text-red-500',     label: 'Failed' },
  skipped:  { icon: MinusCircle,   cls: 'text-gray-400',    label: 'Skipped' },
}

export function StatusDot({ status, size = 16 }) {
  const style = STATUS_DOT_STYLES[status] || STATUS_DOT_STYLES.pending
  if (!style.icon) {
    // Pending: grey circle
    return (
      <span
        className="inline-block w-4 h-4 rounded-full bg-gray-300"
        aria-label="Pending"
        style={{ width: size, height: size, minWidth: size }}
      />
    )
  }
  const Icon = style.icon
  return (
    <Icon
      size={size}
      className={style.cls}
      aria-label={style.label}
    />
  )
}
