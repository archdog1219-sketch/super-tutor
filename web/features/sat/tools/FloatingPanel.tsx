'use client'

import React, { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'

interface Rect {
  x: number
  y: number
  w: number
  h: number
}

const MIN_W = 280
const MIN_H = 200

const read = (key: string): Rect | null => {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(key) ?? 'null')
    return parsed && ['x', 'y', 'w', 'h'].every(k => typeof parsed[k] === 'number') ? parsed : null
  } catch {
    return null
  }
}
const write = (key: string, rect: Rect) => {
  try {
    window.localStorage.setItem(key, JSON.stringify(rect))
  } catch {
    /* storage blocked: it just won't be remembered */
  }
}

/** Pointer capture throws if the pointer has already gone (a trackpad lift, a pen leaving range); dragging works fine without it. */
const safely = (fn: () => void) => {
  try {
    fn()
  } catch {
    /* nothing to release */
  }
}

/** Grab strips on every edge and corner, so the panel can be pulled bigger in any direction. */
const HANDLES: Array<[string, string]> = [
  ['n', 'inset-x-3 top-0 h-1.5 cursor-ns-resize'],
  ['s', 'inset-x-3 bottom-0 h-1.5 cursor-ns-resize'],
  ['w', 'inset-y-3 left-0 w-1.5 cursor-ew-resize'],
  ['e', 'inset-y-3 right-0 w-1.5 cursor-ew-resize'],
  ['nw', 'left-0 top-0 h-3 w-3 cursor-nwse-resize'],
  ['ne', 'right-0 top-0 h-3 w-3 cursor-nesw-resize'],
  ['sw', 'bottom-0 left-0 h-3 w-3 cursor-nesw-resize'],
  ['se', 'bottom-0 right-0 h-4 w-4 cursor-nwse-resize'],
]

/** Keep the panel on screen, with at least its title bar reachable. */
export function clampRect(rect: Rect, viewport: { w: number; h: number }): Rect {
  const w = Math.min(Math.max(rect.w, MIN_W), Math.max(MIN_W, viewport.w))
  const h = Math.min(Math.max(rect.h, MIN_H), Math.max(MIN_H, viewport.h))
  return { w, h, x: Math.min(Math.max(rect.x, 4 - w + 80), viewport.w - 80), y: Math.min(Math.max(rect.y, 0), viewport.h - 40) }
}

/**
 * A window that floats over the page without blocking it: drag it by its title bar, resize it from the corner, and keep working in the app behind it.
 * Its place and size are remembered. It has no backdrop, so clicks outside it go straight through to the app.
 */
