'use client'

import React, { useEffect, useState } from 'react'

/** Seconds per question the real test allows: math 35 in 35 minutes, reading and writing 27 in 32. */
export const PACE_SECONDS = { math: 60, rw: 71 } as const

export const clock = (seconds: number): string => {
  const s = Math.max(0, Math.round(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

const HIDE_KEY = 'supertutor.timer.hidden'
const readHidden = (): boolean => {
  try {
    return localStorage.getItem(HIDE_KEY) === '1'
  } catch {
    return false
  }
}

/**
 * The clock for one question. It starts when the question appears, stops when it is answered, and a new question gets
 * a new one (the card is keyed by question). It warms to amber past the test's pace for the section, then red.
 */
export function QuestionTimer({ startedAt, running, section }: { startedAt: number; running: boolean; section: 'math' | 'rw' }) {
  const [now, setNow] = useState(() => Date.now())
  const [hidden, setHidden] = useState(readHidden)
  const [frozenAt, setFrozenAt] = useState<number | null>(null)

  useEffect(() => {
    if (!running) return
    const id = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(id)
  }, [running])
  useEffect(() => {
    if (!running) setFrozenAt(prev => prev ?? Date.now())
    else setFrozenAt(null)
  }, [running])

  const toggle = () => {
    const next = !hidden
    setHidden(next)
    try {
      localStorage.setItem(HIDE_KEY, next ? '1' : '0')
    } catch {
      /* the choice just does not persist */
    }
  }

  const seconds = ((frozenAt ?? now) - startedAt) / 1000
  const pace = PACE_SECONDS[section]
  const state = seconds > pace * 1.75 ? 'way-over' : seconds > pace ? 'over' : 'on'
  const color = state === 'way-over' ? 'text-red-700 border-red-500/60 bg-red-500/10' : state === 'over' ? 'text-amber-700 border-amber-500/60 bg-amber-500/10' : 'text-[var(--foreground)] border-[var(--border,#d1d5db)]'

  return (
    <span className="ml-auto flex items-center gap-2">
      {!hidden && (
        <span role="timer" aria-label="Time on this question" data-pace={state} className={`rounded-md border px-3 py-1.5 text-sm font-semibold tabular-nums ${color}`}>
          {clock(seconds)}
        </span>
      )}
      <button type="button" onClick={toggle} className="text-xs underline">
        {hidden ? 'Show timer' : 'Hide timer'}
      </button>
    </span>
  )
}
