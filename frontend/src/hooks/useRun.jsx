import React, { useCallback, useEffect, useRef, useState } from 'react'
import { getInvoice, getInvoiceEvents } from '../api.js'

const POLL_INTERVAL_MS = 500
const BACKOFF_MAX_MS = 5000
const ERROR_TIMEOUT_MS = 60000

/**
 * useRun(id) — polls events, stops when done, fetches full detail once complete.
 * Returns { invoice, events, loading, error, reconnecting, retry }
 */
export function useRun(id) {
  const [events, setEvents] = useState([])
  const [invoice, setInvoice] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [reconnecting, setReconnecting] = useState(false)

  const lastSeqRef = useRef(0)
  const timeoutRef = useRef(null)
  const backoffRef = useRef(POLL_INTERVAL_MS)
  const errorStartRef = useRef(null)
  const doneRef = useRef(false)
  const mountedRef = useRef(true)

  const fetchFull = useCallback(async () => {
    try {
      const full = await getInvoice(id)
      if (mountedRef.current) {
        setInvoice(full)
        setLoading(false)
        setReconnecting(false)
        setError(null)
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(`Failed to load invoice details: ${err.message}`)
        setLoading(false)
      }
    }
  }, [id])

  const poll = useCallback(async () => {
    if (!mountedRef.current || doneRef.current) return

    try {
      const data = await getInvoiceEvents(id, lastSeqRef.current)

      if (!mountedRef.current) return

      setReconnecting(false)
      backoffRef.current = POLL_INTERVAL_MS
      errorStartRef.current = null

      if (data.events && data.events.length > 0) {
        const newSeq = Math.max(...data.events.map(e => e.seq || 0))
        if (newSeq > lastSeqRef.current) {
          lastSeqRef.current = newSeq
        }
        setEvents(prev => {
          const seenSeqs = new Set(prev.map(e => e.seq))
          const fresh = data.events.filter(e => !seenSeqs.has(e.seq))
          if (!fresh.length) return prev
          return [...prev, ...fresh].sort((a, b) => (a.seq || 0) - (b.seq || 0))
        })
      }

      const status = data.status
      if (status === 'completed' || status === 'failed') {
        doneRef.current = true
        setLoading(false)
        await fetchFull()
        return
      }

      setLoading(false)
      timeoutRef.current = setTimeout(poll, POLL_INTERVAL_MS)
    } catch (err) {
      if (!mountedRef.current) return

      if (!errorStartRef.current) {
        errorStartRef.current = Date.now()
        setReconnecting(true)
      }

      if (Date.now() - errorStartRef.current > ERROR_TIMEOUT_MS) {
        setError(`Connection failed: ${err.message}`)
        setReconnecting(false)
        setLoading(false)
        return
      }

      backoffRef.current = Math.min(backoffRef.current * 2, BACKOFF_MAX_MS)
      timeoutRef.current = setTimeout(poll, backoffRef.current)
    }
  }, [id, fetchFull])

  useEffect(() => {
    mountedRef.current = true
    doneRef.current = false
    lastSeqRef.current = 0
    backoffRef.current = POLL_INTERVAL_MS
    errorStartRef.current = null
    setEvents([])
    setInvoice(null)
    setLoading(true)
    setError(null)
    setReconnecting(false)

    // Initial fetch of invoice details
    getInvoice(id)
      .then(inv => {
        if (!mountedRef.current) return
        if (inv && (inv.status === 'completed' || inv.status === 'failed')) {
          doneRef.current = true
          setInvoice(inv)
          setLoading(false)
          // Fetch events for pipeline visualization
          getInvoiceEvents(id, 0).then(data => {
            if (!mountedRef.current) return
            if (data.events) {
              setEvents(data.events.sort((a, b) => (a.seq || 0) - (b.seq || 0)))
              lastSeqRef.current = data.events.length
                ? Math.max(...data.events.map(e => e.seq || 0))
                : 0
            }
          }).catch(evErr => {
            console.error('Failed to load initial events:', evErr)
          })
        } else {
          // In progress or queued, keep initial invoice object if present
          if (inv) setInvoice(inv)
          timeoutRef.current = setTimeout(poll, 100)
        }
      })
      .catch(err => {
        if (!mountedRef.current) return
        setError(err.message)
        setLoading(false)
      })

    return () => {
      mountedRef.current = false
      if (timeoutRef.current) clearTimeout(timeoutRef.current)
    }
  }, [id, poll])

  const retry = useCallback(() => {
    if (!mountedRef.current) return
    setError(null)
    setReconnecting(false)
    errorStartRef.current = null
    doneRef.current = false
    backoffRef.current = POLL_INTERVAL_MS
    setLoading(true)
    fetchFull().then(() => {
      if (!doneRef.current) {
        timeoutRef.current = setTimeout(poll, 100)
      }
    })
  }, [poll, fetchFull])

  return { invoice, events, loading, error, reconnecting, retry }
}
