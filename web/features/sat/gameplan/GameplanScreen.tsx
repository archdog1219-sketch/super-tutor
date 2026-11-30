'use client'

import React, { useState } from 'react'
import Link from 'next/link'
import { SatApiError, satApi } from '../api'
import type { Gameplan } from '../types'
import { SatMath } from '../SatMath'

const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)
const mins = (n: number) => `${n} minutes`

/** A game plan for test day, built from your own practice: what to do first, what to leave for last, and where each kind of question sits. */
export function GameplanScreen() {
  const [plan, setPlan] = useState<Gameplan | null>(null)
  const [story, setStory] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const build = async () => {
    setBusy(true)
    setError(null)
    setStory(null)
    try {
      setPlan(await satApi.gameplan())
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  const askTutor = async () => {
    setBusy(true)
    setError(null)
    try {
      setStory((await satApi.gameplanExplain()).text)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <h1 className="text-xl font-semibold">Test day plan</h1>
      <p className="max-w-[66ch] text-[15px]">
        Your tutor looks at how fast and how accurately you answer each kind of question, then tells you what to do first on test day and where those questions are in the test, so you can jump straight to them. The more you practise with the timer on, the sharper it gets.
      </p>
      <div className="flex flex-wrap gap-2">
        <button type="button" data-bouncy disabled={busy} onClick={() => void build()} className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white disabled:opacity-50">
          {plan ? 'Rebuild my plan' : 'Build my test day plan'}
        </button>
        {plan?.ready && (
          <button type="button" disabled={busy} onClick={() => void askTutor()} className="rounded border px-4 py-2 text-sm">
            Ask my tutor to write it up
          </button>
        )}
      </div>
      {error && <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">{error}</p>}
      {plan && !plan.ready && (
        <p role="status" className="max-w-[66ch] rounded-md border p-3 text-sm">
          {plan.message} <Link href="/practice" className="underline">Go practise</Link>
        </p>
      )}
      {story && (
        <section aria-label="From your tutor" className="max-w-[70ch] space-y-2 rounded-xl border bg-[var(--card)] p-5">
          <h2 className="text-base font-semibold">From your tutor</h2>
          <SatMath text={story} className="text-[15px] leading-relaxed" />
        </section>
      )}
      {plan?.ready && (
        <>
          <section aria-label="Reading and Writing" className="space-y-3 rounded-xl border bg-[var(--card)] p-5">
            <h2 className="text-lg font-semibold">Reading and Writing</h2>
            <p className="text-sm text-[var(--muted-foreground)]">
              {`Each module has ${plan.budget.rw.questions} questions in ${mins(plan.budget.rw.minutes)}, about ${plan.budget.rw.per_question} seconds each. The four areas always come in the same order, so the question numbers below tell you where to jump. They are approximate: a module can differ by a question or two.`}
            </p>
            <h3 className="text-sm font-semibold">Do them in this order</h3>
            <ol className="space-y-2">
              {plan.rw.order.map(s => (
                <li key={s.name} className="text-[15px]">
                  <b>{`${s.step}. ${s.name}`}</b>
                  {` (questions ${s.questions}). `}
                  <span className="text-[var(--muted-foreground)]">{s.why}</span>
                </li>
              ))}
            </ol>
            <ul className="list-disc space-y-1 pl-5 text-[15px]">
              {plan.rw.notes.map(n => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          </section>
          <section aria-label="Math" className="space-y-3 rounded-xl border bg-[var(--card)] p-5">
            <h2 className="text-lg font-semibold">Math</h2>
            <p className="text-sm text-[var(--muted-foreground)]">
              {`Each module has ${plan.budget.math.questions} questions in ${mins(plan.budget.math.minutes)}, about ${plan.budget.math.per_question} seconds each.`}
            </p>
            <ul className="list-disc space-y-1 pl-5 text-[15px]">
              {plan.math.notes.map(n => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  )
}
