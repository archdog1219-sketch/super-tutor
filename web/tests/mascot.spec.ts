import { beforeEach, expect, it, vi } from 'vitest'
import {
  MOOD_MS, SLEEP_AFTER_MS, STORAGE_KEY, hopsAllowed, mascotEnabled, moodAt, pickHopTarget, reduceMood, setMascotEnabled,
  type MoodState,
} from '@/lib/mascot'

const idle: MoodState = { mood: 'idle', until: 0, lastActivity: 0 }

beforeEach(() => localStorage.clear())

it('celebrates a right answer and droops on a wrong one, for a short while', () => {
  const happy = reduceMood(idle, 'correct', 1000)
  expect(happy).toMatchObject({ mood: 'happy', until: 1000 + MOOD_MS.happy })
  const sad = reduceMood(idle, 'wrong', 1000)
  expect(sad).toMatchObject({ mood: 'sad', until: 1000 + MOOD_MS.sad })
  expect(moodAt(happy, 1000 + MOOD_MS.happy - 1, happy.lastActivity)).toBe('happy')
  expect(moodAt(happy, 1000 + MOOD_MS.happy + 1, happy.lastActivity)).toBe('idle')
})

it('thinks while the tutor works and stops when it is done', () => {
  const thinking = reduceMood(idle, 'thinking', 5000)
  expect(moodAt(thinking, 5000 + 60_000, thinking.lastActivity)).toBe('think')
  const done = reduceMood(thinking, 'done', 9000)
  expect(moodAt(done, 9001, done.lastActivity)).toBe('idle')
})

it('a new answer replaces whatever he was doing', () => {
  const thinking = reduceMood(idle, 'thinking', 0)
  expect(reduceMood(thinking, 'wrong', 10).mood).toBe('sad')
  expect(reduceMood(reduceMood(idle, 'wrong', 0), 'correct', 10).mood).toBe('happy')
})

it('naps after a long quiet spell and wakes on any event', () => {
  expect(moodAt(idle, SLEEP_AFTER_MS - 1, 0)).toBe('idle')
  expect(moodAt(idle, SLEEP_AFTER_MS + 1, 0)).toBe('sleep')
  const woke = reduceMood(idle, 'correct', SLEEP_AFTER_MS + 5)
  expect(moodAt(woke, SLEEP_AFTER_MS + 6, woke.lastActivity)).toBe('happy')
})

const rect = (left: number, top: number, width = 120, height = 36) => ({ left, top, width, height, right: left + width, bottom: top + height })

it('only hops onto buttons that are on screen, big enough and not in the top bar', () => {
  const view = { width: 1200, height: 800 }
  const rects = [rect(100, 10), rect(100, 300, 20, 10), rect(-200, 300), rect(100, 900), rect(300, 300), rect(600, 400)]
  const picked = pickHopTarget(rects, view, () => 0)
  expect(picked).toEqual(rects[4])
  expect(pickHopTarget(rects, view, () => 0.99)).toEqual(rects[5])
  expect(pickHopTarget([rect(100, 10), rect(5, 5, 10, 10)], view, () => 0.5)).toBeNull()
  expect(pickHopTarget([], view, () => 0.5)).toBeNull()
})

it('never hops while a question is on screen', () => {
  expect(hopsAllowed('/practice/')).toBe(false)
  expect(hopsAllowed('/practice')).toBe(false)
  for (const path of ['/settings/', '/plan/', '/bank/', '/setup/']) expect(hopsAllowed(path)).toBe(true)
})

it('is on by default and remembers being turned off', () => {
  expect(mascotEnabled()).toBe(true)
  setMascotEnabled(false)
  expect(localStorage.getItem(STORAGE_KEY)).toBe('off')
  expect(mascotEnabled()).toBe(false)
  setMascotEnabled(true)
  expect(mascotEnabled()).toBe(true)
})

it('still works when storage is unavailable', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  expect(mascotEnabled()).toBe(true)
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  expect(() => setMascotEnabled(false)).not.toThrow()
})

import { PLAY_AFTER_MS, PLAY_MS, POKE_MS } from '@/lib/mascot'

it('reacts to being poked, briefly', () => {
  const poked = reduceMood(idle, 'poke', 2000)
  expect(poked).toMatchObject({ mood: 'poke', until: 2000 + POKE_MS })
  expect(moodAt(poked, 2000 + POKE_MS - 1, poked.lastActivity)).toBe('poke')
  expect(moodAt(poked, 2000 + POKE_MS + 1, poked.lastActivity)).toBe('idle')
})

it('a poke does not cancel the tutor-thinking pose', () => {
  const thinking = reduceMood(idle, 'thinking', 0)
  expect(reduceMood(thinking, 'poke', 10).mood).toBe('think')
})

it('plays with a paddle and ball for a few seconds after a long quiet spell, then naps', () => {
  expect(moodAt(idle, PLAY_AFTER_MS - 1, 0)).toBe('idle')
  expect(moodAt(idle, PLAY_AFTER_MS + 1, 0)).toBe('play')
  expect(moodAt(idle, PLAY_AFTER_MS + PLAY_MS - 1, 0)).toBe('play')
  expect(moodAt(idle, PLAY_AFTER_MS + PLAY_MS + 1, 0)).toBe('idle')
  expect(moodAt(idle, SLEEP_AFTER_MS + 1, 0)).toBe('sleep')
  expect(PLAY_AFTER_MS + PLAY_MS).toBeLessThan(SLEEP_AFTER_MS)
})

import { COLLIDABLE_SELECTOR } from '@/lib/mascot'

it('he can collide with any button or link in the page, not just a few', () => {
  document.body.innerHTML = '<header><a href="/plan">Plan</a></header><main><button>Plain</button><button data-bouncy>Marked</button><button disabled>Off</button><a>No href</a></main>'
  const found = Array.from(document.querySelectorAll(COLLIDABLE_SELECTOR)).map(e => e.textContent)
  expect(found).toEqual(expect.arrayContaining(['Plan', 'Plain', 'Marked']))
  expect(found).not.toContain('Off')
  expect(found).not.toContain('No href')
})
