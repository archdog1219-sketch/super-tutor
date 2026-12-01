'use client'

import React, { useEffect, useRef, useState } from 'react'
import { usePathname } from 'next/navigation'
import { COLLIDABLE_SELECTOR, hopsAllowed, mascotEnabled, moodAt, onMascot, pickHopTarget, reduceMood, emitMascot, type MoodState } from '@/lib/mascot'
import { paint, paintRagdoll, type RagPose } from '@/lib/otto'
import { currentTutorAnchor, useTutorOpen } from '@/lib/tutorPresence'
import { createRagdoll, drag, grab, isSettled, release, stepRagdoll, type Ragdoll, type Rect } from '@/lib/physics'

const SIZE = 56 // on-screen pixels, small on purpose
const U = SIZE / 32 // pixels per sprite unit
const FLOOR = 31.4 * U // where his feet are inside the picture
const DETAIL = 48
const RAG = 112 // the larger picture used while he is being thrown (64 units wide)
const RAGN = 96
const CROUCH = 180

type Style = 'sit' | 'hang'
interface Target {
  el: HTMLElement
  style: Style
  rest: number
  dx: number
}
interface Tour {
  targets: Target[]
  i: number
  phase: 'crouch' | 'air' | 'rest'
  start: number
  from: [number, number]
  dur: number
}

const smooth = (u: number) => u * u * (3 - 2 * u)
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v))

export function Mascot() {
  const [enabled, setEnabled] = useState(true)
  useEffect(() => {
    setEnabled(mascotEnabled())
    const refresh = () => setEnabled(mascotEnabled())
    window.addEventListener('supertutor:mascot-setting', refresh)
    return () => window.removeEventListener('supertutor:mascot-setting', refresh)
  }, [])
  const tutorOpen = useTutorOpen()
  return enabled && tutorOpen ? <Otto /> : null
}

