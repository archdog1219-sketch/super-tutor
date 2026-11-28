'use client'

import React, { useCallback, useEffect, useState } from 'react'
import { SatApiError, satApi } from '../api'
import { SatMath } from '../SatMath'

/** The tutor's short lesson on this skill, shown when you struggle. `onDone` is the way back to practice. */
export function LessonStep({ skillId, name, onDone, readOnly = false }: { skillId: string; name: string; onDone?: () => void; readOnly?: boolean }) {
  const [text, setText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    setText(null)
    setError(null)
    satApi
      .studyLesson(skillId)
      .then(r => setText(r.text))
      .catch(e => setError(e instanceof SatApiError ? e.hint : (e as Error).message))
  }, [skillId])
  useEffect(load, [load])

  const finish = async () => {
    if (!onDone) return
    setBusy(true)
    try {
      onDone()
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-label={`Lesson: ${name}`} className="space-y-4 rounded-xl border bg-[var(--card)] p-5 shadow-sm">
      {error ? (
        <div role="alert" className="space-y-2 rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          <p>{error}</p>
          <button type="button" onClick={load} className="rounded border px-3 py-1.5">
            Try again
          </button>
        </div>
      ) : text === null ? (
        <p className="text-sm">Your tutor is writing your lesson…</p>
      ) : (
        <SatMath text={text} className="max-w-[72ch] text-[15px] leading-relaxed [&_h1]:mt-5 [&_h1]:text-base [&_h1]:font-bold [&_h2]:mt-5 [&_h2]:text-base [&_h2]:font-bold [&_h3]:mt-5 [&_h3]:text-base [&_h3]:font-bold [&_h2:first-child]:mt-0 [&_p]:mt-2 [&_ul]:mt-2 [&_ul]:list-disc [&_ul]:pl-5" />
      )}
      {!readOnly && (
        <button
          type="button"
          data-bouncy
          disabled={busy || text === null}
          onClick={() => void finish()}
          className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          Back to practice
        </button>
      )}
    </section>
  )
}
