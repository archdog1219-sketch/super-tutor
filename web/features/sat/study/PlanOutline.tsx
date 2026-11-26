'use client'

import React from 'react'
import type { StudyOutlineItem } from '../types'

/** Every unit in the plan, in order. Read-only: your tutor decides what is next. */
export function PlanOutline({ units }: { units: StudyOutlineItem[] }) {
  return (
    <details className="rounded border bg-[var(--card)] px-5 py-3">
      <summary className="cursor-pointer text-sm font-semibold">Your whole plan, in order</summary>
      <ol className="m-0 mt-3 list-none space-y-1.5 p-0">
        {units.map((u, i) => (
          <li
            key={u.skill_id}
            data-status={u.status}
            aria-current={u.status === 'current' ? 'step' : undefined}
            className={`flex items-baseline gap-3 text-sm ${u.status === 'locked' ? 'text-[var(--muted-foreground)]' : ''} ${u.status === 'current' ? 'font-bold' : ''}`}
          >
            <span aria-hidden="true" className="w-5 shrink-0 text-right tabular-nums">
              {u.status === 'done' ? '✓' : i + 1}
            </span>
            <span className="min-w-0">
              {u.name}
              <span className="font-normal text-[var(--muted-foreground)]">{` · ${u.domain}`}</span>
              {u.status === 'current' && <span className="font-normal">{' · you are here'}</span>}
              {u.status === 'locked' && u.defers > 0 && <span className="font-normal">{' · set aside, coming back'}</span>}
              {u.status === 'locked' && <span className="sr-only">, locked</span>}
            </span>
          </li>
        ))}
      </ol>
    </details>
  )
}
