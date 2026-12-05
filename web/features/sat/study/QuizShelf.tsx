'use client'

import React, { useEffect, useState } from 'react'
import { satApi } from '../api'
import type { MasteryView } from '../types'

/**
 * The checkpoint quizzes (after every three skills of an area) and area tests (once every skill in the area is done)
 * the student has earned. Passing an area test is what masters the area.
 */
export function QuizShelf({ onStart, refresh = 0 }: { onStart: (quizId: string) => void; refresh?: number }) {
  const [mastery, setMastery] = useState<MasteryView | null>(null)
  useEffect(() => {
    Promise.resolve(satApi.mastery('mixed'))
      .then(m => setMastery(m ?? null))
      .catch(() => setMastery(null)) // the plan works without it
  }, [refresh])

  // Locked quizzes stay listed once the area has had a quiz, so a failed one doesn't just vanish.
  const quizzes = (mastery?.domains ?? []).flatMap(area =>
    area.items.filter(i => i.quiz_id && (i.status === 'ready' || i.status === 'passed' || (i.status === 'locked' && area.quizzed))).map(i => ({ ...i, area: area.name }))
  )
  if (!quizzes.length) return null
  return (
    <section aria-label="Checkpoints and area tests" className="space-y-2 rounded border bg-[var(--card)] px-5 py-4">
      <h2 className="text-sm font-semibold">Checkpoints and area tests</h2>
      <p className="text-sm text-[var(--muted-foreground)]">A short quiz after every few skills, and a test at the end of an area. Pass an area&apos;s test to master it.</p>
      <ul className="m-0 list-none space-y-1.5 p-0">
        {quizzes.map(q => {
          const label = `${q.area} ${q.kind === 'test' ? 'area test' : q.id.replace(/^.*:cp/, 'checkpoint ')}`
          return (
            <li key={q.id} data-status={q.status} className="flex flex-wrap items-center gap-3 text-sm">
              <span className="min-w-0 flex-1">
                {q.status === 'passed' && <span aria-hidden="true" className="mr-1 text-green-600">✓</span>}
                {label}
                {q.status === 'passed' && <span className="text-[var(--muted-foreground)]">{' · passed'}</span>}
                {q.status === 'locked' && (
                  <span className="text-[var(--muted-foreground)]">{` · locked: practise ${q.needs?.join('; ') || 'its skills'} to open it again`}</span>
                )}
              </span>
              {q.status !== 'locked' && <button
                type="button"
                onClick={() => onStart(q.quiz_id!)}
                aria-label={`${q.status === 'passed' ? 'Retake' : 'Take'} ${label}`}
                className={q.status === 'passed' ? 'rounded border px-3 py-1 text-xs' : 'rounded bg-[var(--primary)] px-3 py-1 text-xs font-medium text-white'}
              >
                {q.status === 'passed' ? 'Retake' : 'Take it'}
              </button>}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
