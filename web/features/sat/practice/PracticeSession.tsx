'use client'

import React, { useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { SatApiError, satApi } from '../api'
import type { ResumeState, AnswerResult, Explanation, MixChoice, PracticeTrack, PublicQuestion, StudyUnit } from '../types'
import { emitMascot } from '@/lib/mascot'
import { DeepConfirm } from '../DeepConfirm'
import { ExplanationChat } from './ExplanationChat'
import { ExplanationPanel } from './ExplanationPanel'
import { MistakeReason } from './MistakeReason'
import { OfficialExplanation } from './OfficialExplanation'
import { QuestionCard, ToolButton } from './QuestionCard'
import { FREE_HINTS, TutorPanel } from './TutorPanel'
import { ReferenceSheet } from '../tools/ReferenceSheet'
import { DesmosCalculator } from '../tools/DesmosCalculator'
import { setCalculatorOpen, useCalculatorOpen } from '@/lib/desmos'

/** What is sent as the answer when the student taps "I don't know" (the server tells the tutor in words). */
const DONT_KNOW = 'IDK'

interface Props {
  mode: 'practice' | 'diagnostic'
  skillIds?: string[]
  /** An area chosen by hand; otherwise the server picks the weakest open one. */
  domainId?: string | null
  /** Which path the roadmap is on; the server works on that path's current skill. */
  track?: PracticeTrack
  /** Mixed practice: the chosen areas. Questions alternate between math and English. */
  mix?: MixChoice
  /** With `mix`: which sections to draw from, in turn. Default is both. */
  sections?: ('math' | 'rw')[]
  /** Only questions made for this tool; the calculator opens beside each one. */
  tool?: 'desmos'
  /** Study plan: guided practice on this skill. Wrong answers are explained without being asked. */
  studySkill?: string
  /** Study plan: hears the unit's new state after every answer. */
  onStudyUnit?: (unit: StudyUnit) => void
  /** Study plan: the tutor has a next step (a lesson, or the next unit), so the next button takes it instead of asking another question. */
  stepLabel?: string
  onStep?: () => void
  /** Called after each saved answer so the mastery bar can refresh. */
  onAnswered?: () => void
  onFinish?: () => void
}

export function PracticeSession({ tool, mode, skillIds, domainId, track, mix, sections, studySkill, onStudyUnit, stepLabel, onStep, onAnswered, onFinish }: Props) {
  const [question, setQuestion] = useState<PublicQuestion | null>(null)
  const [queue, setQueue] = useState<PublicQuestion[]>([])
  const [index, setIndex] = useState(0)
  const [answer, setAnswer] = useState<string | null>(null)
  const [result, setResult] = useState<AnswerResult | null>(null)
  const [explanation, setExplanation] = useState<Explanation | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirmOpus, setConfirmOpus] = useState(false)
  const [error, setError] = useState<SatApiError | Error | null>(null)
  const [refOpen, setRefOpen] = useState(false)
  const [tutorOpen, setTutorOpen] = useState(false)
  const calcOpen = useCalculatorOpen()
  const [hints, setHints] = useState(0)
  const [learning, setLearning] = useState(false)
  const [leaning, setLeaning] = useState<string | undefined>(undefined)
  const seen = useRef<string[]>([])
  // Where this screen saves its place: the exact question and what was done on it.
  const scope = studySkill ? `study:${studySkill}` : mode === 'diagnostic' ? 'diagnostic' : 'practice'
  const [draft, setDraft] = useState<ResumeState | undefined>(undefined)
  const triedResume = useRef(false)
  const save = useCallback(
    (questionId: string, state: ResumeState) => {
      void Promise.resolve(satApi.resumeSave?.(scope, questionId, state)).catch(() => undefined)
    },
    [scope]
  )
  const turn = useRef(0)
  const resultRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (tool === 'desmos') setCalculatorOpen(true)
    return () => {
      if (tool === 'desmos') setCalculatorOpen(false)
    }
  }, [tool])

  const onPick = useCallback((choice: string) => setLeaning(choice), [])

  const reset = () => {
    setTutorOpen(false)
    setHints(0)
    setLearning(false)
    setLeaning(undefined)
    setAnswer(null)
    setResult(null)
    setExplanation(null)
    setError(null)
  }

  // The roadmap above can push the result off screen, so bring it into view as soon as an answer is graded.
  useEffect(() => {
    if (result) resultRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
  }, [result])

  const loadNext = useCallback(async () => {
    reset()
    try {
      const rotation = sections?.length ? sections : (['math', 'rw'] as ('math' | 'rw')[])
      const mixed = mix ? { mix, section: rotation[turn.current++ % rotation.length] } : {}
      if (studySkill) {
        const planned = await satApi.studyNext({ skill_id: studySkill, exclude: seen.current })
        seen.current.push(planned.id)
        setDraft(undefined)
        save(planned.id, {})
        return setQuestion(planned)
      }
      const next = await satApi.next({ ...(tool ? { tool } : {}), skill_ids: skillIds, exclude: seen.current, ...(domainId ? { domain_id: domainId } : {}), ...(track ? { track } : {}), ...mixed })
      seen.current.push(next.id)
      setDraft(undefined)
      save(next.id, {})
      setQuestion(next)
    } catch (e) {
      setQuestion(null)
      setError(e as Error)
    }
  }, [skillIds, domainId, track, mix, sections, studySkill, save, tool])

  useEffect(() => {
    // The first time this screen opens, put the student back on the exact question they left (if the app was closed mid-question).
    const saved = triedResume.current ? Promise.resolve(null) : Promise.resolve(satApi.resumeGet?.(scope)).catch(() => null)
    triedResume.current = true
    void saved.then(back => {
      if (mode === 'practice') {
        if (back?.question) {
          seen.current.push(back.question.id)
          setDraft(back.state)
          if (back.state?.result) {
            setResult(back.state.result)
            setAnswer(back.state.answer ?? null)
          }
          setQuestion(back.question)
          return
        }
        void loadNext()
        return
      }
      loadDiagnostic(back)
    })
    function loadDiagnostic(back: { question: PublicQuestion | null; state: ResumeState } | null) {
    satApi
      .diagnostic()
      .then(({ questions }) => {
        setQueue(questions)
        const at = back?.question ? questions.findIndex(q => q.id === back.question!.id) : -1
        if (at >= 0) {
          setIndex(at)
          setDraft(back!.state)
          if (back!.state?.result) {
            setResult(back!.state.result)
            setAnswer(back!.state.answer ?? null)
          }
        }
        setQuestion(questions[at >= 0 ? at : 0] ?? null)
        if (!questions.length)
          setError(new SatApiError('bank_empty', 'No diagnostic questions yet.', 404))
      })
      .catch(e => setError(e as Error))
    }
  }, [mode, loadNext, scope])

  const submit = async (value: string, seconds: number) => {
    if (!question) return
    setBusy(true)
    setError(null)
    try {
      const res = studySkill
        ? await satApi.studyAnswer({ skill_id: studySkill, question_id: question.id, answer: value, time_seconds: seconds })
        : await satApi.answer({ question_id: question.id, answer: value, time_seconds: seconds })
      setResult(res)
      setAnswer(value)
      save(question.id, { answer: value, result: res, index })
      emitMascot(res.correct ? 'correct' : 'wrong')
      if ('unit' in res) onStudyUnit?.(res.unit as StudyUnit)
      onAnswered?.()
      // They asked to be shown, or the plan's tutor is teaching and this one went wrong: explain without another click.
      if (value === DONT_KNOW || (studySkill && !res.correct)) void explain(false, value)
    } catch (e) {
      setError(e as Error)
    } finally {
      setBusy(false)
    }
  }

  const explain = async (deep: boolean, given: string | null = answer) => {
    if (!question || given === null) return
    setBusy(true)
    setError(null)
    emitMascot('thinking')
    try {
      const body = deep
        ? { question_id: question.id, answer: given, deep: true, confirmed: true }
        : { question_id: question.id, answer: given, deep: false }
      setExplanation(await satApi.explain(body))
    } catch (e) {
      setError(e as Error)
    } finally {
      setBusy(false)
      emitMascot('done')
    }
  }

  const advance = () => {
    if (stepLabel && onStep) return onStep()
    if (mode === 'practice') return void loadNext()
    const next = index + 1
    if (next >= queue.length) return onFinish?.()
    reset()
    setDraft(undefined)
    save(queue[next].id, { index: next })
    setIndex(next)
    setQuestion(queue[next])
  }

  const lastDiagnostic = mode === 'diagnostic' && index + 1 >= queue.length

  const main = (
    <div className="space-y-4">
      {mode === 'diagnostic' && queue.length > 0 && (
        <p className="text-sm text-[var(--muted-foreground,#6b7280)]">
          Question {index + 1} of {queue.length}
        </p>
      )}
      {error && (
        <div role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error instanceof SatApiError ? error.hint : error.message}
          {error instanceof SatApiError && error.code === 'bank_empty' && (
            <>
              {' '}
              <Link href="/bank" className="underline">
                Open the question bank
              </Link>
            </>
          )}
        </div>
      )}
      {question && (
        <div className="flex flex-col items-start gap-4 lg:flex-row">
          <div key={question.id} className="anim-rise min-w-0 w-full flex-1 rounded-xl border bg-[var(--card,transparent)] p-5 shadow-[var(--shadow)]">
            <QuestionCard
              key={question.id}
              question={learning ? { ...question, still_learning: true } : question}
              disabled={busy || result !== null}
              onSubmit={submit}
              onDontKnow={seconds => void submit(DONT_KNOW, seconds)}
              initial={draft}
              onDraft={state => save(question.id, state)}
              number={mode === 'diagnostic' ? index + 1 : seen.current.length}
              onPick={onPick}
              toolbarExtra={
                <>
                  {question.section !== 'rw' && (
                    <>
                      <ToolButton icon="calculator" on={calcOpen} onClick={() => setCalculatorOpen(!calcOpen)}>
                        Calculator
                      </ToolButton>
                      <ToolButton icon="reference" onClick={() => setRefOpen(true)}>
                        Reference
                      </ToolButton>
                    </>
                  )}
                  {result === null && (
                    <ToolButton icon="hint" on={tutorOpen} onClick={() => setTutorOpen(v => !v)}>
                      {`Hint${hints ? ` (${hints > FREE_HINTS ? `${hints}` : `${hints} of ${FREE_HINTS}`})` : ''}`}
                    </ToolButton>
                  )}
                </>
              }
            />
          </div>
          {result === null && (
            <TutorPanel
              key={`tutor-${question.id}`}
              open={tutorOpen}
              questionId={question.id}
              picked={leaning}
              onClose={() => setTutorOpen(false)}
              onHints={setHints}
              onStillLearning={() => setLearning(true)}
            />
          )}
        </div>
      )}
      {calcOpen && <DesmosCalculator />}
      {refOpen && <ReferenceSheet onClose={() => setRefOpen(false)} />}
      {result && (
        <div
          ref={resultRef}
          className={`scroll-mt-4 space-y-3 rounded-xl border-l-4 p-4 ${
            result.correct ? 'border-green-500 bg-green-500/5' : 'border-red-500 bg-red-500/5'
          }`}
        >
          <p
            className={`text-lg font-semibold ${result.correct ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}
          >
            {result.correct ? 'Correct' : answer === DONT_KNOW ? "Let's learn this one" : 'Wrong'}
          </p>
          <p>Correct answer: {result.correct_answer}</p>
          {result.timing && (
            <div
              data-testid="timing-note"
              className={`rounded-md border px-3 py-2 text-sm ${result.timing.verdict === 'on_time' ? 'border-green-600/40 bg-green-600/10' : result.timing.verdict === 'rushed' ? 'border-amber-500/40 bg-amber-500/10' : 'border-red-500/40 bg-red-500/10'}`}
            >
              <p className="font-medium">{result.timing.message}</p>
              {result.timing.tip && <p className="mt-1">{`To be faster on this kind of question: ${result.timing.tip}`}</p>}
            </div>
          )}
          {!result.correct && result.attempt_id && mode === 'practice' && (
            <MistakeReason attemptId={result.attempt_id} />
          )}
          {result.desmos_method && (
            <div className="anim-rise space-y-1 rounded-lg border bg-[var(--card)] px-3 py-2.5 text-sm">
              <p className="font-semibold">How to do it on Desmos</p>
              <p className="whitespace-pre-line leading-relaxed">{result.desmos_method}</p>
            </div>
          )}
          {question && <OfficialExplanation questionId={question.id} result={result} />}
          {explanation ? (
            <>
              <ExplanationPanel explanation={explanation} />
              {question && answer !== null && (
                <ExplanationChat
                  key={question.id}
                  questionId={question.id}
                  answer={answer}
                  explanation={explanation.text}
                />
              )}
            </>
          ) : (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void explain(false)}
                className="rounded-md border px-3 py-2 text-sm"
              >
                Explain
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => setConfirmOpus(true)}
                className="rounded-md border px-3 py-2 text-sm"
              >
                Explain deeper
              </button>
            </div>
          )}
          <button
            type="button"
            data-bouncy
            onClick={advance}
            className="rounded-md bg-[var(--primary,#2563eb)] px-4 py-2 text-sm font-medium text-white"
          >
            {stepLabel ?? (lastDiagnostic ? 'Finish' : 'Next question')}
          </button>
        </div>
      )}
      {confirmOpus && (
        <DeepConfirm
          title="Use Claude Opus for a deeper explanation?"
          onCancel={() => setConfirmOpus(false)}
          onConfirm={() => {
            setConfirmOpus(false)
            void explain(true)
          }}
        />
      )}
    </div>
  )

  return main
}
