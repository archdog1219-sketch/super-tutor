'use client'

import { useSyncExternalStore } from 'react'
import { SatApiError, satApi } from '@/features/sat/api'
import type { AnswerResult, PublicQuestion, TutorSet } from '@/features/sat/types'
import { emitMascot } from '@/lib/mascot'
import { readCalculator } from '@/lib/desmos'

/** What is on the student's screen that the tutor can see. */
export interface TutorScreen {
  question: PublicQuestion
  /** What they answered, once they have. */
  answer: string | null
  result: AnswerResult | null
  /** The AI explanation already given, kept so the tutor does not have to write it again. */
  explanation?: string | null
}

export type TutorMsg =
  | { id: number; role: 'user'; text: string }
  | { id: number; role: 'assistant'; kind: 'text' | 'explanation'; text: string; /** about a question no longer on screen */ earlier?: boolean }
  | { id: number; role: 'assistant'; kind: 'timing'; verdict: string; message: string; tip?: string | null }
  | { id: number; role: 'assistant'; kind: 'official'; questionId: string; result: AnswerResult }
  | { id: number; role: 'assistant'; kind: 'method'; text: string }
  | { id: number; role: 'assistant'; kind: 'offer'; questionId: string; answer: string }
  | { id: number; role: 'assistant'; kind: 'changes'; changes: string[] }
  | { id: number; role: 'assistant'; kind: 'set'; set: TutorSet }

type NewMsg = TutorMsg extends infer M ? (M extends { id: number } ? Omit<M, 'id'> : never) : never

export interface TutorState {
  open: boolean
  messages: TutorMsg[]
  busy: boolean
  error: string | null
  screen: TutorScreen | null
}

let state: TutorState = { open: false, messages: [], busy: false, error: null, screen: null }
let nextId = 1
let hydrated = false
const reviewed = new Set<string>()
const listeners = new Set<() => void>()
const set = (patch: Partial<TutorState>) => {
  state = { ...state, ...patch }
  listeners.forEach(l => l())
}
const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => {
    listeners.delete(l)
  }
}
export const useTutorState = (): TutorState => useSyncExternalStore(subscribe, () => state, () => state)
export const getTutorState = () => state

const push = (...items: NewMsg[]) => set({ messages: [...state.messages, ...items.map(m => ({ ...m, id: nextId++ }) as TutorMsg)] })
const errorText = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)

/** Brings back the saved conversation the first time the window opens. */
async function hydrate() {
  if (hydrated) return
  hydrated = true
  try {
    const { log } = await satApi.tutorLog()
    if (log.length && state.messages.length === 0)
      set({ messages: log.map(m => (m.role === 'student' ? { id: nextId++, role: 'user' as const, text: m.text } : { id: nextId++, role: 'assistant' as const, kind: 'text' as const, text: m.text })) })
  } catch {
    /* a fresh conversation is fine */
  }
}

export function openTutor() {
  set({ open: true })
  void hydrate()
}
export const closeTutor = () => set({ open: false })
export const toggleTutor = () => (state.open ? closeTutor() : openTutor())

/** The page tells the tutor which question the student is looking at (or null when none). */
export const setTutorScreen = (screen: TutorScreen | null) => set({ screen })

export function clearTutor() {
  reviewed.clear()
  set({ messages: [], error: null })
  void satApi.tutorClear().catch(() => undefined)
}

const busy = async (work: () => Promise<void>) => {
  set({ busy: true, error: null })
  emitMascot('thinking')
  try {
    await work()
  } catch (e) {
    set({ error: errorText(e) })
  } finally {
    set({ busy: false })
    emitMascot('done')
  }
}

/** The student typed to the tutor. It is told about the question on screen and what is on their calculator. */
export async function sendTutorMessage(text: string) {
  const message = text.trim()
  if (!message || state.busy) return
  push({ role: 'user', text: message })
  await busy(async () => {
    const screen = state.screen
    const reply = await satApi.tutorChat({
      message,
      ...(screen ? { question_id: screen.question.id, answered: screen.result != null } : {}),
      ...(screen?.explanation ? { explanation: screen.explanation } : {}),
      calculator: readCalculator(),
    })
    if (reply.reply) push({ role: 'assistant', kind: 'text', text: reply.reply })
    for (const problem of reply.problems ?? []) push({ role: 'assistant', kind: 'text', text: problem })
    if (reply.changes.length) push({ role: 'assistant', kind: 'changes', changes: reply.changes })
    for (const made of reply.sets) push({ role: 'assistant', kind: 'set', set: made })
  })
}

export interface Answered {
  questionId: string
  answer: string
}

/**
 * Writes the AI explanation of an answered question (shown as a message and remembered for follow-ups).
 * `target` is the question an offer card belongs to, which may no longer be on screen; by default, the answered question on screen.
 */
export async function explainQuestion(deep = false, target?: Answered) {
  const screen = state.screen
  const t = target ?? (screen && screen.answer !== null ? { questionId: screen.question.id, answer: screen.answer } : null)
  if (!t || state.busy) return
  await busy(async () => {
    const got = await satApi.explain({ question_id: t.questionId, answer: t.answer, deep, ...(deep ? { confirmed: true } : {}) })
    // An offer from an earlier question may be used after moving on: say so, or it reads as being about the open one.
    push({ role: 'assistant', kind: 'explanation', text: got.text, ...(state.screen?.question.id !== t.questionId ? { earlier: true } : {}) })
    set({ screen: state.screen && state.screen.question.id === t.questionId ? { ...state.screen, explanation: got.text } : state.screen })
  })
}

/**
 * A question has just been answered and can no longer be changed: the tutor window opens, judges the timing, shows the official explanation,
 * and writes its own explanation straight away when the answer was wrong (or offers one when it was right).
 */
export async function startReview(screen: TutorScreen) {
  const { question, result } = screen
  set({ screen })
  openTutor()
  if (!result || reviewed.has(question.id)) return
  reviewed.add(question.id)
  push({ role: 'assistant', kind: 'text', text: result.correct ? 'That one is right. Here is how it went.' : screen.answer === 'IDK' ? "Let's work through this one together." : "Not that one. Let's look at it together." })
  if (result.timing) push({ role: 'assistant', kind: 'timing', verdict: result.timing.verdict, message: result.timing.message, tip: result.timing.tip ?? null })
  if (result.rationale_text || result.rationale_image) push({ role: 'assistant', kind: 'official', questionId: question.id, result })
  if (result.desmos_method) push({ role: 'assistant', kind: 'method', text: result.desmos_method })
  if (result.correct && screen.answer !== null) push({ role: 'assistant', kind: 'offer', questionId: question.id, answer: screen.answer })
  else await explainQuestion(false)
}

/** For tests: back to a blank slate. */
export function resetTutorStore() {
  state = { open: false, messages: [], busy: false, error: null, screen: null }
  hydrated = false
  nextId = 1
  reviewed.clear()
  listeners.forEach(l => l())
}
