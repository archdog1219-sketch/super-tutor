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

import { BONES, JOINT_LIMIT, REST_ANGLES } from '@/lib/physics'

it('arms swing with the body when it is turned over', () => {
  const r = createRagdoll(500, 300)
  grab(r, 500, 300)
  const b = r.pts[r.base], h = r.pts[r.head]
  h.x = 500; h.y = 300 + 17; h.px = h.x; h.py = h.y                 // head below the body: upside down
  for (let i = 0; i < 40; i++) drag(r, 500, 300, 1 / 60)
  for (let i = 0; i < 40; i++) stepRagdoll(r, 1 / 60, { width: 1000, height: 2000, rects: [] })
  const tips = r.arms.map(c => r.pts[c[c.length - 1]].y)
  expect(Math.min(...tips)).toBeLessThan(b.y)                       // arms point up, away from his head
})

const tumble = () => {
  const tall: World = { width: 40000, height: 20000, rects: [] }
  const r = createRagdoll(20000, 10000)
  grab(r, 20000, 10000)
  for (let i = 0; i < 90; i++) {
    drag(r, 20000 + Math.sin(i / 4) * 350, 10000 + Math.cos(i / 3) * 220, 1 / 60)
    stepRagdoll(r, 1 / 60, tall)
  }
  release(r)
  return { r, tall }
}

it('arm bones keep their length and no joint ever bends past its limit', () => {
  const { r, tall } = tumble()
  for (let n = 0; n < 90; n++) {
    stepRagdoll(r, 1 / 60, tall)
    r.arms.forEach(chain => {
      let prev = r.pts[r.base], prevAng: number | null = null
      chain.forEach((i, idx) => {
        const p = r.pts[i]
        expect(Math.hypot(p.x - prev.x, p.y - prev.y)).toBeCloseTo(BONES[idx], 4)
        const ang = Math.atan2(p.y - prev.y, p.x - prev.x)
        if (prevAng !== null) {
          const bend = Math.abs(Math.atan2(Math.sin(ang - prevAng), Math.cos(ang - prevAng)))
          expect(bend).toBeLessThanOrEqual(JOINT_LIMIT[idx] + 1e-6)
        }
        prev = p
        prevAng = ang
      })
    })
  }
})

it('arms have motion of their own: they trail the body when it moves, then settle back', () => {
  const { r, tall } = tumble()
  const off = () => {
    const b = r.pts[r.base], h = r.pts[r.head], len = Math.hypot(h.x - b.x, h.y - b.y) || 1
    const dx = (b.x - h.x) / len, dy = (b.y - h.y) / len, qx = dy, qy = -dx
    let total = 0
    r.arms.forEach((chain, a) => {
      const side = a < 4 ? -1 : 1, ang = REST_ANGLES[a % 4]
      const tip = r.pts[chain[3]], reach = BONES.reduce((x, y) => x + y, 0)
      total += Math.hypot(tip.x - (b.x + (dx * Math.cos(ang) + qx * side * Math.sin(ang)) * reach), tip.y - (b.y + (dy * Math.cos(ang) + qy * side * Math.sin(ang)) * reach))
    })
    return total / 8
  }
  let moving = 0
  for (let n = 0; n < 20; n++) { stepRagdoll(r, 1 / 60, tall); moving = Math.max(moving, off()) }
  expect(moving).toBeGreaterThan(0.5)                     // they swing, not welded on
  expect(moving).toBeLessThan(30)                         // but bounded by the joint limits
  // hold him still and the arms settle back toward their resting fan
  const here = r.pts[r.base]
  grab(r, here.x, here.y)
  for (let n = 0; n < 240; n++) { drag(r, here.x, here.y, 1 / 60); stepRagdoll(r, 1 / 60, tall) }
  expect(off()).toBeLessThan(8)
})
