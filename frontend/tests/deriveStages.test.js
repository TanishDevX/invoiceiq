import { describe, it, expect } from 'vitest'
import { deriveStages } from '../src/deriveStages.js'

const META_STAGES = [
  { name: 'read_document',  label: 'Read Document' },
  { name: 'extract_fields', label: 'Extract Fields' },
  { name: 'validate_fields',label: 'Validate Fields' },
  { name: 'check_vendor',   label: 'Check Vendor' },
  { name: 'check_duplicate',label: 'Check Duplicate' },
  { name: 'match_po',       label: 'Match PO' },
  { name: 'check_amounts',  label: 'Check Amounts' },
  { name: 'decide',         label: 'Decide' },
  { name: 'explain',        label: 'Explain' },
  { name: 'save_result',    label: 'Save Result' },
]

describe('deriveStages', () => {
  it('returns all stages as pending when no events', () => {
    const result = deriveStages([], META_STAGES)
    expect(result.length).toBe(10)
    expect(result.every(s => s.status === 'pending')).toBe(true)
    expect(result[0].name).toBe('read_document')
  })

  it('marks only running stage as running', () => {
    const events = [
      { seq: 1, stage: 'read_document', status: 'running', message: 'Reading…', details: {}, created_at: '2024-01-01T00:00:00Z' },
    ]
    const result = deriveStages(events, META_STAGES)
    expect(result.find(s => s.name === 'read_document').status).toBe('running')
    expect(result.find(s => s.name === 'extract_fields').status).toBe('pending')
  })

  it('computes durationMs from running to final event', () => {
    const events = [
      { seq: 1, stage: 'read_document', status: 'running', message: 'Start', details: {}, created_at: '2024-01-01T00:00:00.000Z' },
      { seq: 2, stage: 'read_document', status: 'passed', message: 'Done', details: { char_count: 1000 }, created_at: '2024-01-01T00:00:01.500Z' },
    ]
    const result = deriveStages(events, META_STAGES)
    const rd = result.find(s => s.name === 'read_document')
    expect(rd.status).toBe('passed')
    expect(rd.durationMs).toBe(1500)
    expect(rd.detail).toEqual({ char_count: 1000 })
  })

  it('marks skipped stages correctly (critical-missing bypass)', () => {
    const events = [
      { seq: 1, stage: 'read_document', status: 'running', message: '', details: {}, created_at: '2024-01-01T00:00:00Z' },
      { seq: 2, stage: 'read_document', status: 'passed', message: 'ok', details: {}, created_at: '2024-01-01T00:00:01Z' },
      { seq: 3, stage: 'extract_fields', status: 'running', message: '', details: {}, created_at: '2024-01-01T00:00:01Z' },
      { seq: 4, stage: 'extract_fields', status: 'passed', message: 'ok', details: {}, created_at: '2024-01-01T00:00:02Z' },
      { seq: 5, stage: 'validate_fields', status: 'running', message: '', details: {}, created_at: '2024-01-01T00:00:02Z' },
      { seq: 6, stage: 'validate_fields', status: 'failed', message: 'Missing fields', details: {}, created_at: '2024-01-01T00:00:02Z' },
      { seq: 7, stage: 'check_vendor', status: 'skipped', message: 'Bypassed', details: {}, created_at: '2024-01-01T00:00:02Z' },
      { seq: 8, stage: 'check_duplicate', status: 'skipped', message: 'Bypassed', details: {}, created_at: '2024-01-01T00:00:02Z' },
      { seq: 9, stage: 'match_po', status: 'skipped', message: 'Bypassed', details: {}, created_at: '2024-01-01T00:00:02Z' },
      { seq: 10, stage: 'check_amounts', status: 'skipped', message: 'Bypassed', details: {}, created_at: '2024-01-01T00:00:02Z' },
    ]
    const result = deriveStages(events, META_STAGES)
    expect(result.find(s => s.name === 'validate_fields').status).toBe('failed')
    expect(result.find(s => s.name === 'check_vendor').status).toBe('skipped')
    expect(result.find(s => s.name === 'check_amounts').status).toBe('skipped')
    expect(result.find(s => s.name === 'decide').status).toBe('pending')
  })

  it('handles failed stage', () => {
    const events = [
      { seq: 1, stage: 'check_vendor', status: 'running', message: '', details: {}, created_at: '2024-01-01T00:00:00Z' },
      { seq: 2, stage: 'check_vendor', status: 'failed', message: 'Unknown vendor', details: { vendor_name: 'Acme' }, created_at: '2024-01-01T00:00:00.500Z' },
    ]
    const result = deriveStages(events, META_STAGES)
    const cv = result.find(s => s.name === 'check_vendor')
    expect(cv.status).toBe('failed')
    expect(cv.message).toBe('Unknown vendor')
    expect(cv.detail).toEqual({ vendor_name: 'Acme' })
  })

  it('de-dupes events by using latest seq per stage', () => {
    // Duplicate events with same stage — latest (highest seq) should win
    const events = [
      { seq: 1, stage: 'decide', status: 'running', message: 'Start', details: {}, created_at: '2024-01-01T00:00:00Z' },
      { seq: 1, stage: 'decide', status: 'running', message: 'Start', details: {}, created_at: '2024-01-01T00:00:00Z' }, // duplicate
      { seq: 2, stage: 'decide', status: 'passed', message: 'Done', details: {}, created_at: '2024-01-01T00:00:01Z' },
    ]
    const result = deriveStages(events, META_STAGES)
    expect(result.find(s => s.name === 'decide').status).toBe('passed')
  })
})
