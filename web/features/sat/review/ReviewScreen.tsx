'use client'

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { SatApiError, bankImageUrl, satApi } from '../api'
import { SatMath } from '../SatMath'
import type { Explanation, MissedItemData } from '../types'
import { ExplanationChat } from '../practice/ExplanationChat'
import { ExplanationPanel } from '../practice/ExplanationPanel'

const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)

/** One missed question: what was asked, what you answered, the right answer, and the tutor walking through it. */
function MissedCard({ item, onNext, last }: { item: MissedItemData; onNext: () => void; last: boolean }) {
  const { question, your_answer: given, correct_answer: correct } = item
  const [explanation, setExplanation] = useState<Explanation | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    setBusy(true)
    satApi
      .explain({ question_id: question.id, answer: given || 'IDK', deep: false })
      .then(e => live && setExplanation(e))
      .catch(e => live && setError(message(e)))
      .finally(() => live && setBusy(false))
    return () => {
      live = false
    }
  }, [question.id, given])

  return (
    <section aria-label="Missed question" className="space-y-4 rounded-xl border bg-[var(--card)] p-5 shadow-sm">
      <p className="text-sm text-[var(--muted-foreground)]">{item.skill_name}</p>
      {question.image ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={bankImageUrl(question.id, 'question')} alt="The question" className="max-w-full" />
      ) : (
        <div className="space-y-2">
          {question.figure && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={bankImageUrl(question.id, 'figure')} alt="Graph or table for this question" className="max-w-full rounded bg-white" />
          )}
          {question.passage_latex && <SatMath text={question.passage_latex} className="text-sm" />}
          <SatMath text={question.stem_latex} className="text-[15px]" />
          <ul className="space-y-1 text-sm">
            {(question.choices ?? []).map(c => (
              <li key={c.label}>
                <b>{c.label}.</b> <SatMath text={c.text_latex} className="inline" />
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-[15px]">
        {!given || given.toUpperCase() === 'IDK' ? 'You said you did not know. ' : `You answered ${given}. `}
        <b>{`Correct answer: ${correct}`}</b>
      </p>
      {error && (
        <p role="alert" className="text-sm text-[var(--bad)]">
          {error}
        </p>
      )}
      {busy && !explanation && <p className="text-sm">Your tutor is working through it…</p>}
      {explanation && (
        <>
          <ExplanationPanel explanation={explanation} />
          <ExplanationChat questionId={question.id} answer={given || 'IDK'} explanation={explanation.text} />
        </>
      )}
      <button type="button" data-bouncy onClick={onNext} className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white">
        {last ? 'Finish review' : 'Next missed question'}
      </button>
    </section>
  )
}

/** Walk through every question you missed in the diagnostic, one at a time. */
export function ReviewScreen() {
  const [items, setItems] = useState<MissedItemData[] | null>(null)
  const [index, setIndex] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [finished, setFinished] = useState(false)

  useEffect(() => {
    satApi
      .reviewMissed()
      .then(r => {
        // start with the ones not yet gone through; if everything was reviewed, let them do it again from the top
        const fresh = r.items.filter(i => !i.reviewed)
        setItems(fresh.length ? fresh : r.items)
      })
      .catch(e => setError(message(e)))
  }, [])

  if (error) return <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">{error}</p>
  if (!items) return <p className="text-sm">Loading what you missed…</p>
  if (items.length === 0)
    return (
      <section className="max-w-[64ch] space-y-3">
        <h1 className="text-xl font-semibold">Review your misses</h1>
        <p className="text-[15px]">There is nothing to review yet. Take the diagnostic and every question you miss shows up here to walk through.</p>
        <Link href="/diagnostic" className="inline-block rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
          Take the diagnostic
        </Link>
      </section>
    )
  if (finished)
    return (
      <section className="max-w-[64ch] space-y-3">
        <h1 className="text-xl font-semibold">Review finished</h1>
        <p className="text-[15px]">{`You went through ${items.length} question${items.length === 1 ? '' : 's'}. Your study plan will give you practice on these areas.`}</p>
        <Link href="/study" className="inline-block rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
          Go to your study plan
        </Link>
      </section>
    )

  const item = items[index]
  const last = index + 1 === items.length
  const next = () => {
    void satApi.reviewDone(item.question.id).catch(() => undefined)
    if (last) setFinished(true)
    else setIndex(index + 1)
  }
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Review your misses</h1>
        <p className="text-sm text-[var(--muted-foreground)]">{`Question ${index + 1} of ${items.length} that you missed in the diagnostic`}</p>
      </div>
      <MissedCard key={item.question.id} item={item} onNext={next} last={last} />
    </div>
  )
}
