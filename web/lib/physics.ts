/** A small rag-doll for Otto: a head, a body point and eight four-piece arms, simulated with Verlet integration.
 *  Gentle on purpose: he bounces with half his energy, can never leave the window, and the throw speed is capped.
 *  Coordinates are CSS pixels in the window. */

export interface P {
  x: number
  y: number
  px: number
  py: number
  r: number
}
export interface Rect {
  left: number
  top: number
  right: number
  bottom: number
  /** Soft things he bounces off. Other rectangles are not collidable at all. */
  bouncy?: boolean
  id?: string
}
export interface World {
  width: number
  height: number
  rects: Rect[]
}
export interface Ragdoll {
  pts: P[]
  links: [number, number, number][]
  head: number
  base: number
  arms: number[][]
  held: boolean
  target: { x: number; y: number } | null
  settledFor: number
  /** y of the surface he last rested on (the floor or the top of a button), for standing back up. */
  support: number | null
  recent: { x: number; y: number; t: number }[]
}

/** How far each arm fans out from straight down his body, outer arm first (radians). */
export const REST_ANGLES = [0.66, 0.42, 0.21, 0.09]
export const GRAVITY = 2200
export const RESTITUTION = 0.5
export const FLOOR_FRICTION = 0.84
export const MAX_SPEED = 1500
const DAMPING = 0.995
const ARM_SEGMENTS = 4
const SEGMENT = 5.5
const NECK = 17

export function createRagdoll(x: number, y: number): Ragdoll {
  const pts: P[] = []
  const add = (px: number, py: number, r: number) => pts.push({ x: px, y: py, px, py, r }) - 1
  const base = add(x, y, 3.5)
  const head = add(x, y - NECK, 9)
  const links: Ragdoll['links'] = [[base, head, NECK]]
  const arms: number[][] = []
  for (let a = 0; a < 8; a++) {
    const side = a < 4 ? -1 : 1, k = a % 4
    const chain: number[] = []
    let prev = base
    for (let s = 0; s < ARM_SEGMENTS; s++) {
      const ang = REST_ANGLES[k], dist = (s + 1) * SEGMENT
      const i = add(x + side * Math.sin(ang) * dist, y + Math.cos(ang) * dist, 1.4)
      chain.push(i)
      prev = i
    }
    arms.push(chain)
  }
  return { pts, links, head, base, arms, held: false, target: null, settledFor: 0, support: null, recent: [] }
}

export function grab(r: Ragdoll, x: number, y: number) {
  r.held = true
  r.target = { x, y }
  r.settledFor = 0
  r.recent = [{ x, y, t: 0 }]
}

export function drag(r: Ragdoll, x: number, y: number, dt: number) {
  const last = r.recent[r.recent.length - 1]
  r.target = { x, y }
  r.recent.push({ x, y, t: (last?.t ?? 0) + dt })
  while (r.recent.length > 6) r.recent.shift()
  const b = r.pts[r.base]
  b.x = x
  b.y = y
}

/** Let go: everything keeps the velocity the pointer had, up to the speed cap. */
export function release(r: Ragdoll) {
  const first = r.recent[0], last = r.recent[r.recent.length - 1]
  let vx = 0, vy = 0
  if (first && last && last.t > first.t) {
    vx = (last.x - first.x) / (last.t - first.t)
    vy = (last.y - first.y) / (last.t - first.t)
  }
  const speed = Math.hypot(vx, vy)
  if (speed > MAX_SPEED) {
    vx *= MAX_SPEED / speed
    vy *= MAX_SPEED / speed
  }
  r.held = false
  r.target = null
  for (const p of r.pts) {
    p.px = p.x - vx / 60
    p.py = p.y - vy / 60
  }
}

function collide(p: P, rect: Rect, restitution: number, out: { id?: string; strength: number }[]) {
  const L = rect.left - p.r, R = rect.right + p.r, T = rect.top - p.r, B = rect.bottom + p.r
  if (p.x <= L || p.x >= R || p.y <= T || p.y >= B) return null
  const dl = p.x - L, dr = R - p.x, dt = p.y - T, db = B - p.y
  const m = Math.min(dl, dr, dt, db)
  const vx = p.x - p.px, vy = p.y - p.py
  let nx = 0, ny = 0
  if (m === dt) { p.y = T; ny = -1 } else if (m === db) { p.y = B; ny = 1 } else if (m === dl) { p.x = L; nx = -1 } else { p.x = R; nx = 1 }
  const vn = vx * nx + vy * ny
  if (vn < 0) {
    const bounce = Math.min(restitution, 0.9)
    p.px = p.x - (vx - (1 + bounce) * vn * nx)
    p.py = p.y - (vy - (1 + bounce) * vn * ny)
    out.push({ id: rect.id, strength: Math.min(1, -vn * 60 / 900) })
  }
  return ny === -1 ? rect.top : null
}

