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

/** The part of the Desmos calculator the app uses. */
export interface DesmosCalculatorLike {
  setExpression: (e: { id: string; latex: string }) => void
  setBlank: () => void
  getExpressions: () => { id?: string; type?: string; latex?: string }[]
  getState: () => unknown
  setState: (state: unknown) => void
  resize: () => void
  destroy: () => void
}
export interface DesmosGlobal {
  GraphingCalculator: (el: HTMLElement, options?: Record<string, unknown>) => DesmosCalculatorLike
}

let calculator: DesmosCalculatorLike | null = null
let isOpen = false
let queue: DesmosAction[] = []
let counter = 0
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

const run = (action: DesmosAction) => {
  if (!calculator) return
  if (action.clear) calculator.setBlank()
  for (const latex of action.expressions) calculator.setExpression({ id: `tutor-${++counter}`, latex })
}

/** Called by the calculator window when it starts and stops. Anything the tutor asked for while it was closed is applied now. */
export function registerCalculator(instance: DesmosCalculatorLike | null) {
  calculator = instance
  if (instance) {
    const waiting = queue
    queue = []
    waiting.forEach(run)
  }
}

/** Puts the tutor's expressions on the calculator, opening it first if it is closed. */
export function applyDesmosAction(action: DesmosAction) {
  if (calculator) run(action)
  else {
    queue.push(action)
    setCalculatorOpen(true)
  }
}

/** What is on the calculator right now (short plain text), so the tutor can work from the student's own graph. */
export function readCalculator(): string[] {
  if (!calculator) return []
  try {
    return calculator
      .getExpressions()
      .filter(e => e.type === 'expression' && typeof e.latex === 'string' && e.latex.trim() && e.latex.length <= MAX_LENGTH)
      .map(e => (e.latex as string).trim())
      .slice(0, 20)
  } catch {
    return []
  }
}

export const resetCalculatorBridge = () => {
  calculator = null
  isOpen = false
  queue = []
  notify()
}

// ---- loading the calculator ---------------------------------------------------------------------------------------

const SCRIPT = 'https://www.desmos.com/api/v1.11/calculator.js'
let loading: Promise<DesmosGlobal> | null = null

/** Loads Desmos's own script once. It can only come from desmos.com, which is why the app allows that address and no other. */
export function loadDesmos(apiKey: string): Promise<DesmosGlobal> {
  const existing = (window as unknown as { Desmos?: DesmosGlobal }).Desmos
  if (existing) return Promise.resolve(existing)
  loading ??= new Promise<DesmosGlobal>((resolve, reject) => {
    const tag = document.createElement('script')
    tag.src = `${SCRIPT}?apiKey=${encodeURIComponent(apiKey)}`
    tag.async = true
    tag.onload = () => {
      const got = (window as unknown as { Desmos?: DesmosGlobal }).Desmos
      if (got) resolve(got)
      else reject(new Error('The calculator did not start.'))
    }
    tag.onerror = () => {
      loading = null
      tag.remove()
      reject(new Error("The calculator couldn't load. It needs an internet connection."))
    }
    document.head.appendChild(tag)
  })
  return loading
}
