import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Upload, FileText, ChevronRight, AlertCircle, Loader2 } from 'lucide-react'
import { getSamples, getInvoices, uploadInvoice, processSample } from '../api'
import { DecisionBadge } from '../components/DecisionBadge'
import { Card, CardHeader, CardBody, ErrorBanner, Skeleton } from '../components/UI'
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
      className={`border-2 border-dashed rounded-xl p-10 text-center transition-colors cursor-pointer ${
        dragging ? 'border-blue-400 bg-blue-50' : 'border-gray-300 bg-white hover:border-blue-300 hover:bg-gray-50'
      }`}
      onClick={() => inputRef.current?.click()}
      role="button"
      tabIndex={0}
      aria-label="Upload invoice: drag and drop or click to browse"
      onKeyDown={e => e.key === 'Enter' && inputRef.current?.click()}
    >
      <Upload className="mx-auto text-gray-400 mb-3" size={40} aria-hidden="true" />
      <p className="text-gray-700 font-medium">Drag & drop an invoice or <span className="text-blue-600 underline">browse</span></p>
      <p className="text-sm text-gray-400 mt-1">PDF, PNG, JPG, JPEG — max 10 MB</p>
      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.png,.jpg,.jpeg"
        className="hidden"
        onChange={e => handle(e.target.files[0])}
        aria-hidden="true"
      />
      {fileError && (
        <div className="mt-3 flex items-center gap-2 text-red-600 text-sm justify-center">
          <AlertCircle size={16} /> {fileError}
        </div>
      )}
    </div>
  )
}

function SampleCard({ sample, onProcess, processing }) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-4 flex flex-col gap-2">
      <div className="flex items-start gap-2">
        <FileText size={16} className="text-blue-500 mt-0.5 shrink-0" aria-hidden="true" />
        <span className="text-sm font-medium text-gray-800 leading-tight">{sample.filename}</span>
      </div>
      {sample.scenario && <p className="text-xs text-gray-500">{sample.scenario}</p>}
      <button
        onClick={() => onProcess(sample.filename)}
        disabled={processing}
        className="mt-auto text-sm font-medium text-blue-600 hover:text-blue-800 hover:underline disabled:opacity-50 text-left"
        aria-label={`Process sample ${sample.filename}`}
      >
        {processing === sample.filename ? (
          <span className="flex items-center gap-1"><Loader2 size={13} className="animate-spin" /> Submitting…</span>
        ) : 'Process →'}
      </button>
    </div>
  )
}