function Otto() {
  const path = usePathname() ?? ''
  const wrap = useRef<HTMLDivElement>(null)
  const stand = useRef<HTMLCanvasElement>(null)
  const ragWrap = useRef<HTMLDivElement>(null)
  const ragCanvas = useRef<HTMLCanvasElement>(null)
  const allowed = useRef(hopsAllowed(path))
  allowed.current = hopsAllowed(path)

  useEffect(() => {
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const mood: { current: MoodState } = { current: { mood: 'idle', until: 0, lastActivity: performance.now() } }
    const pos: [number, number] = [0, 0]
    let tour: Tour | null = null
    let nextTour = performance.now() + 25_000 + Math.random() * 20_000
    let mode: 'stand' | 'drag' | 'fly' | 'getup' = 'stand'
    let rag: Ragdoll | null = null
    let getupAt = 0
    let celebrated = false
    let cachedRects: (Rect & { el: HTMLElement })[] = []
    let rectsAt = 0
    let lastImpact = -1e9
    let hopUntil = 0
    let lastPaint = 0
    let lastFrame = performance.now()
    let hanging = 0
    const pressed = new Map<HTMLElement, { x: number; v: number; target: number }>()

    // He lives inside the tutor chat, standing on top of its message box. With no chat on screen he is parked out of sight.
    const corner = (): [number, number] => {
      const box = document.querySelector(`[data-tutor-anchor="${currentTutorAnchor()}"]`)?.getBoundingClientRect()
      if (!box || box.width === 0) return [-400, -400]
      return [box.right - SIZE - 16, box.top - FLOOR + 1]
    }
    const place = (x: number, y: number) => {
      pos[0] = x
      pos[1] = y
      if (wrap.current) wrap.current.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`
    }
    place(...corner())

    const off = onMascot(event => {
      const now = performance.now()
      if (event === 'done' && mood.current.mood !== 'think') return
      mood.current = reduceMood(mood.current, event, now)
    })

    // ---- buttons he can stand on, hang from, and bounce off
    const buttons = () => Array.from(document.querySelectorAll<HTMLElement>('main button:not([disabled])'))
    const bouncyRects = (): (Rect & { el: HTMLElement })[] =>
      Array.from(document.querySelectorAll<HTMLElement>(COLLIDABLE_SELECTOR))
        .map((el, i) => ({ el, r: el.getBoundingClientRect(), i }))
        .filter(({ r }) => r.width >= 24 && r.height >= 16 && r.bottom > 0 && r.top < window.innerHeight)
        .map(({ el, r, i }) => ({ left: r.left - 7, top: r.top, right: r.right + 7, bottom: r.bottom, bouncy: true, id: `b${i}`, el })) // a few px of margin: his body is wider than the point that collides
    const spot = (t: Target): [number, number] => {
      const r = t.el.getBoundingClientRect()
      const x = r.left + r.width / 2 - SIZE / 2 + t.dx
      return t.style === 'hang' ? [x, r.bottom - 1.5 * U] : [x, r.top - FLOOR + 0.4]
    }
    const pushButton = (el: HTMLElement, v: number, target: number) => {
      const cur = pressed.get(el)
      pressed.set(el, { x: cur?.x ?? 0, v: (cur?.v ?? 0) + v, target })
    }
    const releaseButtons = () => {
      pressed.forEach((_, el) => (el.style.transform = ''))
      pressed.clear()
    }

    const startTour = (now: number, targets: Target[]) => {
      tour = { targets, i: 0, phase: 'crouch', start: now, from: [pos[0], pos[1]], dur: 0 }
    }
    const planTour = (now: number) => {
      const els = buttons()
      const first = pickHopTarget(els.map(b => b.getBoundingClientRect()), { width: window.innerWidth, height: window.innerHeight })
      const pickEl = first ? els.find(b => { const r = b.getBoundingClientRect(); return r.left === first.left && r.top === first.top }) : null
      if (!pickEl) {
        nextTour = now + 20_000 + Math.random() * 20_000
        return
      }
      const targets: Target[] = [{ el: pickEl, style: Math.random() < 0.38 ? 'hang' : 'sit', rest: 0, dx: (Math.random() - 0.5) * 30 }]
      const others = els.filter(b => b !== pickEl)
      const second = Math.random() < 0.5 && others.length ? pickHopTarget(others.map(b => b.getBoundingClientRect()), { width: window.innerWidth, height: window.innerHeight }) : null
      const secondEl = second ? others.find(b => { const r = b.getBoundingClientRect(); return r.left === second.left && r.top === second.top }) : null
      if (secondEl) targets.push({ el: secondEl, style: Math.random() < 0.38 ? 'hang' : 'sit', rest: 0, dx: (Math.random() - 0.5) * 30 })
      targets.forEach(t => (t.rest = t.style === 'hang' ? 2200 + Math.random() * 1400 : 1500 + Math.random() * 1300))
      startTour(now, targets)
    }
    const airTime = (a: [number, number], b: [number, number]) => clamp(520 + Math.hypot(a[0] - b[0], a[1] - b[1]) * 0.45, 560, 1000)

    /** Advances a hop tour and returns the pose to draw. */
    const stepTour = (now: number): { air: number; squash: number; hang: number } => {
      const tr = tour!
      const tgt = tr.targets[tr.i]
      const to = tgt ? spot(tgt) : corner()
      const e = now - tr.start
      if (tgt && !tgt.el.isConnected) {
        tour = null
        return { air: 0, squash: 0, hang: 0 }
      }
      if (tr.phase === 'crouch') {
        const hangingNow = hanging > 0
        const u = hangingNow ? 1 : clamp(e / CROUCH, 0, 1)
        place(tr.from[0], tr.from[1] + u * 1.5)
        if (e >= (hangingNow ? 0 : CROUCH)) {
          tr.phase = 'air'
          tr.start = now
          tr.dur = airTime(tr.from, to)
          hanging = 0
          pressed.forEach(p => (p.target = 0))
          pressed.forEach(p => (p.v -= 70)) // pushing off: the button pops back up
        }
        return { air: 0, squash: hangingNow ? 0 : u * 1.2, hang: hangingNow ? 1 : 0 }
      }
      if (tr.phase === 'air') {
        const u = clamp(e / tr.dur, 0, 1), dist = Math.hypot(to[0] - tr.from[0], to[1] - tr.from[1])
        const lift = 24 + dist * 0.1
        place(tr.from[0] + (to[0] - tr.from[0]) * smooth(u), tr.from[1] + (to[1] - tr.from[1]) * smooth(u) - lift * 4 * u * (1 - u))
        if (u >= 1) {
          tr.phase = 'rest'
          tr.start = now
          tr.from = to
          if (tgt) {
            pushButton(tgt.el, tgt.style === 'sit' ? 150 : -60, tgt.style === 'sit' ? 1.6 : -1.2) // landing thump, or a tug when he grabs on
            hanging = tgt.style === 'hang' ? 1 : 0
          }
        }
        return { air: 1, squash: 0, hang: 0 }
      }
      // rest
      if (!tgt) {
        tour = null
        place(...corner())
        return { air: 0, squash: 0, hang: 0 }
      }
      place(to[0], to[1])
      if (e >= tgt.rest) {
        tr.i += 1
        tr.phase = 'crouch'
        tr.start = now
        tr.from = to
      }
      return { air: 0, squash: tgt.style === 'sit' && e < 220 ? 1 - e / 220 : 0, hang: tgt.style === 'hang' ? 1 : 0 }
    }

    // ---- click to poke, drag to toss
    let down: { x: number; y: number; moved: boolean; last: number } | null = null
    const onDown = (e: PointerEvent) => {
      if (mode !== 'stand' && mode !== 'getup') return
      down = { x: e.clientX, y: e.clientY, moved: false, last: performance.now() }
      window.addEventListener('pointermove', onMove)
      window.addEventListener('pointerup', onUp)
      window.addEventListener('pointercancel', onUp)
      e.preventDefault()
    }
    const startDrag = (x: number, y: number) => {
      tour = null
      releaseButtons()
      hanging = 0
      const base: [number, number] = [pos[0] + SIZE / 2, pos[1] + 21 * U]
      cachedRects = []
      rag = createRagdoll(base[0], base[1])
      grab(rag, x, y)
      mode = 'drag'
      mood.current = { ...mood.current, lastActivity: performance.now() }
    }
    const onMove = (e: PointerEvent) => {
      if (!down) return
      const now = performance.now()
      if (!down.moved && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6) down.moved = true   // he stays in the chat: no dragging him out
      if (down.moved && rag && mode === 'drag') {
        drag(rag, clamp(e.clientX, 12, window.innerWidth - 12), clamp(e.clientY, 12, window.innerHeight - 12), Math.max(0.004, (now - down.last) / 1000))
        down.last = now
      }
    }
    const onUp = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
      window.removeEventListener('pointercancel', onUp)
      const d = down
      down = null
      if (!d) return
      if (d.moved && rag) {
        release(rag)
        mode = 'fly'
      } else if (!d.moved) {
        emitMascot('poke')
        hopUntil = performance.now() + 350
      }
    }
    const canvasEl = stand.current
    canvasEl?.addEventListener('pointerdown', onDown)

    const bump = (el: HTMLElement | undefined, strength: number) => {
      el?.animate?.([{ transform: 'scale(1)' }, { transform: `scale(${1 - 0.07 * strength})` }, { transform: 'scale(1)' }], { duration: 200, composite: 'add' })
    }

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame)
      if (document.hidden) return
      const dt = Math.min(0.05, (now - lastFrame) / 1000)
      lastFrame = now
      let air = 0, squash = 0, hang = 0, riseNow = 1
      const state = moodAt(mood.current, now, mood.current.lastActivity)

      if (mode === 'drag' || mode === 'fly') {
        if (now - rectsAt > 250 || !cachedRects.length) {
          cachedRects = bouncyRects()
          rectsAt = now
        }
        const rects = cachedRects
        const steps = Math.max(1, Math.min(4, Math.round(dt * 60)))
        for (let s = 0; s < steps && rag; s++) {
          const hits = stepRagdoll(rag, 1 / 60, { width: window.innerWidth, height: window.innerHeight, rects })
          hits.forEach(h => {
            lastImpact = now
            const hitEl = rects.find(r => r.id === h.id)?.el
            if (hitEl) bump(hitEl, h.strength)
          })
        }
        if (mode === 'fly' && rag && isSettled(rag)) {
          const b = rag.pts[rag.base]
          const floorY = rag.support ?? window.innerHeight
          place(clamp(b.x - SIZE / 2, 0, window.innerWidth - SIZE), floorY - FLOOR)
          rag = null
          mode = 'getup'
          getupAt = now
          celebrated = false
        }
      } else if (mode === 'getup') {
        riseNow = clamp((now - getupAt) / 1200, 0, 1)
        if (riseNow >= 1 && !celebrated) {
          celebrated = true
          mood.current = reduceMood(mood.current, 'correct', now) // pleased to be back on his feet
        }
        if (now - getupAt > 3600) {
          mode = 'stand'
          startTour(now, [])
        }
      }

      if (mode === 'stand' || mode === 'getup') {
        if (tour) ({ air, squash, hang } = stepTour(now))
        else if (mode === 'stand') {
          place(...corner())
          if (!reduced && allowed.current && now > nextTour && state === 'idle') planTour(now)
        }
        if (tour && !allowed.current) {
          releaseButtons()
          tour = null
          hanging = 0
        }
      }

      pressed.forEach((p, el) => {
        p.v += (-190 * (p.x - p.target) - 13 * p.v) * dt
        p.x += p.v * dt
        el.style.transform = Math.abs(p.x) < 0.02 && Math.abs(p.v) < 0.5 && !tour ? '' : `translateY(${p.x.toFixed(2)}px)`
      })
      if (!tour && pressed.size && mode === 'stand') releaseButtons()

      if (!tour && mode === 'stand' && now > nextTour) nextTour = now + 25_000 + Math.random() * 20_000

      const moving = !!tour || mode !== 'stand' || now < hopUntil
      // when the pointer moves, apply it right away instead of waiting for the next event batch
      if (mode === 'drag' || mode === 'fly' || now - lastPaint > (moving ? 33 : 90)) {
        lastPaint = now
        const showRag = (mode === 'drag' || mode === 'fly') && rag
        if (stand.current) stand.current.style.opacity = showRag ? '0' : '1'
        if (ragWrap.current) ragWrap.current.style.display = showRag ? 'block' : 'none'
        if (showRag && rag && ragCanvas.current && ragWrap.current) {
          const b = rag.pts[rag.base], h = rag.pts[rag.head]
          const cx = (b.x + h.x) / 2, cy = (b.y + h.y) / 2, left = cx - RAG / 2, top = cy - RAG / 2
          ragWrap.current.style.transform = `translate3d(${left.toFixed(1)}px, ${top.toFixed(1)}px, 0)`
          const conv = (p: { x: number; y: number }): [number, number] => [(p.x - left) / U, (p.y - top) / U]
          const pose: RagPose = {
            base: conv(b), head: conv(h), impact: now - lastImpact < 180, held: mode === 'drag',
            arms: rag.arms.map(chain => chain.map(i => conv(rag!.pts[i]))),
          }
          paintRagdoll(ragCanvas.current, now, pose, RAGN)
        } else if (stand.current) {
          const hop = now < hopUntil
          paint(stand.current, reduced ? 0 : now, { state: state === 'sleep' && reduced ? 'idle' : state, air, squash, hang, rise: mode === 'getup' ? riseNow : 1 }, DETAIL, hop ? hopUntil : 0)
        }
      }
    }
    let raf = requestAnimationFrame(frame)
    const onResize = () => {
      if (!tour && mode === 'stand') place(...corner())
    }
    window.addEventListener('resize', onResize)
    return () => {
      cancelAnimationFrame(raf)
      off()
      releaseButtons()
      canvasEl?.removeEventListener('pointerdown', onDown)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
      window.removeEventListener('pointercancel', onUp)
      window.removeEventListener('resize', onResize)
    }
  }, [])

  return (
    <>
      <div ref={wrap} data-testid="otto" aria-hidden="true" className="pointer-events-none fixed left-0 top-0 z-40" style={{ width: SIZE, height: SIZE, willChange: 'transform' }}>
        <canvas
          ref={stand}
          width={DETAIL}
          height={DETAIL}
          className="pointer-events-auto"
          style={{ width: SIZE, height: SIZE, imageRendering: 'pixelated', display: 'block', cursor: 'pointer', touchAction: 'none' }}
        />
      </div>
      <div ref={ragWrap} aria-hidden="true" className="pointer-events-none fixed left-0 top-0 z-40" style={{ width: RAG, height: RAG, display: 'none', willChange: 'transform' }}>
        <canvas ref={ragCanvas} width={RAGN} height={RAGN} style={{ width: RAG, height: RAG, imageRendering: 'pixelated', display: 'block' }} />
      </div>
    </>
  )
}
