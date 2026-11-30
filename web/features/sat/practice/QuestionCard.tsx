'use client'

import React, { useEffect, useRef, useState, type ReactNode } from 'react'
import { bankImageUrl, bankPartUrl, satApi } from '../api'
import { usePersistedToggle } from '../tools/usePersistedToggle'
import { SatMath } from '../SatMath'
import { PICTURE_SCALE, TrimmedImage } from './TrimmedImage'
import { QuestionTimer } from './QuestionTimer'
import { useHighlighter } from '../tools/useHighlighter'
import type { PublicQuestion, ResumeState } from '../types'

interface Props {
  question: PublicQuestion
  /** Receives the answer and whole seconds spent. The answer key never reaches this component. */
  onSubmit: (answer: string, seconds: number) => void
  disabled?: boolean
  /** Extra toolbar buttons owned by the screen (calculator, reference sheet). */
  toolbarExtra?: ReactNode
  /** Text of the submit button (a quiz says Next / Finish quiz). */
  submitLabel?: string
  /** Shows an "I don't know" button next to Submit; receives the seconds spent. */
  onDontKnow?: (seconds: number) => void
  /** Where the student had got to on this question when the app was last closed. */
  initial?: ResumeState
  /** Called as the student works (answer picked, answers crossed out, seconds spent) so it can be saved. */
  onDraft?: (draft: ResumeState) => void
}

const toolButton = (on: boolean) =>
  `rounded-md border px-3 py-1.5 text-sm ${on ? 'border-[var(--primary,#2563eb)] bg-[var(--primary,#2563eb)]/10 font-medium' : ''}`

/** Pictures are all drawn at one scale. When the question or a long answer would not fit its half of the screen at that scale, the answers go under the question instead of being shrunk. */
export function needsStack(stemWidth: number | null, choiceWidths: number[]): boolean {
  return (stemWidth !== null && stemWidth * PICTURE_SCALE > 620) || choiceWidths.some(w => w * PICTURE_SCALE > 430)
}

