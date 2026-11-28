'use client'

import React, { useEffect, useRef, useState } from 'react'
import { SatApiError, satApi } from '../api'
import type { CoachState } from '../types'

const QUICK = [
  'What have I been getting wrong?',
  'Where am I slowest?',
  'What kinds of questions do I ask you about?',
  "I'm short on time: speed up my plan",
  'How am I doing overall?',
]

interface Turn {
  role: 'student' | 'tutor'
  text: string
  changes?: string[]
}

/** Talk to your tutor about your progress. It sees your real numbers and can change how fast the study plan moves. */
export function CoachScreen() {
  const [turns, setTurns] = useState<Turn[]>([])
  const [rules, setRules] = useState<CoachState['rules'] | null>(null)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    satApi
      .coach()
      .then(s => {
        setTurns(s.log)
        setRules(s.rules)
      })
      .catch(e => setError(e instanceof SatApiError ? e.hint : (e as Error).message))
  }, [])
  useEffect(() => end.current?.scrollIntoView?.({ block: 'end' }), [turns, busy])

  const send = async (text: string) => {
    const message = text.trim()
    if (!message || busy) return
    setBusy(true)
    setError(null)
    setDraft('')
    setTurns(prev => [...prev, { role: 'student', text: message }])
    try {
      const out = await satApi.coachChat(message)
      setTurns(prev => [...prev, { role: 'tutor', text: out.reply, changes: out.changes }])
      setRules(out.rules)
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const reset = async () => {
    setBusy(true)
    try {
      setRules((await satApi.coachReset()).rules)
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Ask your tutor</h1>
        <p className="max-w-[64ch] text-sm text-[var(--muted-foreground)]">
          Your tutor can see your answers, mistakes, pace and what you have asked about. Ask what you keep getting wrong, or tell it to change how fast your study plan moves.
        </p>
      </div>

      {rules && (
        <section aria-label="Study plan rule" className="flex flex-wrap items-center gap-3 rounded border bg-[var(--card)] px-4 py-3 text-sm">
          <span>
            <b>To finish a plan area:</b> {rules.summary}.
          </span>
          {!rules.default && (
            <button type="button" disabled={busy} onClick={() => void reset()} className="rounded border px-3 py-1 text-xs">
              Back to the standard rule
            </button>
          )}
        </section>
      )}

      <ul aria-label="Conversation" className="m-0 list-none space-y-3 p-0">
        {turns.map((t, i) => (
          <li key={i} className={t.role === 'student' ? 'flex justify-end' : ''}>
            <div className={`max-w-[85%] whitespace-pre-wrap rounded-lg px-4 py-2.5 text-[15px] ${t.role === 'student' ? 'bg-[var(--primary)] text-white' : 'border bg-[var(--card)]'}`}>
              <span className="sr-only">{t.role === 'student' ? 'You: ' : 'Tutor: '}</span>
              {t.text}
              {t.changes && t.changes.length > 0 && (
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm font-medium text-[var(--primary)]">
                  {t.changes.map(c => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
              )}
            </div>
          </li>
        ))}
        {busy && <li className="text-sm text-[var(--muted-foreground)]">Your tutor is looking at your numbers…</li>}
      </ul>
      <div ref={end} />

      {error && (
        <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}
      {turns.length === 0 && (
        <div className="flex flex-wrap gap-2">
          {QUICK.map(q => (
            <button key={q} type="button" disabled={busy} onClick={() => void send(q)} className="rounded-full border px-3 py-1.5 text-sm">
              {q}
            </button>
          ))}
        </div>
      )}
      <form
        onSubmit={e => {
          e.preventDefault()
          void send(draft)
        }}
        className="flex gap-2"
      >
        <input
          aria-label="Message to your tutor"
          value={draft}
          maxLength={1000}
          onChange={e => setDraft(e.target.value)}
          placeholder="e.g. what have I been messing up on?"
          className="min-w-0 flex-1 rounded border bg-[var(--background)] px-3 py-2 text-sm"
        />
        <button type="submit" disabled={busy || !draft.trim()} className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
          Send
        </button>
      </form>
    </div>
  )
}
