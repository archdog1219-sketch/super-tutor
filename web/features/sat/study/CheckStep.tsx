'use client'

import React, { useCallback, useRef, useState } from 'react'
import { SatApiError, bankImageUrl, satApi } from '../api'
import { SatMath } from '../SatMath'
import type { CheckResult, CheckStart, Explanation, PublicQuestion } from '../types'
import { emitMascot } from '@/lib/mascot'
import { ExplanationChat } from '../practice/ExplanationChat'
import { ExplanationPanel } from '../practice/ExplanationPanel'
import { QuestionCard } from '../practice/QuestionCard'

const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)

/** One missed question from a check: the question, your answer, the right one, and the tutor on request. */
function MissedItem({ question, yourAnswer, correct }: { question: PublicQuestion; yourAnswer: string; correct: string }) {
  const [explanation, setExplanation] = useState<Explanation | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const explain = async () => {
    setBusy(true)
    setError(null)
    try {
      setExplanation(await satApi.explain({ question_id: question.id, answer: yourAnswer, deep: false }))
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <li className="space-y-3 rounded-lg border bg-[var(--card)] p-4">
      {question.image ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={bankImageUrl(question.id, 'question')} alt="The question" className="max-w-full" />
      ) : (
        <div className="space-y-2">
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
      <p className="text-sm">
        {yourAnswer.toUpperCase() === 'IDK' ? 'You said you did not know. ' : `You answered ${yourAnswer}. `}
        <b>{`Correct answer: ${correct}`}</b>
      </p>
      {error && (
        <p role="alert" className="text-sm text-[var(--bad)]">
          {error}
        </p>
      )}
      {explanation ? (
        <>
          <ExplanationPanel explanation={explanation} />
          <ExplanationChat questionId={question.id} answer={yourAnswer} explanation={explanation.text} />
        </>
      ) : (
        <button type="button" disabled={busy} onClick={() => void explain()} className="rounded-md border px-3 py-1.5 text-sm">
          {busy ? 'Explaining…' : 'Explain this one'}
        </button>
      )}
    </li>
  )
}

/** The mastery check: five questions, no feedback until the end, then a result that says what to do about it. */
export function CheckStep({ skillId, fastTrack, onDone }: { skillId: string; fastTrack: boolean; onDone: () => void }) {
  const [quiz, setQuiz] = useState<CheckStart | null>(null)
  const [index, setIndex] = useState(0)
  const [result, setResult] = useState<CheckResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const answers = useRef<{ question_id: string; answer: string; time_seconds?: number }[]>([])

  const start = useCallback(async () => {
    setBusy(true)
    setError(null)
    setResult(null)
    setIndex(0)
    answers.current = []
    try {
      setQuiz(await satApi.studyCheckStart(skillId))
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }, [skillId])

  const record = async (answer: string, seconds: number) => {
    if (!quiz) return
    answers.current.push({ question_id: quiz.questions[index].id, answer, time_seconds: seconds })
    if (index + 1 < quiz.questions.length) return setIndex(index + 1)
    setBusy(true)
    try {
      const res = await satApi.studyCheckSubmit(skillId, answers.current)
      setResult(res)
      emitMascot(res.passed ? 'correct' : 'wrong')
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  if (result && quiz) {
    const byId = new Map(quiz.questions.map(q => [q.id, q]))
    const missed = result.results.filter(r => !r.correct)
    return (
      <section aria-label="Mastery check result" className="space-y-4">
        <div className="space-y-2 rounded-xl p-8 text-center text-white" style={{ background: result.passed ? '#1a56c4' : '#7a2e2e' }}>
          <h2 className="text-3xl font-bold">{result.passed ? 'Unit complete!' : 'Not yet'}</h2>
          <p className="text-lg">
            {result.passed
              ? `${result.correct} of ${result.n} right. ${result.next ? `Next up: ${result.next.name}.` : 'That was the last unit.'}`
              : `${result.correct} of ${result.n} right. You needed ${result.needed}.`}
          </p>
        </div>
        {!result.passed && (
          <div className="space-y-2 rounded-lg border bg-[var(--card)] p-4">
            <h3 className="font-semibold">What your tutor saw</h3>
            {result.review ? (
              <SatMath text={result.review} className="text-[15px] leading-relaxed" />
            ) : (
              <p className="text-sm">Your tutor could not be reached for a read on this one. The questions you missed are below.</p>
            )}
            <p className="text-sm">
              {result.unit.stuck
                ? "You've missed this check twice. Practice once more, or set this unit aside and come back to it later."
                : 'Next you go back to guided practice on this skill, then try a new check.'}
            </p>
          </div>
        )}
        {missed.length > 0 && (
          <div className="space-y-2">
            <h3 className="font-semibold">{result.passed ? 'The ones you missed' : 'Go through what you missed'}</h3>
            <ul className="m-0 list-none space-y-3 p-0">
              {missed.map(r => {
                const q = byId.get(r.question_id)
                return q ? <MissedItem key={r.question_id} question={q} yourAnswer={r.your_answer} correct={r.correct_answer} /> : null
              })}
            </ul>
          </div>
        )}
        <button type="button" data-bouncy onClick={onDone} className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white">
          {result.passed ? (result.next ? 'Continue to the next unit' : 'See your plan') : 'Back to guided practice'}
        </button>
      </section>
    )
  }

  if (error)
    return (
      <div className="space-y-3">
        <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
        <button type="button" onClick={() => void start()} className="rounded-md border px-3 py-2 text-sm">
          Try again
        </button>
      </div>
    )

  if (!quiz)
    return (
      <section aria-label="Mastery check" className="space-y-3 rounded-xl border bg-[var(--card)] p-5 shadow-sm">
        <h2 className="text-lg font-semibold">{fastTrack ? 'Quick check' : 'Mastery check'}</h2>
        <p className="max-w-[62ch] text-[15px]">
          {fastTrack
            ? 'Your results say you already know this skill. Pass this short check to move on. If it goes badly, your tutor teaches it properly first.'
            : 'You are ready. Five questions on this skill, easy to hard, with new questions where possible. You will not see right or wrong until the end. Get 4 right to finish the unit.'}
        </p>
        <button type="button" data-bouncy disabled={busy} onClick={() => void start()} className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white disabled:opacity-50">
          {busy ? 'Getting your questions…' : 'Start the check'}
        </button>
      </section>
    )

  const last = index + 1 === quiz.questions.length
  return (
    <section aria-label="Quiz" className="space-y-4">
      <div>
        <h2 className="text-lg font-semibold">{quiz.title}</h2>
        <p className="text-sm text-[var(--muted-foreground)]">{`Question ${index + 1} of ${quiz.questions.length}`}</p>
      </div>
      <QuestionCard
        key={quiz.questions[index].id}
        question={quiz.questions[index]}
        disabled={busy}
        submitLabel={last ? 'Finish check' : 'Next'}
        onSubmit={(a, s) => void record(a, s)}
      />
    </section>
  )
}
