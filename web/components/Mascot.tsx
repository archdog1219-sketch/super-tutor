'use client'

import React, { useEffect, useRef, useState } from 'react'
import { usePathname } from 'next/navigation'
import {
  hopsAllowed, mascotEnabled, moodAt, onMascot, pickHopTarget, reduceMood, type MoodState,
} from '@/lib/mascot'
import { paint } from '@/lib/otto'

const SIZE = 56 // on-screen pixels; small on purpose, easy to ignore
const FLOOR = (31.4 / 32) * SIZE // where his feet are inside the picture
const DETAIL = 48

interface Hop {
  el: HTMLElement | null
  from: [number, number]
  start: number
  rest: number
}

/** Otto, in the bottom-right corner. Decorative: hidden from screen readers and never takes clicks. */
export function Mascot() {
  const [enabled, setEnabled] = useState(true)
  useEffect(() => {
    setEnabled(mascotEnabled())
    const refresh = () => setEnabled(mascotEnabled())
    window.addEventListener('supertutor:mascot-setting', refresh)
    return () => window.removeEventListener('supertutor:mascot-setting', refresh)
  }, [])
  return enabled ? <Otto /> : null
}

function Otto() {
  const path = usePathname() ?? ''
  const wrap = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const mood = useRef<MoodState>({ mood: 'idle', until: 0, lastActivity: performance.now() })
  const hop = useRef<Hop | null>(null)
  const pressed = useRef<{ el: HTMLElement; x: number; v: number } | null>(null)
  const next = useRef(performance.now() + 25_000 + Math.random() * 20_000)
  const allowed = useRef(hopsAllowed(path))
  allowed.current = hopsAllowed(path)

  useEffect(() => {
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    const corner = (): [number, number] => [window.innerWidth - SIZE - 12, window.innerHeight - FLOOR]
    const place = (x: number, y: number) => {
      if (wrap.current) wrap.current.style.transform = `translate(${x}px, ${y}px)`
    }
    place(...corner())

    const off = onMascot(event => {
      const now = performance.now()
      if (event === 'done' && mood.current.mood !== 'think') return
      mood.current = reduceMood(mood.current, event, now)
    })

    const release = () => {
      if (pressed.current) pressed.current.el.style.transform = ''
      pressed.current = null
    }
    const startHop = (now: number) => {
      const boxes = Array.from(document.querySelectorAll<HTMLElement>('main button:not([disabled])'))
      const target = pickHopTarget(boxes.map(b => b.getBoundingClientRect()), { width: window.innerWidth, height: window.innerHeight })
      const el = target ? boxes.find(b => b.getBoundingClientRect().left === target.left && b.getBoundingClientRect().top === target.top) ?? null : null
      if (!el) {
        next.current = now + 20_000 + Math.random() * 20_000
        return
      }
      hop.current = { el, from: corner(), start: now, rest: 1800 + Math.random() * 1200 }
    }

    let last = performance.now()
    const tick = () => {
      const now = performance.now(),
        dt = Math.min(0.05, (now - last) / 1000)
      last = now
      const state = moodAt(mood.current, now, mood.current.lastActivity)
      let air = 0,
        squash = 0
      if (!reduced && !hop.current && allowed.current && now > next.current && state === 'idle') startHop(now)
      if ((hop.current && !allowed.current) || (hop.current?.el && !hop.current.el.isConnected)) {
        release()
        hop.current = null
      }
      const h = hop.current
      if (h && h.el) {
        const r = h.el.getBoundingClientRect(),
          to: [number, number] = [r.left + r.width / 2 - SIZE / 2, r.top - FLOOR + 0.4]
        const HOP = 650,
          CROUCH = 200,
          e = now - h.start
        if (e < HOP) {
          const u = e / HOP
          place(h.from[0] + (to[0] - h.from[0]) * u, h.from[1] + (to[1] - h.from[1]) * u - Math.sin(u * Math.PI) * 38)
          air = 1
        } else if (e < HOP + h.rest) {
          if (!pressed.current) pressed.current = { el: h.el, x: 0, v: 150 } // landing thump
          const since = e - HOP,
            ready = Math.max(0, since - (h.rest - CROUCH))
          squash = ready > 0 ? (ready / CROUCH) * 1.2 : since < 160 ? 1 - since / 160 : 0
          place(to[0], to[1] + (ready > 0 ? (ready / CROUCH) * 1.5 : 0))
          if (pressed.current) pressed.current.x += 0 // spring below
        } else if (e < HOP + h.rest + HOP) {
          release()
          const u = (e - HOP - h.rest) / HOP,
            c = corner()
          place(to[0] + (c[0] - to[0]) * u, to[1] + (c[1] - to[1]) * u - Math.sin(u * Math.PI) * 38)
          air = 1
        } else {
          hop.current = null
          next.current = now + 25_000 + Math.random() * 20_000
          place(...corner())
        }
      } else {
        place(...corner())
      }
      const p = pressed.current
      if (p) {
        const target = hop.current ? 1.6 : 0 // his weight keeps the button slightly down
        p.v += (-190 * (p.x - target) - 13 * p.v) * dt
        p.x += p.v * dt
        p.el.style.transform = `translateY(${p.x.toFixed(2)}px)`
      }
      if (canvas.current) paint(canvas.current, reduced ? 0 : now, { state: state === 'sleep' && reduced ? 'idle' : state, air, squash }, DETAIL)
    }
    tick()
    const timer = window.setInterval(tick, reduced ? 400 : 80)
    window.addEventListener('resize', tick)
    return () => {
      off()
      release()
      window.clearInterval(timer)
      window.removeEventListener('resize', tick)
    }
  }, [])

  return (
    <div ref={wrap} aria-hidden="true" data-testid="otto" className="pointer-events-none fixed left-0 top-0 z-40" style={{ width: SIZE, height: SIZE }}>
      <canvas ref={canvas} width={DETAIL} height={DETAIL} style={{ width: SIZE, height: SIZE, imageRendering: 'pixelated', display: 'block' }} />
    </div>
  )
}
