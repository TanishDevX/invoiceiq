import React from 'react'
import { CheckCircle2, AlertTriangle, XCircle, PauseCircle, Loader2, MinusCircle } from 'lucide-react'

const DECISION_STYLES = {
  APPROVE: { bg: 'bg-emerald-50', text: 'text-emerald-800', border: 'border-emerald-200', icon: CheckCircle2, label: 'Approved' },
  REVIEW:  { bg: 'bg-amber-50',   text: 'text-amber-800',   border: 'border-amber-200',   icon: AlertTriangle, label: 'Review' },
  HOLD:    { bg: 'bg-sky-50',     text: 'text-sky-800',     border: 'border-sky-200',     icon: PauseCircle,   label: 'On Hold' },
  REJECT:  { bg: 'bg-rose-50',    text: 'text-rose-800',    border: 'border-rose-200',    icon: XCircle,       label: 'Rejected' },
}

export function DecisionBadge({ decision, size = 'md', className = '' }) {
  if (!decision) return null
  const style = DECISION_STYLES[decision] || DECISION_STYLES.HOLD
  const Icon = style.icon
  const textSize = size === 'lg' ? 'text-base font-bold' : size === 'sm' ? 'text-xs font-medium' : 'text-sm font-semibold'
  const padding = size === 'lg' ? 'px-4 py-2' : size === 'sm' ? 'px-2 py-0.5' : 'px-3 py-1'
  const iconSize = size === 'lg' ? 20 : size === 'sm' ? 12 : 15

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border ${style.bg} ${style.text} ${style.border} ${padding} ${textSize} ${className}`}
      aria-label={`Decision: ${style.label}`}
    >
      <Icon size={iconSize} aria-hidden="true" />
      {style.label}
    </span>
  )
}

const STATUS_DOT_STYLES = {
  pending:  { icon: null,          cls: 'text-slate-400',   label: 'Pending' },
  running:  { icon: Loader2,       cls: 'text-blue-500 animate-spin', label: 'Running' },
  passed:   { icon: CheckCircle2,  cls: 'text-emerald-500', label: 'Passed' },
  warning:  { icon: AlertTriangle, cls: 'text-amber-500',   label: 'Warning' },
  failed:   { icon: XCircle,       cls: 'text-rose-500',    label: 'Failed' },
  skipped:  { icon: MinusCircle,   cls: 'text-slate-400',   label: 'Skipped' },
}

export function StatusDot({ status, size = 16, className = '' }) {
  const style = STATUS_DOT_STYLES[status] || STATUS_DOT_STYLES.pending
  if (!style.icon) {
    // Pending: grey circle
    return (
      <span
        className={`inline-block rounded-full bg-slate-300 ${className}`}
        aria-label="Pending"
        style={{ width: size, height: size, minWidth: size }}
      />
    )
  }

  const Icon = style.icon
  return (
    <Icon
      size={size}
      className={`${style.cls} ${className} shrink-0`}
      aria-label={style.label}
    />
  )
}
