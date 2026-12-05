'use client'

import React, { useEffect, useRef, useState } from 'react'
import { SatApiError, satApi } from '../api'
import { emitMascot } from '@/lib/mascot'
import { useTutorPresence } from '@/lib/tutorPresence'
import { readCalculator } from '@/lib/desmos'
import { Bubble, Composer, Thinking, TutorBadge, useStickToBottom } from '../chat/ChatParts'

/** Hints a student may ask for before the question counts as "still learning". */
export const FREE_HINTS = 3

interface Turn {
  role: 'user' | 'assistant'
  content: string
}

const QUICK = ['What is this asking?', 'Which idea do I need?', 'Give me a bigger hint']

/**
 * A small chat beside the question for a student who is stuck. It gives nudges, never the answer.
 * Past three hints the question is marked "still learning" so it comes back in review.
 */
export function TutorPanel({
  open,
  questionId,
  picked,
  onClose,
  onHints,
  onStillLearning,
}: {
  open: boolean
  questionId: string
  /** The choice the student is leaning towards right now, if any. */
  picked?: string
  onClose: () => void
  /** Told how many hints have been asked for on this question. */
  onHints: (used: number) => void
  onStillLearning: () => void
}) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [learning, setLearning] = useState(false)
  const scroller = useStickToBottom(`${turns.length}:${busy}`)
  useTutorPresence(open, 'hint')
  const used = turns.filter(t => t.role === 'user').length

  const send = async (text: string) => {
    const message = text.trim()
    if (!message || busy) return
    setBusy(true)
    setError(null)
    setDraft('')
    setTurns(prev => [...prev, { role: 'user', content: message }])
    emitMascot('thinking')
    try {
      const reply = await satApi.hint({ question_id: questionId, message, history: turns, picked, calculator: readCalculator() })
      setTurns(prev => [...prev, { role: 'assistant', content: reply.text }])
      onHints(reply.hints_used)
      if (reply.still_learning && !learning) {
        setLearning(true)
        onStillLearning()
      }
    } catch (e) {
      setTurns(prev => prev.slice(0, -1))
      setDraft(message)
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
      emitMascot('done')
    }
  }

  // It opens beside the question, often low on the page: bring its whole window, text box included, on screen.
  const panel = useRef<HTMLElement>(null)
  useEffect(() => {
    if (open) panel.current?.scrollIntoView?.({ block: 'nearest' })
  }, [open])

  if (!open) return null
  return (
    <aside
      ref={panel}
      data-tutor-panel
      aria-label="Hint tutor"
      className="anim-panel flex w-full shrink-0 flex-col overflow-hidden rounded-xl border bg-[var(--card)] shadow-[var(--shadow)] lg:sticky lg:top-[64px] lg:h-[min(640px,calc(100vh-76px))] lg:w-[360px]"
    >
      <header className="flex items-center gap-2.5 border-b px-4 py-3">
        <TutorBadge />
        <div className="leading-tight">
          <h3 className="text-sm font-semibold">Hint</h3>
          <p className="text-xs text-[var(--muted-foreground)]">Hints for this question</p>
        </div>
        <button type="button" onClick={onClose} aria-label="Close hint tutor" className="ml-auto rounded-md px-2 text-lg leading-none text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]">
          ×
        </button>
      </header>
      <div className="flex items-center gap-1.5 border-b px-4 py-2 text-xs font-medium text-[var(--muted-foreground)]" aria-label={`${used} hints used`}>
        <span>Hints used</span>
        {Array.from({ length: FREE_HINTS }, (_, i) => (
          <i
            key={i}
            className={`h-1.5 w-[22px] rounded-full transition-colors duration-300 ${i < used ? (learning ? 'bg-[var(--amber)]' : 'bg-[var(--primary)]') : 'bg-[var(--border)]'}`}
          />
        ))}
        <span className="ml-1.5">{used > FREE_HINTS ? `${used} used` : `${used} of ${FREE_HINTS}`}</span>
      </div>
      <div ref={scroller} className="flex min-h-[220px] flex-1 flex-col gap-3.5 overflow-y-auto p-4">
        {turns.length === 0 && (
          <p className="anim-msg text-sm leading-relaxed text-[var(--muted-foreground)]">
            Stuck? Ask for a nudge. I won&apos;t give the answer away, but I can point you at the next step.
          </p>
        )}
        {turns.map((t, i) => (
          <Bubble key={i} role={t.role} text={t.content} />
        ))}
        {busy && <Thinking />}
        {learning && (
          <div className="anim-msg rounded-xl bg-[var(--amber-soft)] px-3 py-2.5 text-[13px] font-medium leading-relaxed text-[var(--amber)]">
            That&apos;s more than {FREE_HINTS} hints, so this question is marked <b>Still learning</b>. It will come back on the Flagged page so you can try it fresh.
          </div>
        )}
        {error && (
          <p role="alert" className="text-sm text-[var(--bad)]">
            {error}
          </p>
        )}
      </div>
      {turns.length < 2 && (
        <div className="flex flex-wrap gap-1.5 px-4 pb-2">
          {QUICK.map(q => (
            <button key={q} type="button" disabled={busy} onClick={() => void send(q)} className="rounded-full border bg-[var(--card)] px-2.5 py-1 text-xs font-medium transition-colors hover:bg-[var(--muted)] disabled:opacity-50">
              {q}
            </button>
          ))}
        </div>
      )}
      <div className="p-3 pt-9">
        <Composer value={draft} onChange={setDraft} onSend={() => void send(draft)} busy={busy} label="Ask the tutor for a hint" placeholder="Ask for a hint…" note="Hints never reveal the answer" />
      </div>
    </aside>
  )
}
