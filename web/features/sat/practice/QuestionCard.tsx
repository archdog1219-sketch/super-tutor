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
  /** The question's number on the strip above it (1, 2, 3…). */
  number?: number
  /** Called whenever the picked choice changes, so a hint can say what the student is leaning towards. */
  onPick?: (choice: string) => void
  /** Once the question is answered: the right choice, marked green (and a wrong pick red). */
  correctAnswer?: string
}

const toolButton = (on: boolean) =>
  `inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm transition-colors ${on ? 'border-[var(--primary)] bg-[var(--primary-soft)] font-medium text-[var(--primary)]' : 'border-transparent hover:bg-[var(--muted)]'}`

const ICONS: Record<string, string> = {
  highlight: 'M4 20l4-1 11-11-3-3L5 16zM14 6l3 3',
  eliminate: 'M5 12h14M8 7c1-2 7-3 8 0M16 17c-1 2-7 3-8 0',
  flag: 'M6 3h12v18l-6-4-6 4z',
  hint: 'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z',
  reference: 'M5 4h14v16H5zM9 8h6M9 12h6M9 16h3',
  calculator: 'M6 3h12v18H6zM9 7h6M9 12h1M12 12h1M15 12h0M9 16h1M12 16h1M15 16h0',
}

/** A toolbar button in the new style: a small line icon and a label. */
export function ToolButton({ icon, on = false, onClick, children, ...rest }: { icon: keyof typeof ICONS; on?: boolean; onClick: () => void; children: ReactNode } & Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, 'onClick' | 'children'>) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick} className={toolButton(on)} {...rest}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d={ICONS[icon]} />
      </svg>
      {children}
    </button>
  )
}

/** Pictures are all drawn at one scale. When the question or a long answer would not fit its half of the screen at that scale, the answers go under the question instead of being shrunk. */
export function needsStack(stemWidth: number | null, choiceWidths: number[]): boolean {
  return (stemWidth !== null && stemWidth * PICTURE_SCALE > 620) || choiceWidths.some(w => w * PICTURE_SCALE > 430)
}

/** The real digital SAT's grid-in box: digits, one decimal point or fraction slash, and an optional leading minus
 * sign, at most 5 of those characters (the minus sign does not count against the 5). Typing past that is blocked
 * rather than silently accepted and then marked wrong. */
export function clampGridIn(value: string): string {
  // The real answer box takes digits, one leading minus, . and /, and 5 characters (6 with the minus). Anything else is
  // refused as it is typed; a malformed answer like 1.2.3 is kept as typed and explained by gridInProblem, not rewritten.
  const cleaned = value.replace(/[\u2212\u2013\u2014]/g, '-').replace(/[^0-9./\- ]/g, '').replace(/\s+/g, ' ').trimStart()
  // A space inside is kept so "1 1/2" is shown and explained (no mixed numbers), not silently turned into 11/2.
  if (/\S\s\S/.test(cleaned.trimEnd()) || / $/.test(cleaned)) return cleaned.slice(0, 8)  // a trailing space is kept: the next key may make it "1 1"

  const negative = cleaned.startsWith('-')
  return (negative ? '-' : '') + (negative ? cleaned.slice(1) : cleaned).replace(/-/g, '').slice(0, 5)
}

