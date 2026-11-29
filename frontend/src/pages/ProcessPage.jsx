import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Upload, FileText, ChevronRight, AlertCircle, Loader2, Sparkles, CheckCircle2, Clock } from 'lucide-react'
import { getSamples, getInvoices, uploadInvoice, processSample } from '../api'
import { DecisionBadge } from '../components/DecisionBadge'
import { Card, CardHeader, CardBody, ErrorBanner, Skeleton, Badge } from '../components/UI'
import { formatMoney, formatDuration, timeAgo } from '../format'
import { ConfirmModal } from '../components/ConfirmModal'

const MAX_SIZE = 10 * 1024 * 1024
const ALLOWED_EXT = ['.pdf', '.png', '.jpg', '.jpeg']
const ALLOWED_MIME = ['application/pdf', 'image/png', 'image/jpeg']

function DropZone({ onFile }) {
  const [dragging, setDragging] = useState(false)
  const [fileError, setFileError] = useState(null)
  const inputRef = useRef(null)

  function validate(file) {
    if (!file) return 'No file selected.'
    const ext = '.' + file.name.split('.').pop().toLowerCase()
    if (!ALLOWED_EXT.includes(ext)) return `File type '${ext}' is not supported. Use PDF, PNG, JPG or JPEG.`
    if (file.size > MAX_SIZE) return `File is too large (${(file.size / 1024 / 1024).toFixed(1)} MB). Maximum is 10 MB.`
    return null
  }

  function handle(file) {
    setFileError(null)
    const err = validate(file)
    if (err) { setFileError(err); return }
    onFile(file)
  }

  return (
    <div
      onDragOver={e => { e.preventDefault(); setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={e => {
        e.preventDefault(); setDragging(false)
        handle(e.dataTransfer.files[0])
      }}
      className={`border-2 border-dashed rounded-xl p-10 text-center transition-all cursor-pointer ${
        dragging ? 'border-blue-400 bg-blue-50/60 shadow-inner' : 'border-slate-300 bg-white hover:border-blue-400 hover:bg-slate-50/80 shadow-xs'
      }`}
      onClick={() => inputRef.current?.click()}
      role="button"
      tabIndex={0}
      aria-label="Upload invoice: drag and drop or click to browse"
      onKeyDown={e => e.key === 'Enter' && inputRef.current?.click()}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ALLOWED_EXT.join(',')}
        className="hidden"
        onChange={e => handle(e.target.files[0])}
      />
      <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-full flex items-center justify-center mx-auto mb-3 shadow-xs">
        <Upload size={22} aria-hidden="true" />
      </div>
      <p className="text-sm font-semibold text-slate-800 mb-1">
        Click to upload or drag &amp; drop an invoice
      </p>
      <p className="text-xs text-slate-500 mb-2">PDF, PNG, JPG up to 10 MB</p>
      {fileError && (
        <p className="text-xs text-rose-600 mt-2 font-medium flex items-center justify-center gap-1">
          <AlertCircle size={13} /> {fileError}
        </p>
      )}
    </div>
  )
}

function SampleCard({ sample, onProcess, processing }) {
  const isThis = processing === sample.filename
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-3.5 flex flex-col justify-between hover:border-blue-300 hover:shadow-sm transition-all duration-200 group">
      <div>
        <div className="flex items-start justify-between gap-1 mb-1.5">
          <span className="text-xs font-bold text-slate-900 group-hover:text-blue-600 transition-colors">
            {sample.filename.replace('.pdf', '')}
          </span>
          {sample.expected_decision && (
            <DecisionBadge decision={sample.expected_decision} size="sm" />
          )}
        </div>
        <p className="text-xs text-slate-500 mb-1 line-clamp-1">{sample.vendor_name || sample.vendor_id || 'Sample Invoice'}</p>
        {sample.description && (
          <p className="text-2xs text-slate-400 mb-2 line-clamp-2 leading-relaxed">{sample.description}</p>
        )}
      </div>
      <button
        type="button"
        disabled={!!processing}
        onClick={() => onProcess(sample.filename)}
        className="w-full mt-2 py-1.5 px-2 bg-slate-100 hover:bg-blue-600 hover:text-white text-slate-700 text-xs font-medium rounded-lg transition-colors flex items-center justify-center gap-1.5 disabled:opacity-50 disabled:pointer-events-none cursor-pointer"
        aria-label={`Process sample ${sample.filename}`}
      >
        {isThis ? (
          <>
            <Loader2 size={12} className="animate-spin" />
            <span>Processing…</span>
          </>
        ) : (
          <span>Process</span>
        )}
      </button>
    </div>
  )
}

