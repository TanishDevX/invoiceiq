/**
 * deriveStages(events, metaStages) -> per-stage {status, message, detail, durationMs, startedAt}
 *
 * - events: array of {seq, stage, status, message, detail/details, started_at, ended_at, created_at}
 * - metaStages: array of {name, label, description} from /api/meta
 * - stages with no events are "pending"
 * - uses latest event per stage (highest seq)
 * - computes durationMs from started_at to ended_at, or across running/final events
 */
export function deriveStages(events, metaStages) {
  if (!metaStages || !metaStages.length) return []

  // Index all events by stage name
  const byStage = {}
  for (const ev of (events || [])) {
    if (!ev || !ev.stage) continue
    if (!byStage[ev.stage]) byStage[ev.stage] = []
    byStage[ev.stage].push(ev)
  }

  return metaStages.map(({ name, label, description }) => {
    const stageEvents = byStage[name] || []

    if (stageEvents.length === 0) {
      return {
        name,
        label,
        description,
        status: 'pending',
        message: null,
        detail: null,
        durationMs: null,
        startedAt: null,
      }
    }

    // Sort by seq for determinism
    const sorted = [...stageEvents].sort((a, b) => (a.seq || 0) - (b.seq || 0))
    const latest = sorted[sorted.length - 1]
    const runningEv = sorted.find(e => e.status === 'running')
    
    // Fallback order for timestamps: started_at -> created_at
    const getStart = ev => ev ? (ev.started_at || ev.created_at) : null
    const getEnd = ev => ev ? (ev.ended_at || ev.created_at) : null

    const startedAt = getStart(runningEv) || getStart(sorted[0])

    let durationMs = null
    const startStr = getStart(runningEv) || getStart(sorted[0])
    const endStr = getEnd(latest) || getEnd(sorted[sorted.length - 1])

    if (startStr && endStr && latest.status !== 'running') {
      const startMs = new Date(startStr).getTime()
      const endMs = new Date(endStr).getTime()
      if (!isNaN(startMs) && !isNaN(endMs) && endMs >= startMs) {
        durationMs = endMs - startMs
      }
    }

    const detail = latest.detail || latest.details || null

    return {
      name,
      label,
      description,
      status: latest.status || 'pending',
      message: latest.message || null,
      detail,
      durationMs,
      startedAt,
    }
  })
}
