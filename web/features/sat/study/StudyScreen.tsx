'use client'

import React, { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { SatApiError, satApi } from '../api'
import type { StudyStage, StudyState, StudyUnit } from '../types'
import { PracticeSession } from '../practice/PracticeSession'
import { BuildPlan } from './BuildPlan'
import { LessonStep } from './LessonStep'
import { PlanOutline } from './PlanOutline'
import { PlanProgress } from './PlanProgress'
import { QuizRunner } from './QuizRunner'
import { QuizShelf } from './QuizShelf'

const LEVELS = ['easy', 'medium', 'hard'] as const
type Level = (typeof LEVELS)[number]
const rank = (l: string) => LEVELS.indexOf(l as Level)

/** The level after a lesson, the same rule as the server's finish_lesson: one step easier than the last question, kept within the levels the student allows. */
export function levelAfterLesson(levels: string[], allowed: string[]): Level {
  const last = rank(levels.at(-1) ?? 'medium')
  const i = Math.max(0, (last < 0 ? 1 : last) - 1)
  const ok = allowed.filter(l => rank(l) >= 0) as Level[]
  if (!ok.length || ok.includes(LEVELS[i])) return LEVELS[i]
  return ok.reduce((best, l) => (Math.abs(rank(l) - i) < Math.abs(rank(best) - i) || (Math.abs(rank(l) - i) === Math.abs(rank(best) - i) && rank(l) > rank(best)) ? l : best))
}

/** The study plan: the areas your tutor picked, worked through problem by problem. A lesson only appears if you struggle. */
export function StudyScreen() {
  const [state, setState] = useState<StudyState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [step, setStep] = useState<StudyStage | null>(null) // what the tutor does after this answer is read: a lesson, or the next area
  const [showLesson, setShowLesson] = useState(false)
  const [busy, setBusy] = useState(false)
  const [quiz, setQuiz] = useState<string | null>(null) // a checkpoint or area test in progress
  const [quizzesSeen, setQuizzesSeen] = useState(0) // bumped after a quiz or an answer so the list of quizzes refreshes

  const load = useCallback(() => {
    setError(null)
    satApi
      .study()
      .then(setState)
      .catch(e => setError(e instanceof SatApiError ? e.hint : (e as Error).message))
  }, [])
  useEffect(load, [load])

  const apply = (next: StudyState) => {
    setState(next)
    setStep(null)
    setShowLesson(false)
  }
  // After an answer the unit may flip to a lesson or to done; keep the answer on screen until the student moves on.
  const onUnit = (unit: StudyUnit) => {
    setQuizzesSeen(n => n + 1)
    setState(prev => (prev ? { ...prev, current: unit } : prev))
    setStep(unit.stage === 'practice' ? null : unit.stage)
  }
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
  if (quiz)
    return (
      <QuizRunner
        quizId={quiz}
        onExit={() => {
          setQuiz(null)
          load()
        }}
        onFinished={() => setQuizzesSeen(n => n + 1)}
      />
    )
  const shelf = <QuizShelf onStart={setQuiz} refresh={quizzesSeen} />

  const unit = state.current
  if (!unit)
    return (
      <div className="space-y-5">
        <PlanProgress state={state} />
        <section className="space-y-2 rounded border bg-[var(--card)] px-5 py-4">
          <h2 className="text-lg font-semibold">You finished every area.</h2>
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
        {shelf}
      </div>
    )

  // A lesson is its own screen, but only once the student has read what the tutor said about their last answer.
  const lessonOpen = unit.stage === 'learn' && step === null
  const before = unit.practice.levels.at(-1) ?? 'medium'
  const after = levelAfterLesson(unit.practice.levels, state.tips?.prefs?.levels ?? [])
  const promise = rank(after) < rank(before) ? 'try again with an easier problem' : `try another ${after} problem`
  // Back from the lesson: a fresh question, not the one just missed (which is saved as this unit's place to resume).
  const lessonDone = async () => {
    await Promise.resolve(satApi.resumeClear?.(`study:${unit.skill_id}`)).catch(() => undefined)
    return satApi.studyLessonDone(unit.skill_id)
  }
  const nextArea = state.units.find(u => u.status === 'locked')
  const stepLabel = step === 'learn' ? 'Go over the idea' : step === 'done' ? (nextArea ? `Skill finished. Next: ${nextArea.name}` : 'Skill finished. See your plan') : undefined
  const onStep = step === 'learn' ? () => setStep(null) : step === 'done' ? load : undefined
  return (
    <div className="space-y-5">
      <PlanProgress state={state} />
      {error && (
        <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}
      {unit.stuck && !lessonOpen && !step && (
        <section aria-label="Stuck" className="space-y-2 rounded border border-[var(--primary)] bg-[var(--primary-soft)] px-5 py-4">
          <p className="text-[15px]">
            <b>Your tutor sees this one is tough.</b> You can keep practicing, or set this skill aside: it moves to the end of your plan and you come back to it fresh.
          </p>
          <button type="button" disabled={busy} onClick={() => void act(() => satApi.studyDefer(unit.skill_id))} className="rounded border bg-[var(--card)] px-4 py-2 text-sm font-medium">
            Set this skill aside for now
          </button>
        </section>
      )}
      {lessonOpen ? (
        <>
          <p className="max-w-[64ch] text-[15px]">
            <b>Let&apos;s slow down.</b> A couple of those went wrong, so here is a short lesson on the idea. Then you {promise}.
          </p>
          <LessonStep key={`${unit.skill_id}-${unit.lessons}`} skillId={unit.skill_id} name={unit.name} onDone={() => void act(lessonDone)} />
        </>
      ) : (
        <>
          {unit.lessons > 0 && (
            <div>
              <button type="button" onClick={() => setShowLesson(v => !v)} className="rounded border px-3 py-1.5 text-sm">
                {showLesson ? 'Hide the lesson' : 'Review the lesson'}
              </button>
            </div>
          )}
          {showLesson && <LessonStep skillId={unit.skill_id} name={unit.name} readOnly />}
          <PracticeSession key={unit.skill_id} mode="practice" studySkill={unit.skill_id} onStudyUnit={onUnit} stepLabel={stepLabel} onStep={onStep} />
        </>
      )}
      {shelf}
      <PlanOutline units={state.units} />
    </div>
  )
}