export function FloatingPanel({ title, onClose, storageKey, children, bare = false }: { title: string; onClose: () => void; storageKey: string; children: ReactNode; /** Fill the whole window with the content (a calculator) instead of padding and scrolling it. */ bare?: boolean }) {
  const [rect, setRect] = useState<Rect>(() => {
    const vw = typeof window === 'undefined' ? 1200 : window.innerWidth
    const vh = typeof window === 'undefined' ? 800 : window.innerHeight
    const saved = typeof window === 'undefined' ? null : read(storageKey)
    return clampRect(saved ?? { w: Math.min(520, vw - 24), h: Math.min(560, vh - 80), x: Math.max(12, vw - 540), y: 64 }, { w: vw, h: vh })
  })
  const drag = useRef<{ dx: number; dy: number } | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const sizing = useRef<{ edges: string; startX: number; startY: number; from: Rect } | null>(null)
  const before = useRef<Rect | null>(null) // the size to go back to after "Fill screen"
  const [filled, setFilled] = useState(false)

  const commit = useCallback(
    (next: Rect) => {
      const fixed = clampRect(next, { w: window.innerWidth, h: window.innerHeight })
      setRect(fixed)
      write(storageKey, fixed)
    },
    [storageKey]
  )

  // A smaller window must not strand the panel off screen.
  useEffect(() => {
    const onResize = () => setRect(prev => clampRect(prev, { w: window.innerWidth, h: window.innerHeight }))
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const startSize = (edges: string) => (e: React.PointerEvent) => {
    e.preventDefault()
    sizing.current = { edges, startX: e.clientX, startY: e.clientY, from: rect }
    setFilled(false)
    safely(() => (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId))
  }
  const moveSize = (e: React.PointerEvent) => {
    const g = sizing.current
    if (!g) return
    const dx = e.clientX - g.startX
    const dy = e.clientY - g.startY
    const vw = window.innerWidth
    const vh = window.innerHeight
    let { x, y, w, h } = g.from
    if (g.edges.includes('e')) w = Math.min(g.from.w + dx, vw - x)
    if (g.edges.includes('s')) h = Math.min(g.from.h + dy, vh - y)
    if (g.edges.includes('w')) {
      const nx = Math.max(0, Math.min(g.from.x + dx, g.from.x + g.from.w - MIN_W))
      w = g.from.w + (g.from.x - nx)
      x = nx
    }
    if (g.edges.includes('n')) {
      const ny = Math.max(0, Math.min(g.from.y + dy, g.from.y + g.from.h - MIN_H))
      h = g.from.h + (g.from.y - ny)
      y = ny
    }
    setRect({ x, y, w: Math.max(w, MIN_W), h: Math.max(h, MIN_H) })
  }
  const endSize = (e: React.PointerEvent) => {
    if (!sizing.current) return
    sizing.current = null
    safely(() => (e.currentTarget as HTMLElement).releasePointerCapture?.(e.pointerId))
    commit(rect)
  }
  /** Take the whole window under the top bar, or go back to the size it was. */
  const toggleFill = () => {
    if (filled && before.current) {
      commit(before.current)
      setFilled(false)
      return
    }
    before.current = rect
    commit({ x: 0, y: 52, w: window.innerWidth, h: window.innerHeight - 52 })
    setFilled(true)
  }

  const startDrag = (e: React.PointerEvent) => {
    if ((e.target as HTMLElement).closest('button')) return
    if (filled) return
    drag.current = { dx: e.clientX - rect.x, dy: e.clientY - rect.y }
    safely(() => (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId))
  }
  const moveDrag = (e: React.PointerEvent) => {
    // Read the grab point now: React runs the update later, and by then letting go may already have cleared it.
    const grab = drag.current
    if (!grab) return
    const { clientX, clientY } = e
    setRect(prev => clampRect({ ...prev, x: clientX - grab.dx, y: clientY - grab.dy }, { w: window.innerWidth, h: window.innerHeight }))
  }
  const endDrag = (e: React.PointerEvent) => {
    if (!drag.current) return
    drag.current = null
    safely(() => (e.currentTarget as HTMLElement).releasePointerCapture?.(e.pointerId))
    commit(rect)
  }
  const nudge = (e: React.KeyboardEvent) => {
    const step = e.shiftKey ? 40 : 12
    const delta: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }
    const d = delta[e.key]
    if (d) {
      e.preventDefault()
      commit({ ...rect, x: rect.x + d[0], y: rect.y + d[1] })
    }
  }

  return (
    <div
      ref={box}
      role="dialog"
      aria-label={title}
      data-testid="floating-panel"
      style={{ left: rect.x, top: rect.y, width: rect.w, height: rect.h, minWidth: MIN_W, minHeight: MIN_H }}
      className="fixed z-40 flex flex-col overflow-hidden rounded-lg border bg-[var(--background,#fff)] shadow-2xl"
    >
      <div
        onPointerDown={startDrag}
        onPointerMove={moveDrag}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        className="flex cursor-move touch-none select-none items-center justify-between gap-2 border-b bg-[var(--card,#f8fafc)] px-3 py-2"
      >
        <h2 className="text-sm font-semibold">{title}</h2>
        <div className="flex items-center gap-2">
        <button type="button" onClick={toggleFill} className="rounded-md border px-2.5 py-0.5 text-xs" aria-label={filled ? `Shrink ${title.toLowerCase()}` : `Fill screen with ${title.toLowerCase()}`}>
          {filled ? 'Shrink' : 'Fill screen'}
        </button>
        <button type="button" onClick={onClose} onKeyDown={nudge} className="rounded-md border px-2.5 py-0.5 text-xs" aria-label={`Close ${title.toLowerCase()}`}>
          Close
        </button>
        </div>
      </div>
      <div className={bare ? 'min-h-0 flex-1 overflow-hidden' : 'min-h-0 flex-1 overflow-auto p-4'}>{children}</div>
      {HANDLES.map(([edges, cls]) => (
        <div key={edges} data-resize={edges} onPointerDown={startSize(edges)} onPointerMove={moveSize} onPointerUp={endSize} onPointerCancel={endSize} className={`absolute z-10 touch-none ${cls}`} />
      ))}
    </div>
  )
}
