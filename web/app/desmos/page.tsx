'use client'

import { useState } from 'react'
import { SatApiError, satApi } from '@/features/sat/api'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import { DesmosKeyForm } from '@/features/sat/tools/DesmosKeyForm'
import { Thinking } from '@/features/sat/chat/ChatParts'

type Level = 'any' | 'easy' | 'medium' | 'hard'

/** Desmos practice: the tutor writes questions made for the graphing calculator, and the Calculator button beside each one opens it. */
export default function DesmosPage() {
  const [started, setStarted] = useState(false)
  const [topic, setTopic] = useState('')
  const [count, setCount] = useState(5)
  const [level, setLevel] = useState<Level>('any')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)

  const make = async () => {
    setBusy(true)
    setError(null)
    setNote(null)
    try {
      const made = await satApi.desmosMakeSet({ count, ...(topic.trim() ? { topic: topic.trim() } : {}), ...(level !== 'any' ? { difficulty: level } : {}) })
      setNote(made.added === 0 ? 'No new questions were added: the tutor wrote ones you already have. Try a different topic or level.' : made.added === 1 ? 'Made 1 new question. It is AI-written, so check anything that looks off.' : `Made ${made.added} new questions. They are AI-written, so check anything that looks off.`)
      setStarted(true)
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Desmos practice</h1>
        {started && (
          <button type="button" onClick={() => setStarted(false)} className="rounded-lg border bg-[var(--card)] px-3 py-1.5 text-sm font-medium hover:bg-[var(--muted)]">
            Make more questions
          </button>
        )}
      </div>
      {!started ? (
        <div className="anim-rise grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)]">
          <section className="space-y-4 rounded-xl border bg-[var(--card)] p-5 shadow-[var(--shadow)]">
            <p className="text-sm leading-relaxed text-[var(--muted-foreground)]">
              The real SAT lets you use the Desmos graphing calculator on every math question. The tutor writes questions made for it, the Calculator button opens it beside each one, and the tutor can type things into it and show you the steps.
            </p>
            <label className="block space-y-1">
              <span className="text-sm font-medium">What should they be about? (optional)</span>
              <input value={topic} onChange={e => setTopic(e.target.value)} maxLength={200} placeholder="e.g. systems of equations, quadratics, regression" className="w-full rounded-lg border bg-transparent px-3 py-2 text-sm" />
            </label>
            <div className="flex flex-wrap gap-4">
              <label className="space-y-1 text-sm font-medium">
                How many
                <select value={count} onChange={e => setCount(Number(e.target.value))} className="mt-1 block rounded-lg border bg-[var(--card)] px-3 py-2 text-sm font-normal">
                  {[3, 5, 8, 10].map(n => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-sm font-medium">
                Difficulty
                <select value={level} onChange={e => setLevel(e.target.value as Level)} className="mt-1 block rounded-lg border bg-[var(--card)] px-3 py-2 text-sm font-normal">
                  <option value="any">A mix</option>
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" disabled={busy} onClick={() => void make()} className="rounded-lg bg-[var(--primary)] px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:brightness-110 active:scale-[0.98] disabled:opacity-60">
                Make questions
              </button>
              <button type="button" disabled={busy} onClick={() => setStarted(true)} className="rounded-lg border bg-[var(--card)] px-4 py-2 text-sm font-medium hover:bg-[var(--muted)] disabled:opacity-60">
                Practice the ones I have
              </button>
              {busy && <Thinking label="Writing questions" />}
            </div>
            {error && (
              <p role="alert" className="text-sm text-[var(--bad)]">
                {error}
              </p>
            )}
          </section>
          <section className="space-y-3 rounded-xl border bg-[var(--card)] p-5 shadow-[var(--shadow)]">
            <h2 className="text-sm font-semibold">Calculator key</h2>
            <DesmosKeyForm />
          </section>
        </div>
      ) : (
        <>
          {note && <p className="anim-rise rounded-lg bg-[var(--primary-soft)] px-3 py-2 text-sm">{note}</p>}
          <PracticeSession mode="practice" tool="desmos" />
        </>
      )}
    </div>
  )
}
