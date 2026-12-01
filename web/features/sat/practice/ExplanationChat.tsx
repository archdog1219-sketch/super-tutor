'use client'

import React, { useState } from 'react'
import { SatApiError, satApi } from '../api'
import { emitMascot } from '@/lib/mascot'
import { useTutorPresence } from '@/lib/tutorPresence'
import { readCalculator } from '@/lib/desmos'
import { Bubble, Composer, Thinking, useStickToBottom } from '../chat/ChatParts'

interface Turn {
  role: 'user' | 'assistant'
  content: string
}

/** Follow-up questions to the tutor that wrote the explanation. The transcript lives here, not on the server. */
export function ExplanationChat({
  questionId,
  answer,
  explanation,
}: {
  questionId: string
  answer: string
  explanation: string
}) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const scroller = useStickToBottom(`${turns.length}:${busy}`)
  useTutorPresence(true)

  const send = async () => {
    const message = draft.trim()
    if (!message || busy) return
    setBusy(true)
    setError(null)
    emitMascot('thinking')
    const before = turns
    setTurns([...before, { role: 'user', content: message }])
    setDraft('')
    try {
      const reply = await satApi.chat({ question_id: questionId, answer, explanation, history: before, message, calculator: readCalculator() })
      setTurns([...before, { role: 'user', content: message }, { role: 'assistant', content: reply.text }])
    } catch (e) {
      setTurns(before)
      setDraft(message)
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
      emitMascot('done')
    }
  }

  return (
    <section aria-label="Ask about this explanation" className="anim-rise space-y-3 rounded-xl border bg-[var(--card)] p-4">
      <h3 className="text-sm font-semibold">Ask the tutor about this explanation</h3>
      {(turns.length > 0 || busy) && (
        <div ref={scroller} className="flex max-h-[420px] flex-col gap-3.5 overflow-y-auto pr-1">
          {turns.map((t, i) => (
            <Bubble key={i} role={t.role} text={t.content} />
          ))}
          {busy && <Thinking />}
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-[var(--bad)]">
          {error}
        </p>
      )}
      <div className="pt-8">
      <Composer value={draft} onChange={setDraft} onSend={() => void send()} busy={busy} label="Ask a follow-up question" placeholder="e.g. Why can't I just add instead?" />
      </div>
    </section>
  )
}