export function QuestionCard({ question, onSubmit, disabled = false, toolbarExtra, submitLabel = 'Submit', onDontKnow, initial, onDraft }: Props) {
  const [answer, setAnswer] = useState(initial?.answer ?? '')
  // A question picked up again keeps the seconds already spent on it, not the time the app was closed.
  const [startedAt] = useState(() => Date.now() - (initial?.elapsed ?? 0) * 1000)
  // Like the real test's toolbar, a tool you turn on stays on for the next question.
  const [highlightOn, setHighlightOn] = usePersistedToggle('sat-tool-highlight')
  const [eliminateOn, setEliminateOn] = usePersistedToggle('sat-tool-eliminate')
  const [flagged, setFlagged] = useState(Boolean(question.flagged))
  const toggleFlag = () => {
    const next = !flagged
    setFlagged(next)
    void Promise.resolve(satApi.setFlag(question.id, next)).catch(() => setFlagged(!next))
  }
  const [eliminated, setEliminated] = useState<string[]>(initial?.eliminated ?? [])
  const [stemWidth, setStemWidth] = useState<number | null>(null)
  const [choiceWidths, setChoiceWidths] = useState<Record<string, number>>({})
  const body = useRef<HTMLDivElement>(null)
  const { clear, supported } = useHighlighter(highlightOn, body)

  // Save the work in progress a moment after each change, and the clock every few seconds, so a crash loses almost nothing.
  const draftRef = useRef({ answer, eliminated })
  draftRef.current = { answer, eliminated }
  useEffect(() => {
    if (!onDraft || disabled) return
    const send = () => onDraft({ ...draftRef.current, elapsed: Math.round((Date.now() - startedAt) / 1000) })
    const soon = setTimeout(send, 300)
    return () => clearTimeout(soon)
  }, [answer, eliminated, onDraft, disabled, startedAt])
  useEffect(() => {
    if (!onDraft || disabled) return
    const id = setInterval(() => onDraft({ ...draftRef.current, elapsed: Math.round((Date.now() - startedAt) / 1000) }), 5000)
    return () => clearInterval(id)
  }, [onDraft, disabled, startedAt])

  const submit = () => {
    const trimmed = answer.trim()
    if (!trimmed || disabled) return
    onSubmit(trimmed, Math.round((Date.now() - startedAt) / 1000))
  }
  const toggleEliminated = (label: string) =>
    setEliminated(prev => (prev.includes(label) ? prev.filter(l => l !== label) : [...prev, label]))

  const isImage = Boolean(question.image)
  const stacked = isImage && needsStack(stemWidth, Object.values(choiceWidths))
  const rowsFromPicture = isImage && Boolean(question.choice_images)
  const passage = question.passage_latex?.trim()
  const stem = <SatMath text={question.stem_latex} className="text-[15px] leading-relaxed" />

  // One row per answer: the whole row is the click target, and a crossed-out answer is struck through end to end.
  const choices = (
    <fieldset
      className={isImage && !rowsFromPicture ? 'grid grid-cols-2 gap-2' : 'space-y-2'}
      disabled={disabled}
    >
      <legend className="sr-only">Answer choices</legend>
      {(question.choices ?? []).map(choice => {
        const out = eliminated.includes(choice.label)
        const picked = answer === choice.label
        const part = choice.label as 'A' | 'B' | 'C' | 'D'
        return (
          <div key={choice.label} className="flex items-stretch gap-2">
            <label
              data-testid={`row-${choice.label}`}
              data-eliminated={out ? 'true' : 'false'}
              className={`relative flex flex-1 cursor-pointer items-center gap-3 rounded-lg border-2 p-3 ${
                picked
                  ? 'border-[var(--primary,#2563eb)] bg-[var(--primary,#2563eb)]/5'
                  : 'border-[var(--border,#d1d5db)] hover:border-[var(--primary,#2563eb)]/50'
              } ${rowsFromPicture ? (out ? 'bg-neutral-100 text-neutral-900' : 'bg-white text-neutral-900') : out ? 'bg-[var(--muted,#f3f4f6)]' : ''} ${out ? 'opacity-60' : ''}`}
            >
              <input
                type="radio"
                name={`answer-${question.id}`}
                value={choice.label}
                checked={picked}
                onChange={() => setAnswer(choice.label)}
                className="sr-only"
              />
              <span
                aria-hidden="true"
                className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 text-sm font-semibold ${
                  picked
                    ? 'border-[var(--primary,#2563eb)] bg-[var(--primary,#2563eb)] text-white'
                    : 'border-current'
                }`}
              >
                {choice.label}
              </span>
              {rowsFromPicture ? (
                <div className="flex-1"><TrimmedImage src={bankPartUrl(question.id, part)} alt={`Choice ${choice.label}`} onSize={w => setChoiceWidths(p => (p[choice.label] === w ? p : { ...p, [choice.label]: w }))} className="!bg-transparent" /></div>
              ) : (
                choice.text_latex && <SatMath text={choice.text_latex} className="text-[15px] [&_p]:my-0" />
              )}
              {out && (
                <span
                  data-testid={`strike-${choice.label}`}
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-2 top-1/2 h-0.5 -translate-y-1/2 bg-current"
                />
              )}
            </label>
            {eliminateOn && (
              <button
                type="button"
                aria-label={`${out ? 'Restore' : 'Eliminate'} choice ${choice.label}`}
                onClick={() => toggleEliminated(choice.label)}
                className="w-10 rounded-lg border text-sm"
              >
                {out ? '↺' : '✕'}
              </button>
            )}
          </div>
        )
      })}
    </fieldset>
  )

  const gridIn = (
    <label className="block space-y-1">
      <span className="text-sm font-medium">Your answer</span>
      <input
        type="text"
        inputMode="decimal"
        value={answer}
        disabled={disabled}
        onChange={event => setAnswer(event.target.value)}
        className="w-40 rounded-md border border-[var(--border,#d1d5db)] bg-transparent px-3 py-2"
        placeholder="e.g. 3/4 or 0.75"
      />
    </label>
  )
  const answerArea = question.kind === 'mcq' ? choices : gridIn

  return (
    <form
      className="space-y-4"
      onSubmit={event => {
        event.preventDefault()
        submit()
      }}
    >
      <style>{`::highlight(sat-user-highlight){background:#fde047;color:#111}`}</style>
      {(question.domain_name || question.difficulty) && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-medium text-[var(--muted-foreground,#6b7280)]">
            {question.domain_name ? `${question.domain_name} · ${question.skill_name ?? ''}` : ''}
          </p>
          {question.difficulty && (
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                question.difficulty === 'hard'
                  ? 'bg-red-500/15 text-red-700 dark:text-red-300'
                  : question.difficulty === 'medium'
                    ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                    : 'bg-green-500/15 text-green-700 dark:text-green-300'
              }`}
            >
              {question.difficulty[0].toUpperCase() + question.difficulty.slice(1)}
            </span>
          )}
        </div>
      )}
      <div
        className="flex flex-wrap items-center gap-2 border-b pb-3"
        role="toolbar"
        aria-label="Test tools"
      >
        {supported && !isImage && (
          <button
            type="button"
            aria-pressed={highlightOn}
            onClick={() => setHighlightOn(v => !v)}
            className={toolButton(highlightOn)}
          >
            Highlight
          </button>
        )}
        {highlightOn && supported && !isImage && (
          <button type="button" onClick={clear} className="text-xs underline">
            Clear highlights
          </button>
        )}
        {question.kind === 'mcq' && (
          <button
            type="button"
            aria-pressed={eliminateOn}
            onClick={() => setEliminateOn(v => !v)}
            className={toolButton(eliminateOn)}
          >
            Eliminate answers
          </button>
        )}
        <button type="button" aria-pressed={flagged} onClick={toggleFlag} className={toolButton(flagged)}>
          {flagged ? 'Flagged' : 'Flag for later'}
        </button>
        {toolbarExtra}
        <QuestionTimer startedAt={startedAt} running={!disabled} section={question.section === 'rw' ? 'rw' : 'math'} />
      </div>

      {/* Like the real test: the question on the left, the answers on the right, a line between. */}
      <div ref={body} data-testid="split" className={`grid overflow-hidden rounded-lg border bg-[var(--card,transparent)] ${isImage ? (stacked ? 'grid-cols-1' : 'md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]') : 'md:grid-cols-2'}`}>
        {isImage ? (
          <>
            <div className="p-5">
              <TrimmedImage src={rowsFromPicture ? bankPartUrl(question.id, 'stem') : bankImageUrl(question.id, 'question')} alt="Question" onSize={setStemWidth} />
            </div>
            <div className={`space-y-3 border-t p-5 ${stacked ? '' : 'md:border-l md:border-t-0'}`}>
              <p className="text-sm font-medium text-[var(--muted-foreground,#6b7280)]">{question.kind === 'mcq' ? 'Choose the best answer' : 'Type your answer'}</p>
              {answerArea}
            </div>
          </>
        ) : (
          <>
            <div className="space-y-3 p-5">
              {question.figure && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={bankImageUrl(question.id, 'figure')} alt="Graph or table for this question" className="mx-auto max-w-full rounded bg-white" data-testid="figure" />
              )}
              {passage ? <SatMath text={passage} className="text-[15px] leading-relaxed" /> : stem}
            </div>
            <div className="space-y-4 border-t p-5 md:border-l md:border-t-0">
              {passage && stem}
              {answerArea}
            </div>
          </>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="submit"
          data-bouncy
          disabled={disabled || !answer.trim()}
          className="rounded-md bg-[var(--primary,#2563eb)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {submitLabel}
        </button>
        {onDontKnow && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => onDontKnow(Math.round((Date.now() - startedAt) / 1000))}
            className="rounded-md border px-4 py-2 text-sm disabled:opacity-50"
          >
            I don&apos;t know
          </button>
        )}
      </div>
    </form>
  )
}
