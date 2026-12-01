'use client'

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { SatApiError, bankImageUrl, satApi } from '../api'
import { SatMath } from '../SatMath'
import type { PublicQuestion } from '../types'

type Item = { question: PublicQuestion; correct_answer: string; skill_name: string; still_learning?: boolean }
const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)

/** Every question you flagged, to look at again. Show the answer when you are ready; unflag it when you are done. */
export function FlaggedScreen() {
  const [items, setItems] = useState<Item[] | null>(null)
  const [shown, setShown] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.resolve(satApi.flags())
      .then(r => setItems(r.items))
      .catch(e => setError(message(e)))
  }, [])

  const unflag = (id: string) => {
    setItems(prev => (prev ?? []).filter(i => i.question.id !== id))
    void Promise.resolve(satApi.setFlag(id, false)).catch(() => undefined)
  }

  if (error) return <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">{error}</p>
  if (!items) return <p className="text-sm">Loading your flagged questions…</p>
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Flagged questions</h1>
      {items.length === 0 ? (
        <p className="max-w-[64ch] text-[15px]">
          Nothing flagged yet. Press <b>Flag for later</b> on any question to save it here.{' '}
          <Link href="/practice" className="underline">Go practise</Link>
        </p>
      ) : (
        items.map(({ question: q, correct_answer, skill_name, still_learning }) => (
          <section key={q.id} aria-label="Flagged question" className="space-y-3 rounded-xl border bg-[var(--card)] p-5">
            <p className="flex items-center gap-2 text-sm text-[var(--muted-foreground)]">{skill_name}{still_learning && <span className="rounded-full bg-[var(--amber-soft)] px-2 py-0.5 text-xs font-semibold text-[var(--amber)]">Still learning</span>}</p>
            {q.image ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={bankImageUrl(q.id, 'question')} alt="The question" className="max-w-full" />
            ) : (
              <div className="space-y-2">
                {q.figure && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={bankImageUrl(q.id, 'figure')} alt="Graph or table for this question" className="max-w-full rounded bg-white" />
                )}
                {q.passage_latex && <SatMath text={q.passage_latex} className="text-sm" />}
                <SatMath text={q.stem_latex} className="text-[15px]" />
                <ul className="space-y-1 text-sm">
                  {(q.choices ?? []).map(c => (
                    <li key={c.label}>
                      <b>{c.label}.</b> <SatMath text={c.text_latex} className="inline" />
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {shown.includes(q.id) ? (
              <p className="text-[15px]"><b>{`Correct answer: ${correct_answer}`}</b></p>
            ) : (
              <button type="button" onClick={() => setShown(s => [...s, q.id])} className="rounded-md border px-3 py-1.5 text-sm">
                Show the answer
              </button>
            )}
            <button type="button" onClick={() => unflag(q.id)} className="ml-3 text-sm underline">
              Remove flag
            </button>
          </section>
        ))
      )}
    </div>
  )
}
