'use client'

import React, { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { SatApiError, satApi } from '../api'
import type { DiagnosticResult, PublicQuestion } from '../types'
import { emitMascot } from '@/lib/mascot'
import { QuestionCard } from './QuestionCard'

type Phase = 'intro' | 'loading' | 'running' | 'saving' | 'done'

/** A short test across every area: no feedback until the end, then a report that sets the starting point. */
export function DiagnosticRunner() {
  const [phase, setPhase] = useState<Phase>('loading')
  const [questions, setQuestions] = useState<PublicQuestion[]>([])
  const [index, setIndex] = useState(0)
  const [result, setResult] = useState<DiagnosticResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [empty, setEmpty] = useState(false)
  const answers = useRef<{ question_id: string; answer: string; time_seconds?: number }[]>([])

  const fail = (e: unknown) => setError(e instanceof SatApiError ? e.hint : (e as Error).message)

  useEffect(() => {
    let live = true
    satApi
      .diagnostic()
      .then(({ questions: qs }) => {
        if (!live) return
        setQuestions(qs)
        setEmpty(qs.length === 0)
        setPhase('intro')
      })
      .catch(e => live && (fail(e), setPhase('intro')))
    return () => {
      live = false
    }
  }, [])

  const start = () => {
    answers.current = []
    setIndex(0)
    setError(null)
    setPhase('running')
  }

  const record = async (answer: string, seconds: number) => {
    answers.current.push({ question_id: questions[index].id, answer, time_seconds: seconds })
    if (index + 1 < questions.length) return setIndex(index + 1)
    setPhase('saving')
    try {
      const res = await satApi.diagnosticSubmit(answers.current)
      setResult(res)
      emitMascot(res.correct * 2 >= res.n ? 'correct' : 'wrong')
      setPhase('done')
    } catch (e) {
      fail(e)
      setPhase('running')
    }
  }

  if (phase === 'done' && result)
    return (
      <section aria-label="Diagnostic result" className="space-y-5">
        <div className="space-y-1 rounded-xl bg-[#1a56c4] p-8 text-center text-white">
          <h1 className="text-3xl font-bold">Diagnostic done</h1>
          <p className="text-lg">{`${result.correct} of ${result.n} correct`}</p>
        </div>
        <div className="space-y-2">
          <h2 className="font-semibold">How you did in each area</h2>
          <ul className="space-y-2">
            {result.areas.map(a => (
              <li key={a.id} className="space-y-1">
                <div className="flex justify-between gap-3 text-sm">
                  <span>{a.name}</span>
                  <span className="tabular-nums text-[var(--muted-foreground)]">{`${a.correct} of ${a.n}`}</span>
                </div>
                <div className="h-1.5 rounded bg-[var(--muted)]">
                  <div className="h-1.5 rounded bg-[var(--primary)]" style={{ width: `${Math.round((a.correct / a.n) * 100)}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-sm text-[var(--muted-foreground)]">
          Your answers are saved, so your Study plan and your practice start from here.
        </p>
        <div className="flex gap-2">
          <Link href="/plan" className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
            See my plan
          </Link>
          <Link href="/practice" className="rounded border px-4 py-2 text-sm">
            Start practicing
          </Link>
        </div>
      </section>
    )

  if (phase === 'running' || phase === 'saving') {
    const last = index + 1 === questions.length
    return (
      <section aria-label="Diagnostic" className="space-y-4">
        <div>
          <h1 className="text-lg font-semibold">Diagnostic</h1>
          <p className="text-sm text-[var(--muted-foreground)]">{`Question ${index + 1} of ${questions.length}`}</p>
        </div>
        <div
          role="progressbar"
          aria-label="Diagnostic progress"
          aria-valuemin={0}
          aria-valuemax={questions.length}
          aria-valuenow={index}
          className="h-2 overflow-hidden rounded-full bg-[var(--muted)]"
        >
          <div className="h-full rounded-full bg-[#7c6fd6]" style={{ width: `${(index / questions.length) * 100}%` }} />
        </div>
        {error && (
          <p role="alert" className="rounded border border-red-500/40 bg-red-500/10 p-3 text-sm">
            {error}
          </p>
        )}
        <QuestionCard
          key={questions[index].id}
          question={questions[index]}
          disabled={phase === 'saving'}
          submitLabel={last ? 'Finish' : 'Next'}
          onSubmit={(a, s) => void record(a, s)}
        />
      </section>
    )
  }

  return (
    <section aria-label="Diagnostic" className="space-y-4">
      <h1 className="text-xl font-semibold">Diagnostic</h1>
      {phase === 'loading' ? (
        <p className="text-sm">Getting your questions…</p>
      ) : empty ? (
        <p className="text-sm">
          There are no questions yet to build a diagnostic from. Add some in the{' '}
          <Link href="/bank" className="underline">
            Question bank
          </Link>
          .
        </p>
      ) : (
        <>
          <p className="max-w-[64ch] text-sm text-[var(--muted-foreground)]">
            {`${questions.length} questions across every math and reading and writing area. `}There is no feedback until the end, just like the real
            thing, so answer as you would on test day. Your answers are saved and set your starting point.
          </p>
          {error && (
            <p role="alert" className="rounded border border-red-500/40 bg-red-500/10 p-3 text-sm">
              {error}
            </p>
          )}
          <button
            type="button"
            data-bouncy
            disabled={questions.length === 0}
            onClick={start}
            className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white"
          >
            Start the diagnostic
          </button>
        </>
      )}
    </section>
  )
}