export default function ProcessPage() {
  const navigate = useNavigate()
  const [samples, setSamples] = useState(null)
  const [samplesError, setSamplesError] = useState(null)
  const [recentRuns, setRecentRuns] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState(null)
  const [processingSample, setProcessingSample] = useState(null)
  const [runAllState, setRunAllState] = useState({
    running: false,
    progress: [],
    showConfirm: false,
    completedSummary: null,
    startTime: null,
  })

  const loadData = useCallback(async () => {
    try {
      const [s, runs] = await Promise.all([
        getSamples().catch(e => { setSamplesError(e.message); return [] }),
        getInvoices({ limit: 5 }).catch(() => []),
      ])
      setSamples(s)
      setRecentRuns(runs)
    } catch (_) {}
  }, [])

  useEffect(() => { loadData() }, [loadData])

  async function handleFile(file) {
    setUploading(true)
    setUploadError(null)
    try {
      const res = await uploadInvoice(file)
      navigate(`/runs/${res.id}`)
    } catch (err) {
      setUploadError(err.message)
      setUploading(false)
    }
  }

  async function handleSample(filename) {
    setProcessingSample(filename)
    try {
      const res = await processSample(filename)
      navigate(`/runs/${res.id}`)
    } catch (err) {
      setUploadError(err.message)
      setProcessingSample(null)
    }
  }

  async function runAll() {
    setRunAllState(s => ({ ...s, showConfirm: false, running: true, progress: [], completedSummary: null, startTime: Date.now() }))
    const list = samples || []
    const prog = list.map(s => ({
      filename: s.filename,
      expected: s.expected_decision,
      status: 'pending',
      decision: null,
    }))
    setRunAllState(s => ({ ...s, progress: prog }))

    const results = []
    for (let i = 0; i < list.length; i++) {
      const s = list[i]
      setRunAllState(prev => ({
        ...prev,
        progress: prev.progress.map((p, idx) => idx === i ? { ...p, status: 'submitting' } : p),
      }))

      try {
        const res = await processSample(s.filename)
        results.push({ filename: s.filename, id: res.id, decision: res.decision || null, status: 'submitted' })
        setRunAllState(prev => ({
          ...prev,
          progress: prev.progress.map((p, idx) => idx === i ? { ...p, status: 'submitted', decision: res.decision || null } : p),
        }))
      } catch (err) {
        results.push({ filename: s.filename, error: err.message, status: 'error' })
        setRunAllState(prev => ({
          ...prev,
          progress: prev.progress.map((p, idx) => idx === i ? { ...p, status: 'error' } : p),
        }))
      }
    }

    const duration = Date.now() - (runAllState.startTime || Date.now())
    const counts = { APPROVE: 0, REVIEW: 0, REJECT: 0, HOLD: 0 }
    results.forEach(r => {
      if (r.decision && counts[r.decision] != null) counts[r.decision]++
    })

    setRunAllState(prev => ({
      ...prev,
      running: false,
      completedSummary: {
        total: results.length,
        duration,
        counts,
        successCount: results.filter(r => r.status === 'submitted').length,
      },
    }))
    loadData()
  }

  const completedCount = runAllState.progress.filter(p => p.status === 'submitted' || p.status === 'error').length
  const totalCount = runAllState.progress.length || 10
  const pct = Math.round((completedCount / totalCount) * 100)

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Process Invoices</h1>
        <p className="text-slate-500 text-sm mt-1">Upload an invoice to run it through the automated verification pipeline.</p>
      </div>

      {/* Upload */}
      <Card>
        <CardBody>
          {uploading ? (
            <div className="flex items-center gap-3 py-10 justify-center text-blue-600">
              <Loader2 className="animate-spin" size={24} />
              <span className="font-semibold text-sm">Uploading and queuing invoice…</span>
            </div>
          ) : (
            <DropZone onFile={handleFile} />
          )}
          {uploadError && <ErrorBanner message={uploadError} className="mt-3.5" />}
        </CardBody>
      </Card>

      {/* Samples */}
      <div>
        <div className="flex items-center justify-between mb-3.5">
          <h2 className="text-lg font-semibold text-slate-900">Try a sample invoice</h2>
          {samples && !runAllState.running && (
            <button
              type="button"
              onClick={() => setRunAllState(s => ({ ...s, showConfirm: true }))}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 hover:text-blue-700 bg-blue-50 hover:bg-blue-100/80 px-3 py-1.5 rounded-lg transition-colors cursor-pointer"
              aria-label="Run all 10 samples in order"
            >
              <Sparkles size={13} />
              <span>Run all 10 samples</span>
            </button>
          )}
          {runAllState.running && (
            <span className="text-xs text-slate-500 flex items-center gap-1.5 font-medium">
              <Loader2 size={13} className="animate-spin text-blue-600" />
              <span>Running {completedCount}/{totalCount}…</span>
            </span>
          )}
        </div>

        {samplesError && <ErrorBanner message={samplesError} />}

        {samples === null ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3.5">
            {Array.from({ length: 10 }).map((_, i) => <Skeleton key={i} className="h-28" />)}
          </div>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3.5">
            {samples.map(s => (
              <SampleCard key={s.filename} sample={s} onProcess={handleSample} processing={processingSample} />
            ))}
          </div>
        )}

        {/* Live Batch Progress & Summary */}
        <AnimatePresence>
          {runAllState.running && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className="mt-5 bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3"
            >
              <div className="flex items-center justify-between text-xs font-medium text-slate-700">
                <span>Batch Processing: {completedCount} of {totalCount} submitted</span>
                <span className="tabular-nums font-mono text-blue-600">{pct}%</span>
              </div>
              <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-blue-600 rounded-full transition-all duration-300"
                  style={{ width: `${pct}%` }}
                />
              </div>

              {/* Status chips */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1">
                {runAllState.progress.map(p => (
                  <div
                    key={p.filename}
                    className={`flex items-center justify-between px-2.5 py-1.5 rounded-lg border text-2xs font-medium transition-colors ${
                      p.status === 'submitted' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' :
                      p.status === 'submitting' ? 'border-blue-300 bg-blue-50 text-blue-700 animate-pulse' :
                      p.status === 'error' ? 'border-rose-200 bg-rose-50 text-rose-700' :
                      'border-slate-100 bg-slate-50 text-slate-400'
                    }`}
                  >
                    <span className="truncate">{p.filename.split('_')[0]}</span>
                    <span>
                      {p.status === 'submitted' && '✓'}
                      {p.status === 'error' && '✗'}
                      {p.status === 'submitting' && '…'}
                      {p.status === 'pending' && '○'}
                    </span>
                  </div>
                ))}
              </div>
            </motion.div>
          )}

          {runAllState.completedSummary && (
            <motion.div
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              className="mt-5 bg-emerald-50/70 border border-emerald-200 rounded-xl p-4 space-y-2 shadow-xs"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-emerald-900 font-semibold text-sm">
                  <CheckCircle2 size={18} className="text-emerald-600" />
                  <span>Batch complete: {runAllState.completedSummary.successCount} of {runAllState.completedSummary.total} submitted</span>
                </div>
                <div className="flex items-center gap-1.5 text-xs text-slate-500 font-mono">
                  <Clock size={12} />
                  <span>{formatDuration(runAllState.completedSummary.duration)}</span>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <span className="text-xs text-slate-600">Outcomes:</span>
                <Badge color="green">APPROVE: {runAllState.completedSummary.counts.APPROVE}</Badge>
                <Badge color="amber">REVIEW: {runAllState.completedSummary.counts.REVIEW}</Badge>
                <Badge color="red">REJECT: {runAllState.completedSummary.counts.REJECT}</Badge>
                <Badge color="sky">HOLD: {runAllState.completedSummary.counts.HOLD}</Badge>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Recent runs */}
      <div>
        <div className="flex items-center justify-between mb-3.5">
          <h2 className="text-lg font-semibold text-slate-900">Recent runs</h2>
          <button
            type="button"
            onClick={() => navigate('/runs')}
            className="text-xs font-semibold text-blue-600 hover:text-blue-700 hover:underline"
          >
            View all runs →
          </button>
        </div>

        {recentRuns === null ? (
          <Skeleton className="h-32" />
        ) : recentRuns.length === 0 ? (
          <p className="text-sm text-slate-400 italic">No runs yet. Upload an invoice above.</p>
        ) : (
          <div className="space-y-2.5">
            {recentRuns.map(inv => (
              <a
                key={inv.id}
                href={`/runs/${inv.id}`}
                className="flex items-center justify-between bg-white rounded-xl border border-slate-200 px-4 py-3 hover:border-blue-300 hover:bg-blue-50/50 hover:shadow-xs transition-all duration-150"
                onClick={e => { e.preventDefault(); navigate(`/runs/${inv.id}`) }}
              >
                <div className="flex items-center gap-3">
                  <div className="p-2 rounded-lg bg-slate-50 text-slate-400">
                    <FileText size={16} aria-hidden="true" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-slate-800">{inv.filename}</p>
                    <p className="text-xs text-slate-400">{timeAgo(inv.created_at)}</p>
                  </div>
                </div>
                <div className="flex items-center gap-3 tabular-nums">
                  {inv.total != null && (
                    <span className="text-sm text-slate-700 font-medium">{formatMoney(inv.total, inv.currency)}</span>
                  )}
                  {inv.decision && <DecisionBadge decision={inv.decision} size="sm" />}
                  <ChevronRight size={16} className="text-slate-400" aria-hidden="true" />
                </div>
              </a>
            ))}
          </div>
        )}
      </div>

      {runAllState.showConfirm && (
        <ConfirmModal
          title="Run all 10 samples?"
          body="This will submit all 10 sample invoices in order to the processing pipeline. Sample 07 (duplicate) will test duplicate detection against sample 01."
          confirmLabel="Run all samples"
          confirmClass="bg-blue-600 hover:bg-blue-700 text-white"
          onConfirm={runAll}
          onCancel={() => setRunAllState(s => ({ ...s, showConfirm: false }))}
        />
      )}
    </div>
  )
}
