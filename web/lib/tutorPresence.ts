'use client'

import { useEffect, useSyncExternalStore } from 'react'

/**
 * Which tutor windows are open, oldest first. The little octopus lives in only one of them at a time: the one opened most recently.
 * Closing that one sends him back to the one before it.
 */
let open: string[] = []
const listeners = new Set<() => void>()
const notify = () => listeners.forEach(l => l())

export const tutorOpened = (id = 'tutor') => {
  open = [...open.filter(x => x !== id), id]
  notify()
}
export const tutorClosed = (id = 'tutor') => {
  open = open.filter(x => x !== id)
  notify()
}
export const resetTutorPresence = () => {
  open = []
  notify()
}
/** The window he is in right now, or null when no tutor window is open. */
export const currentTutorAnchor = (): string | null => open[open.length - 1] ?? null

const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => {
    listeners.delete(l)
  }
}

export const useTutorAnchor = (): string | null => useSyncExternalStore(subscribe, currentTutorAnchor, () => null)
export const useTutorOpen = (): boolean => useTutorAnchor() !== null

/** Call from a tutor window while it is on screen. */
export function useTutorPresence(active: boolean, id: string) {
  useEffect(() => {
    if (!active) return
    tutorOpened(id)
    return () => tutorClosed(id)
  }, [active, id])
}
