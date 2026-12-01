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

/** Keep the panel on screen, with at least its title bar reachable. */
export function clampRect(rect: Rect, viewport: { w: number; h: number }): Rect {
  const w = Math.min(Math.max(rect.w, MIN_W), Math.max(MIN_W, viewport.w - 8))
  const h = Math.min(Math.max(rect.h, MIN_H), Math.max(MIN_H, viewport.h - 8))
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

  const commit = useCallback(
    (next: Rect) => {
      const fixed = clampRect(next, { w: window.innerWidth, h: window.innerHeight })
      setRect(fixed)
      write(storageKey, fixed)
    },
    [storageKey]
  )

  // Resizing from the corner changes the box's own size: read it back and remember it.
  useEffect(() => {
    const el = box.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const watcher = new ResizeObserver(() => {
      const w = Math.round(el.offsetWidth)
      const h = Math.round(el.offsetHeight)
      setRect(prev => {
        if (Math.abs(prev.w - w) < 2 && Math.abs(prev.h - h) < 2) return prev
        const next = { ...prev, w, h }
        write(storageKey, next)
        return next
      })
    })
    watcher.observe(el)
    return () => watcher.disconnect()
  }, [storageKey])

  // A smaller window must not strand the panel off screen.
  useEffect(() => {
    const onResize = () => setRect(prev => clampRect(prev, { w: window.innerWidth, h: window.innerHeight }))
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const startDrag = (e: React.PointerEvent) => {
    if ((e.target as HTMLElement).closest('button')) return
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
      style={{ left: rect.x, top: rect.y, width: rect.w, height: rect.h, minWidth: MIN_W, minHeight: MIN_H, resize: 'both' }}
      className="fixed z-40 flex flex-col overflow-auto rounded-lg border bg-[var(--background,#fff)] shadow-2xl"
    >
      <div
        onPointerDown={startDrag}
        onPointerMove={moveDrag}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        className="flex cursor-move touch-none select-none items-center justify-between gap-2 border-b bg-[var(--card,#f8fafc)] px-3 py-2"
      >
        <h2 className="text-sm font-semibold">{title}</h2>
        <button type="button" onClick={onClose} onKeyDown={nudge} className="rounded-md border px-2.5 py-0.5 text-xs" aria-label={`Close ${title.toLowerCase()}`}>
          Close
        </button>
      </div>
      <div className={bare ? 'min-h-0 flex-1 overflow-hidden' : 'min-h-0 flex-1 overflow-auto p-4'}>{children}</div>
    </div>
  )
}
