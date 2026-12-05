'use client'

import React, { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { raiseWindow, useWindowLayer } from '@/lib/windowStack'
import { useTutorState } from '@/lib/tutorStore'

interface Rect {
  x: number
  y: number
  w: number
  h: number
}

const MIN_W = 280
const MIN_H = 200
const TOP = 52 // the top bar's height: panels stay below it
const KEEP_LEFT = 240 // pushed off the left edge, the buttons and a strip of grabbable title bar stay on screen
const KEEP_RIGHT = 160 // pushed off the right edge, the title stays on screen
const TUTOR_W = 440
const TUTOR_NARROW_W = 340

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

/**
 * Where the panel is drawn in this window: below the top bar, its title bar reachable for dragging, its bottom edge
 * (and the resize handles there) on screen. Used for display only, so a small window never overwrites the saved size.
 */
export function clampRect(rect: Rect, viewport: { w: number; h: number }, right = viewport.w): Rect {
  const w = Math.min(Math.max(rect.w, MIN_W), Math.max(MIN_W, viewport.w))
  const h = Math.min(Math.max(rect.h, MIN_H), Math.max(MIN_H, viewport.h - TOP))
  const x = Math.min(Math.max(rect.x, KEEP_LEFT - w), right - KEEP_RIGHT)
  const y = Math.max(TOP, Math.min(rect.y, viewport.h - h))
  return { w, h, x, y }
}

/** Where the tutor window starts when it is open (it docks at 440 px, 340 px below 1024 px, full width on a phone); the page's right edge otherwise. Keep in step with globals.css. */
export const tutorLeft = (vw: number, open: boolean) => (!open || vw < 768 ? vw : vw - (vw >= 1024 ? TUTOR_W : TUTOR_NARROW_W))

const viewport = () => ({ w: window.innerWidth, h: window.innerHeight })

/**
 * Where a panel first opens: never over the question's toolbar or its answer choices. In free space beside the question
 * when the window has it, otherwise over the question's left (stem) column just under its toolbar, as the real test does;
 * never under the tutor window. Each further panel steps down a little so both title bars show.
 */
type Box = Pick<DOMRect, 'left' | 'right' | 'top' | 'bottom' | 'width'>
export function firstRect(vw: number, vh: number, place?: { right: number; toolbar?: Box; split?: Box; stem?: Box; content?: Box; open?: number }): Rect {
  const step = 40 * (place?.open ?? 0)
  const right = place?.right ?? vw
  const h = Math.min(560, vh - 80)
  const { toolbar, split, stem, content } = place ?? {}
  if (toolbar && split) {
    const used = Math.max(split.right, content?.right ?? 0) // the page column, with the Hint window beside the question
    const gutter = right - used - 12
    if (gutter >= MIN_W) return { w: Math.min(520, gutter), h, x: used + step, y: Math.max(TOP + 12, toolbar.top) + step }
    const column = stem && stem.width < split.width - 24 ? stem.width : split.width
    const w = Math.max(MIN_W, Math.min(520, column, right - split.left - 12))
    const y = Math.max(TOP + 12, toolbar.bottom + 8) + step
    return { w, h: Math.max(MIN_H, Math.min(h, vh - y - 12)), x: Math.max(12, split.left) + step, y }
  }
  const w = Math.min(520, vw - 24)
  return { w, h, x: Math.max(12, right - w - 20 - step), y: 64 + step }
}

/** Measures the page for `firstRect`: the question card on screen (if any), the tutor window, and other open panels. */
const firstRectHere = (): Rect => {
  const rect = (sel: string) => document.querySelector(sel)?.getBoundingClientRect()
  const split = rect('[data-testid="split"]')
  return firstRect(window.innerWidth, window.innerHeight, {
    right: tutorLeft(window.innerWidth, document.body.dataset.tutor === 'open'),
    toolbar: rect('[role="toolbar"][aria-label="Test tools"]'),
    split,
    stem: rect('[data-testid="split"] > :first-child'),
    content: rect('main > div'),
    open: document.querySelectorAll('[data-testid="floating-panel"]').length,
  })
}

/**
 * A window that floats over the page without blocking it: drag it by its title bar, resize it from the corner, and keep working in the app behind it.
 * Its place and size are remembered. It has no backdrop, so clicks outside it go straight through to the app.
 */
export function FloatingPanel({ title, onClose, storageKey, children, bare = false }: { title: string; onClose: () => void; storageKey: string; children: ReactNode; /** Fill the whole window with the content (a calculator) instead of padding and scrolling it. */ bare?: boolean }) {
  const [vp, setVp] = useState(() => (typeof window === 'undefined' ? { w: 1200, h: 800 } : viewport()))
  // `rect` is what the student chose and what is saved; `shown` is that, fitted into the current window.
  const [rect, setRect] = useState<Rect>(() => (typeof window === 'undefined' ? firstRect(1200, 800) : read(storageKey) ?? firstRectHere()))
  // Its title bar always stays left of the tutor window, so raising the tutor can't bury it.
  const tutorOpen = useTutorState().open
  const shown = clampRect(rect, vp, tutorLeft(vp.w, tutorOpen))
  const z = useWindowLayer(storageKey)
  const drag = useRef<{ dx: number; dy: number } | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const sizing = useRef<{ edges: string; startX: number; startY: number; from: Rect } | null>(null)
  const before = useRef<Rect | null>(null) // the size to go back to after "Fill screen"
  const [filled, setFilled] = useState(false)

  const commit = useCallback(
    (next: Rect) => {
      setRect(next)
      write(storageKey, next)
    },
    [storageKey]
  )
  /** Move to (x, y) as far as the window allows, keeping the saved size. */
  const moved = (prev: Rect, x: number, y: number): Rect => {
    const fit = clampRect({ ...prev, x, y }, viewport())
    return { ...prev, x: fit.x, y: fit.y }
  }

  // A smaller window must not strand the panel off screen; it is fitted when drawn, and the saved size is kept.
  useEffect(() => {
    const onResize = () => setVp(viewport())
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const startSize = (edges: string) => (e: React.PointerEvent) => {
    e.preventDefault()
    sizing.current = { edges, startX: e.clientX, startY: e.clientY, from: shown }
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
      const ny = Math.max(TOP, Math.min(g.from.y + dy, g.from.y + g.from.h - MIN_H))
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
    commit({ x: 0, y: TOP, w: window.innerWidth, h: window.innerHeight - TOP })
    setFilled(true)
  }

  const startDrag = (e: React.PointerEvent) => {
    if ((e.target as HTMLElement).closest('button')) return
    if (filled) return
    drag.current = { dx: e.clientX - shown.x, dy: e.clientY - shown.y }
    safely(() => (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId))
  }
  const moveDrag = (e: React.PointerEvent) => {
    // Read the grab point now: React runs the update later, and by then letting go may already have cleared it.
    const grab = drag.current
    if (!grab) return
    const { clientX, clientY } = e
    setRect(prev => moved(prev, clientX - grab.dx, clientY - grab.dy))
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
      commit(moved(rect, shown.x + d[0], shown.y + d[1]))
    }
  }

  return (
    <div
      ref={box}
      role="dialog"
      aria-label={title}
      data-testid="floating-panel"
      onPointerDownCapture={() => raiseWindow(storageKey)}
      style={{ left: shown.x, top: shown.y, width: shown.w, height: shown.h, minWidth: MIN_W, minHeight: MIN_H, zIndex: z, margin: 0 }}
      className="fixed flex flex-col overflow-hidden rounded-lg border bg-[var(--background,#fff)] shadow-2xl"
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
