import React from 'react'

export function Skeleton({ className = '' }) {
  return <div className={`bg-slate-200 animate-pulse rounded ${className}`} />
}

export function SkeletonText({ lines = 3, className = '' }) {
  return (
    <div className={`space-y-2.5 ${className}`}>
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} className={`h-4 ${i === lines - 1 ? 'w-3/4' : 'w-full'}`} />
      ))}
    </div>
  )
}

export function Card({ children, className = '', hover = false }) {
  return (
    <div className={`bg-white rounded-xl border border-slate-200 shadow-sm transition-all duration-200 ${hover ? 'hover:shadow-md hover:-translate-y-0.5' : ''} ${className}`}>
      {children}
    </div>
  )
}

export function CardHeader({ children, className = '' }) {
  return (
    <div className={`px-6 py-4 border-b border-slate-100 ${className}`}>
      {children}
    </div>
  )
}

export function CardBody({ children, className = '' }) {
  return <div className={`px-6 py-4 ${className}`}>{children}</div>
}

export function Badge({ children, color = 'gray', className = '' }) {
  const colors = {
    gray:   'bg-slate-100 text-slate-700 border-slate-200',
    blue:   'bg-blue-50 text-blue-700 border-blue-200',
    green:  'bg-emerald-50 text-emerald-800 border-emerald-200',
    amber:  'bg-amber-50 text-amber-800 border-amber-200',
    red:    'bg-rose-50 text-rose-800 border-rose-200',
    orange: 'bg-sky-50 text-sky-800 border-sky-200',
    sky:    'bg-sky-50 text-sky-800 border-sky-200',
  }
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${colors[color] || colors.gray} ${className}`}>
      {children}
    </span>
  )
}

export function Spinner({ size = 20, className = 'text-blue-500' }) {
  return (
    <svg
      className={`animate-spin ${className}`}
      width={size} height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-label="Loading"
    >
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  )
}

export function ErrorBanner({ message, onRetry, className = '' }) {
  return (
    <div className={`rounded-lg bg-rose-50 border border-rose-200 px-4 py-3 flex items-center justify-between gap-4 ${className}`} role="alert">
      <p className="text-sm text-rose-700">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="text-sm font-medium text-rose-700 underline hover:no-underline focus-visible:ring-rose-500"
        >
          Retry
        </button>
      )}
    </div>
  )
}

export function ReconnectingBanner() {
  return (
    <div className="rounded-lg bg-amber-50 border border-amber-200 px-4 py-3 flex items-center gap-2" role="status">
      <Spinner size={16} className="text-amber-600" />
      <p className="text-sm text-amber-700">Reconnecting…</p>
    </div>
  )
}
