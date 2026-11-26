'use client'

import React, { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { SatApiError, satApi } from '../api'
import type { StudyState, StudyUnit } from '../types'
import { PracticeSession } from '../practice/PracticeSession'
import { BuildPlan } from './BuildPlan'
import { CheckStep } from './CheckStep'
import { LessonStep } from './LessonStep'
import { PlanOutline } from './PlanOutline'
import { PlanProgress } from './PlanProgress'
import { ScoreCard } from './ScoreCard'

/** The study plan: your tutor's course. One unit is open, the rest wait. */
export function StudyScreen() {
  const [state, setState] = useState<StudyState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [practising, setPractising] = useState<string | null>(null) // the unit whose practice screen is open
  const [leftPractice, setLeftPractice] = useState(false)
  const [showLesson, setShowLesson] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    setError(null)
    satApi
      .study()
      .then(setState)
      .catch(e => setError(e instanceof SatApiError ? e.hint : (e as Error).message))
  }, [])
  useEffect(load, [load])

  // Remember that this unit's practice screen was open, so finishing it does not jump straight to the check.
  const stage = state?.current?.stage
  const skill = state?.current?.skill_id ?? null
  useEffect(() => {
    if (stage === 'practice') setPractising(skill)
  }, [stage, skill])

  const apply = (next: StudyState) => {
    setState(next)
    setPractising(null)
    setLeftPractice(false)
    setShowLesson(false)
  }
  const onUnit = (unit: StudyUnit) => setState(prev => (prev ? { ...prev, current: unit } : prev))
  const act = async (run: () => Promise<StudyState>) => {
    setBusy(true)
    setError(null)
    try {
      apply(await run())
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!state) return error ? <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">{error}</p> : <p className="text-sm">Loading your plan…</p>
  if (!state.has_plan) return <BuildPlan state={state} onBuilt={apply} />

  const unit = state.current
  if (!unit)
    return (
      <div className="space-y-5">
        <PlanProgress state={state} />
        <section className="space-y-2 rounded border bg-[var(--card)] px-5 py-4">
          <h2 className="text-lg font-semibold">You finished every unit.</h2>
          <p className="text-[15px]">Keep your skills sharp in free practice, or add new results and rebuild your plan.</p>
          <div className="flex gap-2">
            <Link href="/practice" className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
              Free practice
            </Link>
            <button type="button" disabled={busy} onClick={() => void act(() => satApi.studyPlan({ confirmed: true, force: true }))} className="rounded border px-4 py-2 text-sm">
              Rebuild my plan
            </button>
          </div>
        </section>
        <ScoreCard prediction={state.prediction} />
      </div>
    )

  const practiceOpen = unit.stage === 'practice' || (unit.stage === 'check' && practising === unit.skill_id && !leftPractice)
  return (
    <div className="space-y-5">
      <PlanProgress state={state} />
      {error && (
        <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}
      {unit.stuck && unit.stage !== 'check' && (
        <section aria-label="Stuck" className="space-y-2 rounded border border-[var(--primary)] bg-[var(--primary-soft)] px-5 py-4">
          <p className="text-[15px]">
            <b>Your tutor sees you are stuck on this one.</b> You have missed its check twice. You can keep practicing, or set this unit aside:
            it moves to the end of your plan and you come back to it fresh.
          </p>
          <button type="button" disabled={busy} onClick={() => void act(() => satApi.studyDefer(unit.skill_id))} className="rounded border bg-[var(--card)] px-4 py-2 text-sm font-medium">
            Set this unit aside for now
          </button>
        </section>
      )}
      {unit.stage === 'learn' ? (
        <LessonStep key={unit.skill_id} skillId={unit.skill_id} name={unit.name} onDone={() => void act(() => satApi.studyLessonDone(unit.skill_id))} />
      ) : practiceOpen ? (
        <>
          <div>
            <button type="button" onClick={() => setShowLesson(v => !v)} className="rounded border px-3 py-1.5 text-sm">
              {showLesson ? 'Hide the lesson' : 'Review the lesson'}
            </button>
          </div>
          {showLesson && <LessonStep skillId={unit.skill_id} name={unit.name} readOnly />}
          <PracticeSession
            key={unit.skill_id}
            mode="practice"
            studySkill={unit.skill_id}
            onStudyUnit={onUnit}
            checkReady={unit.stage === 'check'}
            onStartCheck={() => setLeftPractice(true)}
          />
        </>
      ) : (
        <CheckStep key={unit.skill_id} skillId={unit.skill_id} fastTrack={unit.fast_track} onDone={load} />
      )}
      <ScoreCard prediction={state.prediction} />
      <PlanOutline units={state.units} />
    </div>
  )
}
