'use client'

import { useEffect, useSyncExternalStore } from 'react'

/** How many tutor chats are open right now. The little octopus only shows up while at least one is. */
let open = 0
const listeners = new Set<() => void>()
const notify = () => listeners.forEach(l => l())

export const tutorOpened = () => {
  open += 1
  notify()
}
export const tutorClosed = () => {
  open = Math.max(0, open - 1)
  notify()
}
export const resetTutorPresence = () => {
  open = 0
  notify()
}

const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => {
    listeners.delete(l)
  }
}

export const useTutorOpen = (): boolean => useSyncExternalStore(subscribe, () => open > 0, () => false)

/** Call from a chat while it is on screen. */
export function useTutorPresence(active: boolean) {
  useEffect(() => {
    if (!active) return
    tutorOpened()
    return tutorClosed
  }, [active])
}