export function stepRagdoll(r: Ragdoll, dt: number, w: World): { id?: string; strength: number }[] {
  const hits: { id?: string; strength: number }[] = []
  const subs = 4, h = dt / subs
  let supported: number | null = null
  for (let s = 0; s < subs; s++) {
    for (let i = 0; i < r.pts.length; i++) {
      const p = r.pts[i]
      if (i > r.head) continue                                  // the arms are not simulated: they follow his skeleton below
      if (r.held && i === r.base && r.target) continue
      const vx = (p.x - p.px) * DAMPING, vy = (p.y - p.py) * DAMPING
      p.px = p.x
      p.py = p.y
      p.x += vx
      p.y += vy + GRAVITY * h * h
    }
    for (let it = 0; it < 6; it++) {
      for (const [a, b, len] of r.links) {
        const A = r.pts[a], B = r.pts[b]
        const dx = B.x - A.x, dy = B.y - A.y, d = Math.hypot(dx, dy) || 1e-6, diff = (d - len) / d
        const aFixed = r.held && a === r.base, bFixed = r.held && b === r.base
        const wa = aFixed ? 0 : 0.5, wb = bFixed ? 0 : 0.5, tot = wa + wb || 1
        A.x += dx * diff * (wa / tot); A.y += dy * diff * (wa / tot)
        B.x -= dx * diff * (wb / tot); B.y -= dy * diff * (wb / tot)
      }
    }
    for (const p of [r.pts[r.base], r.pts[r.head]]) {
      const core = true
      // the window's edges
      if (p.x < p.r) { const vx = p.x - p.px; p.x = p.r; p.px = p.x + vx * RESTITUTION; if (vx < -2) hits.push({ id: 'wall', strength: Math.min(1, -vx * 60 / 900) }) }
      if (p.x > w.width - p.r) { const vx = p.x - p.px; p.x = w.width - p.r; p.px = p.x + vx * RESTITUTION; if (vx > 2) hits.push({ id: 'wall', strength: Math.min(1, vx * 60 / 900) }) }
      if (p.y < p.r) { const vy = p.y - p.py; p.y = p.r; p.py = p.y + vy * RESTITUTION }
      if (p.y > w.height - p.r) {
        const vy = p.y - p.py, vx = p.x - p.px
        p.y = w.height - p.r
        p.py = p.y + vy * RESTITUTION
        p.px = p.x - vx * FLOOR_FRICTION
        if (vy > 4) hits.push({ id: 'floor', strength: Math.min(1, vy * 60 / 900) })
        if (core) supported = w.height
      }
      if (core) for (const rect of w.rects) {
        if (!rect.bouncy) continue
        const top = collide(p, rect, RESTITUTION, hits)
        if (top !== null) {
          supported = top
          p.px = p.x - (p.x - p.px) * FLOOR_FRICTION
        }
      }
    }
    if (r.held && r.target) {
      const b = r.pts[r.base]
      b.x = r.target.x
      b.y = r.target.y
      b.px = b.x
      b.py = b.y
    }
  }
  followSkeleton(r, w, dt)
  const speed = Math.max(...[r.pts[r.base], r.pts[r.head]].map(p => Math.hypot(p.x - p.px, p.y - p.py))) / dt
  if (!r.held && supported !== null && speed < 38) r.settledFor += dt
  else r.settledFor = 0
  if (supported !== null) r.support = supported
  // never let anything exceed the speed cap
  for (const p of r.pts) {
    const vx = p.x - p.px, vy = p.y - p.py, sp = Math.hypot(vx, vy) / dt
    if (sp > MAX_SPEED) { p.px = p.x - (vx * MAX_SPEED) / sp; p.py = p.y - (vy * MAX_SPEED) / sp }
  }
  return hits
}

/** Resting for long enough on the floor or on a button, and not being held. */
export const isSettled = (r: Ragdoll) => !r.held && r.settledFor > 0.5

const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v))
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a))

/** Bone lengths from the body outward, and how far each joint may bend (radians) from the bone before it. */
export const BONES = [4, 5.5, 5.5, 5.5]
export const JOINT_LIMIT = [0.45, 0.5, 0.55, 0.6]
/** A faint pull back toward the resting pose at each joint, so arms settle instead of dangling. */
const RETURN = [0, 0.05, 0.06, 0.07]
const ARM_GRAVITY = 1500
const ARM_DAMPING = 0.93

/** Arms as jointed bones: each swings with its own inertia, but bones stay a fixed length and joints cannot bend past
 *  their limit, so nothing folds or bends the wrong way. They never push back on his body. */
export function followSkeleton(r: Ragdoll, w: World, dt: number) {
  const B = r.pts[r.base], H = r.pts[r.head]
  const len = Math.hypot(H.x - B.x, H.y - B.y) || 1
  const dx = (B.x - H.x) / len, dy = (B.y - H.y) / len, qx = dy, qy = -dx
  const subs = 2, h = dt / subs
  for (let s = 0; s < subs; s++) {
    r.arms.forEach((chain, a) => {
      const side = a < 4 ? -1 : 1, ang = REST_ANGLES[a % 4], c = Math.cos(ang), sn = Math.sin(ang)
      const rx = dx * c + qx * side * sn, ry = dy * c + qy * side * sn          // resting direction, in the window
      let reach = 0
      chain.forEach((i, idx) => {
        reach += BONES[idx]
        const p = r.pts[i]
        const vx = (p.x - p.px) * ARM_DAMPING, vy = (p.y - p.py) * ARM_DAMPING
        p.px = p.x
        p.py = p.y
        p.x += vx + (B.x + rx * reach - p.x) * RETURN[idx]
        p.y += vy + ARM_GRAVITY * h * h + (B.y + ry * reach - p.y) * RETURN[idx]
      })
      // bones: fixed length, joint angles limited relative to the previous bone (the first relative to his body)
      let px = B.x, py = B.y, ref = Math.atan2(ry, rx)
      chain.forEach((i, idx) => {
        const p = r.pts[i]
        const rel = clamp(wrap(Math.atan2(p.y - py, p.x - px) - ref), -JOINT_LIMIT[idx], JOINT_LIMIT[idx])
        const th = ref + rel
        p.x = clamp(px + Math.cos(th) * BONES[idx], 0, w.width)
        p.y = clamp(py + Math.sin(th) * BONES[idx], 0, w.height)
        px = p.x
        py = p.y
        ref = th
      })
    })
  }
}