export default function ProcessPage() {
  const navigate = useNavigate()
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState(null)
  const [samples, setSamples] = useState(null)
  const [samplesError, setSamplesError] = useState(null)
  const [processingSample, setProcessingSample] = useState(null)
  const [recentRuns, setRecentRuns] = useState(null)
  const [runAllState, setRunAllState] = useState({ running: false, progress: [], showConfirm: false })

  useEffect(() => {
    getSamples()
      .then(d => setSamples(d.samples || []))
      .catch(err => setSamplesError(err.message))
    getInvoices({ limit: 5, offset: 0 })
      .then(d => setRecentRuns((d.invoices || []).slice(0, 5)))
      .catch(() => setRecentRuns([]))
  }, [])

  async function handleFile(file) {
    setUploading(true)
    setUploadError(null)
    try {
      const inv = await uploadInvoice(file)
      navigate(`/runs/${inv.id}`)
    } catch (err) {
      setUploadError(err.message)
      setUploading(false)
    }
  }

  async function handleSample(filename) {
    setProcessingSample(filename)
    try {
      const inv = await processSample(filename)
      navigate(`/runs/${inv.id}`)
    } catch (err) {
      setUploadError(err.message)
      setProcessingSample(null)
    }
  }

  async function runAll() {
    if (!samples) return
    setRunAllState(s => ({ ...s, running: true, showConfirm: false, progress: samples.map(s => ({ filename: s.filename, status: 'pending', id: null })) }))
    const ordered = [...samples].sort((a, b) => a.filename.localeCompare(b.filename))
    for (const sample of ordered) {
      setRunAllState(s => ({
        ...s,
        progress: s.progress.map(p => p.filename === sample.filename ? { ...p, status: 'submitting' } : p)
      }))
      try {
        const inv = await processSample(sample.filename)
        setRunAllState(s => ({
          ...s,
          progress: s.progress.map(p => p.filename === sample.filename ? { ...p, status: 'submitted', id: inv.id } : p)
        }))
        // Wait a beat before next to maintain order dependency
        await new Promise(r => setTimeout(r, 300))
      } catch (err) {
        setRunAllState(s => ({
          ...s,
          progress: s.progress.map(p => p.filename === sample.filename ? { ...p, status: 'error' } : p)
        }))
      }
    }
    setRunAllState(s => ({ ...s, running: false }))
    setTimeout(() => navigate('/runs'), 500)
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Process Invoice</h1>
        <p className="text-sm text-gray-500 mt-1">Upload a document or try a sample invoice.</p>
      </div>

      {/* Upload */}
      <Card>
        <CardBody>
          {uploading ? (
            <div className="flex items-center gap-3 py-8 justify-center text-blue-600">
              <Loader2 className="animate-spin" size={24} />
              <span className="font-medium">Uploading…</span>
            </div>
          ) : (
            <DropZone onFile={handleFile} />
          )}
          {uploadError && <ErrorBanner message={uploadError} className="mt-3" />}
        </CardBody>
      </Card>

      {/* Samples */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold text-gray-900">Try a sample invoice</h2>
          {samples && !runAllState.running && (
            <button
              onClick={() => setRunAllState(s => ({ ...s, showConfirm: true }))}
              className="text-sm font-medium text-blue-600 hover:underline"
              aria-label="Run all 10 samples in order"
            >
              Run all 10 samples in order
            </button>
          )}
          {runAllState.running && (
            <span className="text-sm text-gray-500 flex items-center gap-1">
              <Loader2 size={14} className="animate-spin" /> Running…
            </span>
          )}
        </div>

        {samplesError && <ErrorBanner message={samplesError} />}

        {samples === null ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {Array.from({ length: 10 }).map((_, i) => <Skeleton key={i} className="h-24" />)}
          </div>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {samples.map(s => (
              <SampleCard key={s.filename} sample={s} onProcess={handleSample} processing={processingSample} />
            ))}
          </div>
        )}

        {/* Run all progress */}
        {runAllState.progress.length > 0 && (
          <div className="mt-4 bg-gray-50 rounded-lg p-4 space-y-1">
            <p className="text-sm font-medium text-gray-700 mb-2">Submitting all samples…</p>
            {runAllState.progress.map(p => (
              <div key={p.filename} className="flex items-center gap-2 text-xs text-gray-600">
                <span className={`inline-block w-2 h-2 rounded-full ${
                  p.status === 'submitted' ? 'bg-emerald-500' :
                  p.status === 'submitting' ? 'bg-blue-500 animate-pulse' :
                  p.status === 'error' ? 'bg-red-500' : 'bg-gray-300'
                }`} />
                {p.filename}
                {p.status === 'submitted' && <span className="text-emerald-600">✓</span>}
                {p.status === 'error' && <span className="text-red-600">✗</span>}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Recent runs */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-3">Recent runs</h2>
        {recentRuns === null ? (
          <Skeleton className="h-32" />
        ) : recentRuns.length === 0 ? (
          <p className="text-sm text-gray-400">No runs yet. Upload an invoice above.</p>
        ) : (
          <div className="space-y-2">
            {recentRuns.map(inv => (
              <a
                key={inv.id}
                href={`/runs/${inv.id}`}
                className="flex items-center justify-between bg-white rounded-lg border border-gray-200 px-4 py-3 hover:border-blue-300 hover:bg-blue-50 transition-colors"
                onClick={e => { e.preventDefault(); navigate(`/runs/${inv.id}`) }}
              >
                <div className="flex items-center gap-3">
                  <FileText size={16} className="text-gray-400" aria-hidden="true" />
                  <div>
                    <p className="text-sm font-medium text-gray-800">{inv.filename}</p>
                    <p className="text-xs text-gray-400">{timeAgo(inv.created_at)}</p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  {inv.total != null && (
                    <span className="text-sm text-gray-600">{formatMoney(inv.total, inv.currency)}</span>
                  )}
                  {inv.decision && <DecisionBadge decision={inv.decision} size="sm" />}
                  <ChevronRight size={16} className="text-gray-400" aria-hidden="true" />
                </div>
              </a>
            ))}
          </div>
        )}
      </div>

      {runAllState.showConfirm && (
        <ConfirmModal
          title="Run all 10 samples?"
          body="This will process all 10 sample invoices in filename order. Sample 07 (duplicate) depends on sample 01 running first. Any existing runs remain unless you reset first."
          confirmLabel="Run all samples"
          confirmClass="bg-blue-600 hover:bg-blue-700 text-white"
          onConfirm={runAll}
          onCancel={() => setRunAllState(s => ({ ...s, showConfirm: false }))}
        />
      )}
    </div>
  )
}
