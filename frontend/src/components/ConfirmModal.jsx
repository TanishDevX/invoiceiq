import React from 'react'
import { ErrorBanner } from './UI'

export function ConfirmModal({
  title,
  body,
  confirmLabel = 'Confirm',
  confirmClass = 'bg-red-600 hover:bg-red-700 text-white',
  disabled = false,
  loading = false,
  error = null,
  onConfirm,
  onCancel,
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      <div className="bg-white rounded-xl shadow-xl p-6 max-w-md w-full mx-4 space-y-4">
        <h2 id="modal-title" className="text-lg font-semibold text-gray-900">{title}</h2>
        <div className="text-sm text-gray-600">{body}</div>
        {error && <ErrorBanner message={error} />}
        <div className="flex justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={disabled || loading}
            className={`px-4 py-2 text-sm font-medium rounded-lg transition-opacity disabled:opacity-40 disabled:cursor-not-allowed ${confirmClass}`}
          >
            {loading ? 'Submitting…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
