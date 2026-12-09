import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

// React's act() only works when the test run says it is a test environment.
Object.defineProperty(globalThis, 'IS_REACT_ACT_ENVIRONMENT', { configurable: true, writable: true, value: true })

// jsdom lacks these browser features; components only need them to exist.
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
Object.defineProperty(window, 'matchMedia', {
  configurable: true,
  value: (media: string) => ({ matches: false, media, onchange: null, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent: () => false }),
})
HTMLCanvasElement.prototype.getContext = (() => null) as typeof HTMLCanvasElement.prototype.getContext

// Newer Node versions ship a half-working localStorage, so every run gets plain in-memory storage instead.
const memoryStorage = (): Storage => {
  const items = new Map<string, string>()
  return {
    get length() { return items.size },
    clear: () => items.clear(),
    getItem: key => items.get(key) ?? null,
    key: index => [...items.keys()][index] ?? null,
    removeItem: key => void items.delete(key),
    setItem: (key, value) => void items.set(key, String(value)),
  }
}
for (const name of ['localStorage', 'sessionStorage'] as const) Object.defineProperty(globalThis, name, { configurable: true, value: memoryStorage() })

// A React "not wrapped in act" warning means a test is racing the page, so it fails the test.
beforeEach(() => {
  const log = console.error
  vi.spyOn(console, 'error').mockImplementation((...args: unknown[]) => {
    const text = args.map(String).join(' ')
    if (/not wrapped in act|environment is not configured to support act/i.test(text)) throw new Error(`React act warning: ${text}`)
    log(...args)
  })
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  sessionStorage.clear()
  vi.restoreAllMocks()
})
