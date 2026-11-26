'use client'

import React from 'react'
import type { StudyState, StudyStage } from '../types'
import { Pips } from '../practice/Pips'

const STEPS: { stage: StudyStage; label: string }[] = [
  { stage: 'learn', label: 'Lesson' },
  { stage: 'practice', label: 'Practice' },
  { stage: 'check', label: 'Mastery check' },
]
const ORDER: StudyStage[] = ['learn', 'practice', 'check', 'done']

/**
 * One bar for the whole plan, and three steps for the unit you are on. That is all the progress there is:
 * how many units are finished, and where you are in this one.
 */
export function PlanProgress({ state }: { state: StudyState }) {
  const unit = state.current
  const stageIndex = unit ? ORDER.indexOf(unit.stage) : 3
  const steps = unit?.fast_track ? STEPS.filter(s => s.stage === 'check').map(s => ({ ...s, label: 'Quick check' })) : STEPS
  return (
    <section aria-label="Your progress" className="space-y-3 rounded border bg-[var(--card)] px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="text-lg font-bold">{unit ? `Unit ${state.done + 1} of ${state.total}: ${unit.name}` : 'Your plan is complete'}</h2>
        <p className="text-sm text-[var(--muted-foreground)]">{`${state.done} of ${state.total} units finished`}</p>
      </div>
      <div
        role="progressbar"
        aria-label="Plan progress"
        aria-valuemin={0}
        aria-valuemax={state.total}
        aria-valuenow={state.done}
        aria-valuetext={`${state.done} of ${state.total} units finished`}
        className="h-3 overflow-hidden rounded-full bg-[var(--muted)]"
      >
        <div className="h-full rounded-full bg-[var(--primary)]" style={{ width: `${state.percent}%` }} />
      </div>
      {unit && (
        <>
          <ol aria-label="Steps in this unit" className="m-0 flex list-none flex-wrap gap-y-1 p-0">
            {steps.map((step, i) => {
              const here = unit.stage === step.stage
              const past = ORDER.indexOf(step.stage) < stageIndex
              return (
                <li
                  key={step.stage}
                  data-status={here ? 'current' : past ? 'done' : 'todo'}
                  aria-current={here ? 'step' : undefined}
                  className={`-ml-px flex items-center gap-2 border px-3 py-1.5 text-sm first:ml-0 first:rounded-l last:rounded-r ${here ? 'border-[var(--primary)] bg-[var(--primary-soft)] font-bold shadow-[inset_0_-3px_0_var(--primary)]' : 'border-[var(--border)] bg-[var(--card)]'} ${here || past ? '' : 'text-[var(--muted-foreground)]'}`}
                >
                  <span
                    aria-hidden="true"
                    className={`flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full border-[1.5px] text-xs font-bold ${here || past ? 'border-[var(--primary)] bg-[var(--primary)] text-white' : 'border-current'}`}
                  >
                    {past ? '✓' : i + 1}
                  </span>
                  {step.label}
                </li>
              )
            })}
          </ol>
          <StageHint state={state} />
        </>
      )}
    </section>
  )
}

function StageHint({ state }: { state: StudyState }) {
  const unit = state.current!
  if (unit.stage === 'learn') return <p className="text-[15px]">Read the lesson, then start practice.</p>
  if (unit.stage === 'practice') {
    const p = unit.practice
    return (
      <div className="flex flex-wrap items-center gap-4">
        <Pips recent={p.recent} window={p.recent_window} />
        <p className="max-w-[60ch] text-[15px]">
          <b className="font-extrabold">To open the mastery check:</b>{' '}
          {`answer at least ${p.min} questions and get ${p.recent_needed} of your last ${p.recent_window} right. You have answered ${p.n}.`}
        </p>
      </div>
    )
  }
  return (
    <p className="max-w-[64ch] text-[15px]">
      <b className="font-extrabold">{unit.fast_track ? 'Quick check:' : 'Mastery check:'}</b>{' '}
      {`${unit.check.n} questions, no feedback until the end. Get 4 right to finish this unit.`}
    </p>
  )
}
