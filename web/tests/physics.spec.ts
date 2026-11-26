import { expect, it } from 'vitest'
import {
  GRAVITY, MAX_SPEED, createRagdoll, drag, grab, isSettled, release, stepRagdoll, type Rect, type World,
} from '@/lib/physics'

const world = (rects: Rect[] = []): World => ({ width: 1000, height: 700, rects })
const run = (r: ReturnType<typeof createRagdoll>, w: World, seconds: number, dt = 1 / 60) => {
  const hits: { id?: string; strength: number }[] = []
  for (let i = 0; i < seconds / dt; i++) hits.push(...stepRagdoll(r, dt, w))
  return hits
}
const base = (r: ReturnType<typeof createRagdoll>) => r.pts[r.base]

it('falls under gravity, lands on the floor and settles', () => {
  const r = createRagdoll(500, 100)
  run(r, world(), 0.5)
  expect(base(r).y).toBeGreaterThan(150)
  run(r, world(), 5)
  expect(isSettled(r)).toBe(true)
  expect(Math.max(...r.pts.map(p => p.y))).toBeLessThanOrEqual(700 + 0.5)
})

it('bounces, losing energy each time, and never rebounds higher than it fell', () => {
  const r = createRagdoll(500, 300)
  let lowest = 0, apexAfter = Infinity, falling = true, bounced = false
  for (let i = 0; i < 240; i++) {
    stepRagdoll(r, 1 / 60, world())
    const y = base(r).y
    if (falling && y > lowest) lowest = y
    else if (falling && y < lowest - 2) {
      falling = false
      bounced = true
    }
    if (!falling) apexAfter = Math.min(apexAfter, y)
  }
  expect(bounced).toBe(true)
  expect(apexAfter).toBeGreaterThan(300 - 5)       // never back above where he was dropped
})

it('always stays inside the window, however hard he is thrown', () => {
  for (const [vx, vy] of [[3000, -2000], [-2500, 1800], [0, -4000], [4000, 4000]]) {
    const r = createRagdoll(500, 400)
    grab(r, 500, 400)
    drag(r, 500 + vx / 60, 400 + vy / 60, 1 / 60)
    release(r)
    run(r, world(), 6)
    for (const p of r.pts) {
      expect(p.x).toBeGreaterThanOrEqual(-0.5)
      expect(p.x).toBeLessThanOrEqual(1000.5)
      expect(p.y).toBeGreaterThanOrEqual(-0.5)
      expect(p.y).toBeLessThanOrEqual(700.5)
    }
  }
})

it('a throw is capped so nothing gets frantic', () => {
  const r = createRagdoll(500, 400)
  grab(r, 500, 400)
  drag(r, 500 + 90000, 400, 1 / 60)
  release(r)
  const speed = Math.hypot(base(r).x - base(r).px, base(r).y - base(r).py) * 60
  expect(speed).toBeLessThanOrEqual(MAX_SPEED + 1)
})

it('bounces off a bouncy button from the side and reports the hit', () => {
  const button: Rect = { left: 600, top: 300, right: 760, bottom: 560, bouncy: true, id: 'save' }
  const r = createRagdoll(400, 450)
  grab(r, 400, 450)
  drag(r, 400 + 15, 450, 1 / 60)
  release(r)
  const hits = run(r, world([button]), 1.2)
  expect(hits.some(h => h.id === 'save')).toBe(true)
  expect(Math.max(...r.pts.map(p => p.x))).toBeLessThan(600 + 3)     // never gets inside it
  expect(base(r).x).toBeLessThan(600)
})

it('lands on top of a button and rests there', () => {
  const button: Rect = { left: 400, top: 400, right: 600, bottom: 440, bouncy: true, id: 'next' }
  const r = createRagdoll(500, 100)
  run(r, world([button]), 6)
  expect(isSettled(r)).toBe(true)
  expect(r.support).toBeCloseTo(400, 0)
})

it('his arms stay attached: links never stretch far', () => {
  const r = createRagdoll(500, 300)
  grab(r, 500, 300)
  for (let i = 0; i < 60; i++) drag(r, 500 + Math.sin(i / 5) * 300, 300 + Math.cos(i / 4) * 200, 1 / 60)
  release(r)
  run(r, world(), 3)
  for (const [a, b, len] of r.links) {
    const d = Math.hypot(r.pts[a].x - r.pts[b].x, r.pts[a].y - r.pts[b].y)
    expect(d).toBeLessThan(len * 1.25 + 1)
  }
})

it('follows the pointer while held, and throws in the direction he was moved', () => {
  const r = createRagdoll(200, 300)
  grab(r, 200, 300)
  for (let i = 1; i <= 10; i++) drag(r, 200 + i * 20, 300, 1 / 60)           // 1200 px/s to the right
  expect(Math.abs(base(r).x - 400)).toBeLessThan(30)
  release(r)
  run(r, world(), 0.4)
  expect(base(r).x).toBeGreaterThan(450)
  expect(r.held).toBe(false)
})

it('is not settled while moving or while held', () => {
  const r = createRagdoll(500, 100)
  run(r, world(), 0.2)
  expect(isSettled(r)).toBe(false)
  grab(r, 500, 400)
  expect(isSettled(r)).toBe(false)
  expect(GRAVITY).toBeGreaterThan(0)
})
