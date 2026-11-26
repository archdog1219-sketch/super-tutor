/** The rules for when Otto celebrates, droops, thinks, naps and hops. Pure and testable; the drawing is in lib/otto.ts. */

export type Mood = 'idle' | 'happy' | 'sad' | 'think' | 'sleep' | 'poke' | 'play'
export type MascotEvent = 'correct' | 'wrong' | 'thinking' | 'done' | 'poke'
export interface MoodState {
  mood: Mood
  /** When a short mood (happy, sad) ends; 0 for none. */
  until: number
  lastActivity: number
}

export const MOOD_MS = { happy: 2300, sad: 2800 }
export const POKE_MS = 900
export const PLAY_AFTER_MS = 45_000
export const PLAY_MS = 8_000
export const SLEEP_AFTER_MS = 90_000
export const STORAGE_KEY = 'supertutor.mascot'

export function reduceMood(state: MoodState, event: MascotEvent, now: number): MoodState {
  switch (event) {
    case 'correct':
      return { mood: 'happy', until: now + MOOD_MS.happy, lastActivity: now }
    case 'wrong':
      return { mood: 'sad', until: now + MOOD_MS.sad, lastActivity: now }
    case 'thinking':
      return { mood: 'think', until: 0, lastActivity: now }
    case 'poke':
      // being poked is a reaction, not a task: it never interrupts the tutor-thinking pose
      return state.mood === 'think' ? state : { mood: 'poke', until: now + POKE_MS, lastActivity: now }
    default:
      return { mood: 'idle', until: 0, lastActivity: now }
  }
}

/** The mood to show at `now`: short moods expire, and a long quiet spell becomes a nap. */
export function moodAt(state: MoodState, now: number, lastActivity: number): Mood {
  if (state.mood === 'think') return 'think'
  if ((state.mood === 'happy' || state.mood === 'sad' || state.mood === 'poke') && now < state.until) return state.mood
  const quiet = now - lastActivity
  if (quiet > SLEEP_AFTER_MS) return 'sleep'
  return quiet > PLAY_AFTER_MS && quiet <= PLAY_AFTER_MS + PLAY_MS ? 'play' : 'idle'
}

export interface Box {
  left: number
  top: number
  width: number
  height: number
  right: number
  bottom: number
}

/** A button he may hop onto: fully on screen, big enough to stand on, and below the top bar. */
export function pickHopTarget(boxes: Box[], view: { width: number; height: number }, random: () => number = Math.random): Box | null {
  const ok = boxes.filter(b => b.width >= 60 && b.height >= 24 && b.left >= 0 && b.right <= view.width && b.top >= 70 && b.bottom <= view.height - 40)
  return ok.length ? ok[Math.min(ok.length - 1, Math.floor(random() * ok.length))] : null
}

/** He hops only on menu pages, never while a question is on screen. */
export const hopsAllowed = (pathname: string) => !pathname.startsWith('/practice') && !pathname.startsWith('/study')

export function mascotEnabled(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) !== 'off'
  } catch {
    return true
  }
}

export function setMascotEnabled(on: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, on ? 'on' : 'off')
  } catch {
    /* storage unavailable: the choice lasts until the window closes */
  }
  window.dispatchEvent(new CustomEvent('supertutor:mascot-setting'))
}

const bus = typeof window !== 'undefined' ? new EventTarget() : null
export const emitMascot = (event: MascotEvent) => bus?.dispatchEvent(new CustomEvent('mascot', { detail: event }))
export const onMascot = (handler: (event: MascotEvent) => void) => {
  const listener = (e: Event) => handler((e as CustomEvent<MascotEvent>).detail)
  bus?.addEventListener('mascot', listener)
  return () => bus?.removeEventListener('mascot', listener)
}

/** Everything he can bump into: buttons and links, wherever they are on the page. */
export const COLLIDABLE_SELECTOR = 'button:not([disabled]), a[href], [data-bouncy]'
