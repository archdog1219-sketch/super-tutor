'use client'

import React from 'react'
import type { StudyState } from '../types'
import Link from 'next/link'
import { Pips } from '../practice/Pips'

const LEVEL_WORD = { easy: 'an easier', medium: 'a medium', hard: 'a harder' } as const

/** One bar for the whole plan, then how you are doing on the area you are working on right now. */
export function PlanProgress({ state }: { state: StudyState }) {
  const unit = state.current
  return (
    <section aria-label="Your progress" className="space-y-3 rounded border bg-[var(--card)] px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="text-lg font-bold">{unit ? `Skill ${state.done + 1} of ${state.total}: ${unit.name}` : 'Your plan is complete'}</h2>
        <p className="text-sm text-[var(--muted-foreground)]">{`${state.done} of ${state.total} skills finished`}</p>
      </div>
      <div
        role="progressbar"
        aria-label="Plan progress"
        aria-valuemin={0}
        aria-valuemax={state.total}
        aria-valuenow={state.done}
        aria-valuetext={`${state.done} of ${state.total} skills finished`}
        className="h-3 overflow-hidden rounded-full bg-[var(--muted)]"
      >
        <div className="h-full rounded-full bg-[var(--primary)]" style={{ width: `${state.percent}%` }} />
      </div>
      {unit && (
        <>
          {unit.reason && <p className="text-[15px]">{unit.reason}</p>}
          <div className="flex flex-wrap items-center gap-4">
            <Pips recent={unit.practice.recent} window={unit.practice.window} />
            <p className="max-w-[60ch] text-[15px]">
              <b className="font-extrabold">To finish this skill:</b>{' '}
              {`get ${unit.practice.needed} of your last ${unit.practice.window} right, mostly on medium and hard questions. `}
              <Link href="/coach" className="underline">Short on time? Ask your tutor to change this.</Link>{' '}
              {unit.stage === 'learn'
                ? 'Your tutor wants to go over the idea with you first.'
                : unit.practice.n === 0
                  ? 'Your tutor starts you off with a problem.'
                  : `Your tutor is giving you ${LEVEL_WORD[unit.practice.next_level]} question next.`}
            </p>
          </div>
        </>
      )}
    </section>
  )
}
