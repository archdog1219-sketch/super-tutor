'use client'

import React, { useState } from 'react'
import { SatApiError, satApi } from '../api'
import type { StudyState } from '../types'

const IDEAS = [
  'I have a test soon, so only give me hard problems',
  'Only math, and keep it short',
  'Easy and medium questions only, I want to rebuild confidence',
]

/** Tell your tutor how you want to study. It changes the plan and the questions it picks. */
export function TipsChat({ state, onState }: { state: StudyState; onState: (next: StudyState) => void }) {
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { prefs, log } = state.tips

  const run = async (call: () => Promise<StudyState>) => {
    setBusy(true)
    setError(null)
    try {
      onState(await call())
      setDraft('')
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const send = (text: string) => {
    const message = text.trim()
    if (message) void run(() => satApi.studyTips(message))
  }

  return (
    <details open={log.length > 0 || !prefs.empty} className="rounded border bg-[var(--card)] px-5 py-3">
      <summary className="cursor-pointer text-sm font-semibold">Tell your tutor how you want to study</summary>
      <div className="mt-3 space-y-3">
        <p className="max-w-[64ch] text-sm">
          Short on time? Preparing for a test? Say so and your tutor rebuilds the plan around it, for example which difficulty to use, which section, or how many skills to cover.
        </p>
        {!prefs.empty && (
          <p className="flex flex-wrap items-center gap-2 rounded bg-[var(--primary-soft)] px-3 py-2 text-sm">
            <span>
              <b>Right now:</b> {prefs.summary}.
            </span>
            <button type="button" disabled={busy} onClick={() => void run(satApi.studyTipsClear)} className="rounded border bg-[var(--card)] px-2 py-1 text-xs">
              Clear my instructions
            </button>
          </p>
        )}
        {log.length > 0 && (
          <ul aria-label="Conversation with your tutor" className="m-0 max-h-60 list-none space-y-2 overflow-y-auto p-0">
            {log.map((m, i) => (
              <li key={i} className={`max-w-[60ch] rounded-lg px-3 py-2 text-sm ${m.role === 'student' ? 'ml-auto bg-[var(--primary)] text-white' : 'border bg-[var(--background)]'}`}>
                <span className="sr-only">{m.role === 'student' ? 'You: ' : 'Tutor: '}</span>
                {m.text}
              </li>
            ))}
          </ul>
        )}
        {error && (
          <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-2 text-sm">
            {error}
          </p>
        )}
        <form
          onSubmit={e => {
            e.preventDefault()
            send(draft)
          }}
          className="flex gap-2"
        >
          <input
            aria-label="Message to your tutor"
            value={draft}
            maxLength={600}
            onChange={e => setDraft(e.target.value)}
            placeholder="e.g. I have a test coming up soon, so only give me hard problems"
            className="min-w-0 flex-1 rounded border bg-[var(--background)] px-3 py-2 text-sm"
          />
          <button type="submit" disabled={busy || !draft.trim()} className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
            {busy ? 'Updating…' : 'Send'}
          </button>
        </form>
        {log.length === 0 && (
          <div className="flex flex-wrap gap-2">
            {IDEAS.map(idea => (
              <button key={idea} type="button" disabled={busy} onClick={() => send(idea)} className="rounded-full border px-3 py-1 text-xs">
                {idea}
              </button>
            ))}
          </div>
        )}
      </div>
    </details>
  )
}