/** Why a typed grid-in answer can't be submitted yet, or null when it is a number the real test would accept. */
export function gridInProblem(value: string): string | null {
  const v = value.trim()
  if (!v || /^-?(\d+\.?\d*|\.\d+|\d+\/\d+)$/.test(v)) return null
  if (/\S\s+\S/.test(v)) return 'Mixed numbers like 1 1/2 are not accepted: write 3/2 or 1.5.'
  if ((v.match(/[./]/g) ?? []).length > 1) return 'Use one decimal point or one fraction bar, not both or two.'
  if (/\/$|^-?\//.test(v)) return 'Finish the fraction: a number on both sides of the /.'
  return 'Enter a number, a decimal or a fraction like 3/4.'
}

export function QuestionCard({ question, onSubmit, disabled = false, toolbarExtra, submitLabel = 'Submit', onDontKnow, initial, onDraft, number, onPick, correctAnswer }: Props) {
  const [answer, setAnswer] = useState(initial?.answer ?? '')
  const [gridNote, setGridNote] = useState<string | null>(null)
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
  // The two panes need room: when the card is narrow (a window with the Tutor docked beside it) they stack instead.
  const [narrow, setNarrow] = useState(false)
  useEffect(() => {
    const el = body.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(() => setNarrow(el.clientWidth < 600))
    watch.observe(el)
    return () => watch.disconnect()
  }, [])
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

  useEffect(() => {
    if (answer) onPick?.(answer)
  }, [answer, onPick])

  const submit = () => {
    const trimmed = answer.trim()
    if (!trimmed || disabled) return
    onSubmit(trimmed, Math.round((Date.now() - startedAt) / 1000))
  }
  const toggleEliminated = (label: string) =>
    setEliminated(prev => (prev.includes(label) ? prev.filter(l => l !== label) : [...prev, label]))

  const isImage = Boolean(question.image)
  const stacked = narrow || (isImage && needsStack(stemWidth, Object.values(choiceWidths)))
  const rowsFromPicture = isImage && Boolean(question.choice_images)
  const passage = question.passage_latex?.trim()
  const stem = <SatMath text={question.stem_latex} className="font-serif text-[17px] leading-[1.65]" />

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
        const mark = correctAnswer === undefined ? null : choice.label === correctAnswer ? 'correct' : picked ? 'wrong' : null
        const part = choice.label as 'A' | 'B' | 'C' | 'D'
        return (
          <div key={choice.label} className="flex items-stretch gap-2">
            <label
              data-testid={`row-${choice.label}`}
              data-eliminated={out ? 'true' : 'false'}
              data-mark={mark ?? undefined}
              className={`relative flex flex-1 cursor-pointer items-center gap-3 rounded-[10px] border-[1.5px] px-3.5 py-2.5 transition-all duration-150 ${
                mark === 'correct'
                  ? 'border-green-600 bg-green-600/10 shadow-[0_0_0_1px_theme(colors.green.600)_inset]'
                  : mark === 'wrong'
                  ? 'border-red-500 bg-red-500/10 shadow-[0_0_0_1px_theme(colors.red.500)_inset]'
                  : picked
                  ? 'border-[var(--primary)] bg-[var(--primary-soft)] shadow-[0_0_0_1px_var(--primary)_inset]'
                  : 'border-[var(--foreground)]/70 hover:bg-[var(--muted)]'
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
                className={`flex h-[26px] w-[26px] shrink-0 items-center justify-center rounded-full border-[1.5px] text-[13px] font-semibold transition-colors ${
                  picked
                    ? 'border-[var(--primary)] bg-[var(--primary)] text-white'
                    : 'border-current'
                }`}
              >
                {choice.label}
              </span>
              {mark && (
                <span className={`order-last ml-auto shrink-0 text-xs font-semibold ${mark === 'correct' ? 'text-green-700 dark:text-green-400' : 'text-red-600 dark:text-red-400'}`}>
                  {mark === 'correct' ? '✓ Correct answer' : '✗ Your answer'}
                </span>
              )}
              {rowsFromPicture ? (
                <div className="flex-1"><TrimmedImage src={bankPartUrl(question.id, part)} alt={`Choice ${choice.label}`} onSize={w => setChoiceWidths(p => (p[choice.label] === w ? p : { ...p, [choice.label]: w }))} className="!bg-transparent" /></div>
              ) : (
                choice.text_latex && <SatMath text={choice.text_latex} className="font-serif text-[17px] [&_p]:my-0" />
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
        onChange={event => {
          const next = clampGridIn(event.target.value)
          const refused = next !== event.target.value.replace(/\s+/g, ' ').trimStart().replace(/[\u2212\u2013\u2014]/g, '-')
          // the note stays until the box is cleared, so "1e5" turning into "15" is never silent
          if (refused) setGridNote('The answer box only takes digits, - . and /, and 5 characters (6 with a minus sign), like the real test.')
          else if (!next) setGridNote(null)
          setAnswer(next)
        }}
        aria-describedby="grid-in-note"
        className="w-40 rounded-md border border-[var(--border,#d1d5db)] bg-transparent px-3 py-2"
        placeholder="e.g. 3/4 or 0.75"
      />
      {(gridInProblem(answer) ?? gridNote) && (
        <span id="grid-in-note" role="status" className="block text-xs text-amber-700 dark:text-amber-400">
          {gridInProblem(answer) ?? gridNote}
        </span>
      )}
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
        className="flex flex-wrap items-center gap-2 border-b border-dashed pb-3"
        role="toolbar"
        aria-label="Test tools"
      >
        <QuestionTimer startedAt={startedAt} running={!disabled} section={question.section === 'rw' ? 'rw' : 'math'} />
        {question.still_learning && (
          <span className="anim-pop inline-flex items-center gap-1.5 rounded-full bg-[var(--amber-soft)] px-2.5 py-1 text-xs font-semibold text-[var(--amber)]">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 3l2.5 5.5L20 9l-4 4 1 6-5-3-5 3 1-6-4-4 5.5-.5z" /></svg>
            Still learning
          </span>
        )}
        <span className="flex-1" />
        {supported && !isImage && (
          <ToolButton icon="highlight" on={highlightOn} onClick={() => setHighlightOn(v => !v)}>
            Highlight
          </ToolButton>
        )}
        {highlightOn && supported && !isImage && (
          <button type="button" onClick={clear} className="text-xs underline">
            Clear highlights
          </button>
        )}
        {question.kind === 'mcq' && (
          <ToolButton icon="eliminate" on={eliminateOn} onClick={() => setEliminateOn(v => !v)}>
            Eliminate answers
          </ToolButton>
        )}
        <ToolButton icon="flag" on={flagged} onClick={toggleFlag}>
          {flagged ? 'Flagged' : 'Flag for later'}
        </ToolButton>
        {toolbarExtra}
      </div>

      {/* Like the real test: the question on the left, the answers on the right, a line between. */}
      <div ref={body} data-testid="split" className={`grid overflow-hidden rounded-lg border bg-[var(--card,transparent)] ${stacked ? 'grid-cols-1' : isImage ? 'md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]' : 'md:grid-cols-2'}`}>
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
              {passage ? <SatMath text={passage} className="font-serif text-[17px] leading-[1.7]" /> : stem}
            </div>
            <div className="space-y-4 border-t p-5 md:border-l-2 md:border-t-0">
              {number !== undefined && (
                <div className="flex items-center overflow-hidden rounded-md bg-[var(--muted)]">
                  <span className="bg-[#111] px-3.5 py-2 text-[15px] font-bold text-white dark:bg-white dark:text-[#111]">{number}</span>
                  <span className="flex-1" />
                  <button type="button" onClick={toggleFlag} aria-label={flagged ? 'Remove flag' : 'Flag question'} className="px-3 py-1.5 text-[var(--foreground)]">
                    <svg width="17" height="17" viewBox="0 0 24 24" fill={flagged ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z" /></svg>
                  </button>
                </div>
              )}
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
          disabled={disabled || !answer.trim() || (question.kind !== 'mcq' && gridInProblem(answer) !== null)}
          className="rounded-lg bg-[var(--primary)] px-5 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:brightness-110 active:scale-[0.98] disabled:opacity-50"
        >
          {submitLabel}
        </button>
        {onDontKnow && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => onDontKnow(Math.round((Date.now() - startedAt) / 1000))}
            className="rounded-lg border bg-[var(--card)] px-4 py-2 text-sm font-medium transition-colors hover:bg-[var(--muted)] disabled:opacity-50"
          >
            I don&apos;t know
          </button>
        )}
      </div>
    </form>
  )
}
