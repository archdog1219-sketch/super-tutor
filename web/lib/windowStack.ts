'use client'

import { useEffect, useSyncExternalStore } from 'react'

/**
 * Front-to-back order of the windows that float over the page (calculator, reference sheet, the tutor window).
 * The one opened or clicked last is on top. Layers stay between 30 and 39: under the top bar (40) and dialogs (50+). Otto shares the tutor window's layer.
 */
let order: string[] = []
const listeners = new Set<() => void>()
const notify = () => listeners.forEach(l => l())

export const raiseWindow = (id: string) => {
  if (order[order.length - 1] === id) return
  order = [...order.filter(x => x !== id), id]
  notify()
}
const dropWindow = (id: string) => {
  order = order.filter(x => x !== id)
  notify()
}
export const windowZ = (id: string) => 30 + Math.min(9, Math.max(0, order.indexOf(id)))

const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => {
    listeners.delete(l)
  }
}

/** Puts the window on top when it opens and returns its layer; call `raiseWindow(id)` when it is clicked. */
export function useWindowLayer(id: string, open = true): number {
  useEffect(() => {
    if (!open) return
    raiseWindow(id)
    return () => dropWindow(id)
  }, [id, open])
  return useSyncExternalStore(subscribe, () => windowZ(id), () => 30)
}
