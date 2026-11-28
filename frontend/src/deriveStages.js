/**
 * deriveStages(events, metaStages) -> per-stage {status, message, detail, durationMs, startedAt}
 *
 * - events: array of {seq, stage, status, message, details, created_at}
 * - metaStages: array of {name, label, description} from /api/meta
 * - stages with no events are "pending"
 * - uses latest event per stage (highest seq)
 * - computes durationMs from first "running" event to final event timestamp
 */
export function deriveStages(events, metaStages) {
  if (!metaStages || !metaStages.length) return []

  // Index all events by stage name
  const byStage = {}
  for (const ev of events) {
    if (!byStage[ev.stage]) byStage[ev.stage] = []
    byStage[ev.stage].push(ev)
  }

  return metaStages.map(({ name, label, description }) => {
    const stageEvents = byStage[name] || []

    if (stageEvents.length === 0) {
      return { name, label, description, status: 'pending', message: null, detail: null, durationMs: null, startedAt: null }
    }

    // Sort by seq for determinism
    const sorted = [...stageEvents].sort((a, b) => a.seq - b.seq)
    const latest = sorted[sorted.length - 1]
    const runningEv = sorted.find(e => e.status === 'running')
    const startedAt = runningEv ? runningEv.created_at : sorted[0].created_at

    let durationMs = null
    if (runningEv && latest.status !== 'running') {
      const start = new Date(runningEv.created_at).getTime()
      const end = new Date(latest.created_at).getTime()
      durationMs = end - start
    }

    return {
      name,
      label,
      description,
      status: latest.status,
      message: latest.message,
      detail: latest.details || null,
      durationMs,
      startedAt,
    }
  })
}
