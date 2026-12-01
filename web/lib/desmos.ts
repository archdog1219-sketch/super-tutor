'use client'

import { useSyncExternalStore } from 'react'

/** A move the tutor can make on the student's calculator. */
export interface DesmosAction {
  expressions: string[]
  clear?: boolean
  note?: string
}

const MAX_EXPRESSIONS = 8
const MAX_LENGTH = 200

/**
 * Pulls the tutor's ```desmos blocks out of a reply. The block is plain JSON checked strictly (short strings only),
 * so nothing the tutor writes can do more than put expressions on the graph. A block that is not valid is dropped.
 */
export function parseDesmosBlocks(text: string): { text: string; actions: DesmosAction[] } {
  const actions: DesmosAction[] = []
  const stripped = text.replace(/```desmos\s*([\s\S]*?)```/gi, (_all, body: string) => {
    try {
      const data = JSON.parse(body) as Record<string, unknown>
      const raw = Array.isArray(data.expressions) ? data.expressions : []
      const expressions = raw.filter((e): e is string => typeof e === 'string' && e.trim().length > 0 && e.length <= MAX_LENGTH).slice(0, MAX_EXPRESSIONS)
      if (expressions.length || data.clear === true) {
        actions.push({
          expressions,
          ...(data.clear === true ? { clear: true } : {}),
          ...(typeof data.note === 'string' && data.note.length <= MAX_LENGTH ? { note: data.note } : {}),
        })
      }
    } catch {
      /* not valid: shown to nobody */
    }
    return ''
  })
  return { text: stripped.replace(/\n{3,}/g, '\n\n').trim(), actions }
}

// ---- the calculator, shared between the practice screen and the tutor ----------------------------------------------

/** What the app needs from the calculator window: put a move on the graph, and say what is on it. */
export interface CalculatorPort {
  apply: (action: DesmosAction) => void
  read: () => string[]
}

let port: CalculatorPort | null = null
let isOpen = false
let queue: DesmosAction[] = []
const listeners = new Set<() => void>()
const notify = () => listeners.forEach(l => l())
const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => {
    listeners.delete(l)
  }
}

export const useCalculatorOpen = (): boolean => useSyncExternalStore(subscribe, () => isOpen, () => false)
export const setCalculatorOpen = (open: boolean) => {
  isOpen = open
  notify()
}

/** Called by the calculator window when it is ready and when it goes away. Anything the tutor asked for while it was closed is applied now. */
export function registerCalculator(next: CalculatorPort | null) {
  port = next
  if (next) {
    const waiting = queue
    queue = []
    waiting.forEach(next.apply)
  }
}

/** Puts the tutor's expressions on the calculator, opening it first if it is closed. */
export function applyDesmosAction(action: DesmosAction) {
  if (port) port.apply(action)
  else {
    queue.push(action)
    setCalculatorOpen(true)
  }
}

/** What is on the calculator right now (short plain text), so the tutor can work from the student's own graph. */
export function readCalculator(): string[] {
  try {
    return (port?.read() ?? []).filter(e => typeof e === 'string' && e.trim() && e.length <= MAX_LENGTH).slice(0, 20)
  } catch {
    return []
  }
}

export const resetCalculatorBridge = () => {
  port = null
  isOpen = false
  queue = []
  notify()
}
