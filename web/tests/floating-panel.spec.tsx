import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { FloatingPanel, clampRect, firstRect, tutorLeft } from '@/features/sat/tools/FloatingPanel'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'

const api = vi.hoisted(() => ({ next: vi.fn(), answer: vi.fn(), resumeGet: vi.fn(), resumeSave: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, ...api } }
})

beforeEach(() => {
  window.localStorage.clear()
  Object.values(api).forEach(fn => fn.mockReset())
  api.resumeSave.mockResolvedValue({ ok: true })
})

it('floats without a backdrop or modal lock, so the app behind it stays usable', () => {
  render(
    <>
      <button type="button">Behind</button>
      <FloatingPanel title="Reference" onClose={() => undefined} storageKey="k">
        <p>Formulas</p>
      </FloatingPanel>
    </>
  )
  const panel = screen.getByTestId('floating-panel')
  expect(panel).toHaveAttribute('role', 'dialog')
  expect(panel).not.toHaveAttribute('aria-modal')
  expect(panel.querySelectorAll('[data-resize]')).toHaveLength(8)   // an edge or corner to grab on every side
  expect(panel.className).not.toMatch(/inset-0/)
  fireEvent.click(screen.getByRole('button', { name: 'Behind' }))
})

it('is dragged by its title bar, stays on screen, and the new place is remembered', () => {
  const { unmount } = render(
    <FloatingPanel title="Reference" onClose={() => undefined} storageKey="drag">
      <p>x</p>
    </FloatingPanel>
  )
  const panel = screen.getByTestId('floating-panel')
  const bar = screen.getByText('Reference').parentElement as HTMLElement
  const startX = parseInt(panel.style.left, 10)
  fireEvent.pointerDown(bar, { clientX: startX + 20, clientY: 80, pointerId: 1 })
  fireEvent.pointerMove(bar, { clientX: startX - 120, clientY: 160, pointerId: 1 })
  fireEvent.pointerUp(bar, { pointerId: 1 })
  expect(parseInt(panel.style.left, 10)).toBe(startX - 140)
  const saved = JSON.parse(window.localStorage.getItem('drag') ?? 'null')
  expect(saved.x).toBe(startX - 140)
  unmount()
  render(
    <FloatingPanel title="Reference" onClose={() => undefined} storageKey="drag">
      <p>x</p>
    </FloatingPanel>
  )
  expect(parseInt(screen.getByTestId('floating-panel').style.left, 10)).toBe(startX - 140)
})

it('never lets the window be lost off the edge of the screen or shrunk to nothing', () => {
  const view = { w: 1000, h: 700 }
  // far right: the title stays on screen; far down: the bottom edge and its resize handles stay on screen
  expect(clampRect({ x: 5000, y: 5000, w: 400, h: 400 }, view)).toMatchObject({ x: 840, y: 300 })
  // far left: the buttons plus a strip of title bar to drag by stay on screen; never over the 52 px top bar
  expect(clampRect({ x: -5000, y: -50, w: 400, h: 400 }, view)).toMatchObject({ x: -160, y: 52 })
  expect(clampRect({ x: 0, y: 0, w: 10, h: 10 }, view)).toMatchObject({ w: 280, h: 200 })
  expect(clampRect({ x: 0, y: 0, w: 9999, h: 9999 }, view)).toMatchObject({ w: 1000, h: 648, y: 52 })
})

it('with the tutor window open, a panel keeps its title bar left of it, so raising the tutor never buries it', () => {
  expect(tutorLeft(1440, true)).toBe(1000)
  expect(tutorLeft(900, true)).toBe(560) // docked narrower below 1024 px
  expect(tutorLeft(600, true)).toBe(600) // a phone: the tutor covers everything, nothing to keep clear of
  expect(tutorLeft(1440, false)).toBe(1440)
  expect(clampRect({ x: 1300, y: 100, w: 400, h: 400 }, { w: 1440, h: 900 }, 1000)).toMatchObject({ x: 840 })
})

it('opens clear of the question toolbar and answer choices: beside the question when there is room, else over its stem column', () => {
  const box = (left: number, top: number, right: number, bottom: number) => ({ left, top, right, bottom, width: right - left })
  const toolbar = box(60, 300, 960, 340)
  const split = box(60, 350, 960, 800)
  const stem = box(60, 350, 510, 800)
  // tutor open at 1440: no room beside, so it sits over the stem column, under the toolbar
  const r = firstRect(1440, 900, { right: 1000, toolbar, split, stem, content: box(28, 60, 992, 900) })
  expect(r.x).toBe(60)
  expect(r.y).toBeGreaterThanOrEqual(toolbar.bottom)
  expect(r.x + r.w).toBeLessThanOrEqual(stem.right) // the choices column stays uncovered
  // a wide window with room to the right of the page column: it opens there
  const wide = firstRect(1920, 1000, { right: 1920, toolbar, split, stem, content: box(28, 60, 1300, 1000) })
  expect(wide.x).toBeGreaterThanOrEqual(1300)
  expect(wide.x + wide.w).toBeLessThanOrEqual(1920)
})

it('a small browser window fits the panel for display but keeps its saved size', () => {
  window.localStorage.setItem('fit', JSON.stringify({ x: 100, y: 80, w: 600, h: 500 }))
  render(
    <FloatingPanel title="Reference" onClose={() => undefined} storageKey="fit">
      <p>x</p>
    </FloatingPanel>
  )
  const panel = screen.getByTestId('floating-panel')
  const [w0, h0] = [window.innerWidth, window.innerHeight]
  act(() => {
    Object.assign(window, { innerWidth: 320, innerHeight: 300 })
    window.dispatchEvent(new Event('resize'))
  })
  expect(panel.style.width).toBe('320px')
  expect(panel.style.height).toBe('248px')
  act(() => {
    Object.assign(window, { innerWidth: w0, innerHeight: h0 })
    window.dispatchEvent(new Event('resize'))
  })
  expect(panel.style.width).toBe('600px')
  expect(panel.style.height).toBe('500px')
  expect(JSON.parse(window.localStorage.getItem('fit') ?? 'null')).toMatchObject({ w: 600, h: 500 })
})

it('the newest panel is on top, and clicking a panel brings it to the front', () => {
  render(
    <FloatingPanel title="Calculator" onClose={() => undefined} storageKey="z1">
      <p>Graph</p>
    </FloatingPanel>
  )
  render(
    <FloatingPanel title="Reference" onClose={() => undefined} storageKey="z2">
      <p>Formulas</p>
    </FloatingPanel>
  )
  const [calc, ref] = screen.getAllByTestId('floating-panel')
  expect(Number(ref.style.zIndex)).toBeGreaterThan(Number(calc.style.zIndex))
  expect(parseInt(ref.style.top, 10)).toBeGreaterThan(parseInt(calc.style.top, 10)) // offset, so the one underneath keeps its title bar in view
  fireEvent.pointerDown(screen.getByText('Graph'))
  expect(Number(calc.style.zIndex)).toBeGreaterThan(Number(ref.style.zIndex))
  expect(Number(calc.style.zIndex)).toBeLessThan(40) // still under Otto and the top bar
})

it('opens beside the tutor window, not over it', () => {
  document.body.dataset.tutor = 'open'
  render(
    <FloatingPanel title="Calculator" onClose={() => undefined} storageKey="beside">
      <p>Graph</p>
    </FloatingPanel>
  )
  const panel = screen.getByTestId('floating-panel')
  expect(parseInt(panel.style.left, 10) + parseInt(panel.style.width, 10)).toBeLessThanOrEqual(window.innerWidth - 440)
  document.body.dataset.tutor = ''
})

it('the reference sheet stays open while you answer and move to the next question', async () => {
  const q = (id: string) => ({ id, skill_id: 'circles', kind: 'mcq', difficulty: 'easy', stem_latex: `Stem ${id}`, section: 'math', choices: [{ label: 'A', text_latex: 'option A' }, { label: 'B', text_latex: 'option B' }] })
  api.resumeGet.mockResolvedValue({ question: null, state: {} })
  api.next.mockResolvedValueOnce(q('one')).mockResolvedValueOnce(q('two'))
  api.answer.mockResolvedValue({ correct: true, correct_answer: 'A', attempt_id: 'x' })
  render(<PracticeSession mode="practice" />)
  await screen.findByText('Stem one')
  fireEvent.click(screen.getByRole('button', { name: 'Reference' }))
  expect(await screen.findByRole('dialog', { name: 'Reference' })).toBeInTheDocument()
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Next question' }))
  expect(await screen.findByText('Stem two')).toBeInTheDocument()
  expect(screen.getByRole('dialog', { name: 'Reference' })).toBeInTheDocument()
})

it('does not crash when the panel is let go in the same moment it is moved', () => {
  const errors: unknown[] = []
  const onError = (e: ErrorEvent) => errors.push(e.error)
  window.addEventListener('error', onError)
  render(
    <FloatingPanel title="Reference" onClose={() => undefined} storageKey="k2">
      <p>Formulas</p>
    </FloatingPanel>
  )
  const bar = screen.getByText('Reference').parentElement as HTMLElement
  // the move and the release arrive together, before React has applied the move
  act(() => {
    fireEvent.pointerDown(bar, { clientX: 700, clientY: 100, pointerId: 1 })
    fireEvent.pointerMove(bar, { clientX: 400, clientY: 300, pointerId: 1 })
    fireEvent.pointerUp(bar, { clientX: 400, clientY: 300, pointerId: 1 })
  })
  window.removeEventListener('error', onError)
  expect(errors).toEqual([])
  expect(screen.getByTestId('floating-panel')).toBeInTheDocument()
})

it('still moves and lets go cleanly when the browser says the pointer is already gone', () => {
  const gone = () => {
    throw new DOMException('No active pointer with the given id is found.', 'NotFoundError')
  }
  render(
    <FloatingPanel title="Reference" onClose={() => undefined} storageKey="k3">
      <p>Formulas</p>
    </FloatingPanel>
  )
  const bar = screen.getByText('Reference').parentElement as HTMLElement
  bar.setPointerCapture = gone
  bar.releasePointerCapture = gone
  const panel = screen.getByTestId('floating-panel')
  const before = panel.style.left
  fireEvent.pointerDown(bar, { clientX: 700, clientY: 100, pointerId: 1 })
  fireEvent.pointerMove(bar, { clientX: 500, clientY: 300, pointerId: 1 })
  fireEvent.pointerUp(bar, { clientX: 500, clientY: 300, pointerId: 1 })
  expect(panel.style.left).not.toBe(before)
})

it('can be pulled bigger from its top-left corner, and "Fill screen" takes the whole window and goes back', () => {
  window.localStorage.setItem('big', JSON.stringify({ x: 300, y: 200, w: 400, h: 300 }))
  render(
    <FloatingPanel title="Calculator" onClose={() => undefined} storageKey="big">
      <p>Graph</p>
    </FloatingPanel>
  )
  const panel = screen.getByTestId('floating-panel')
  const corner = panel.querySelector('[data-resize="nw"]') as HTMLElement
  fireEvent.pointerDown(corner, { clientX: 300, clientY: 200, pointerId: 1 })
  fireEvent.pointerMove(corner, { clientX: 250, clientY: 150, pointerId: 1 })
  fireEvent.pointerUp(corner, { pointerId: 1 })
  expect(panel.style.left).toBe('250px')
  expect(panel.style.width).toBe('450px')
  expect(panel.style.height).toBe('350px')

  fireEvent.click(screen.getByRole('button', { name: 'Fill screen with calculator' }))
  expect(panel.style.left).toBe('0px')
  expect(panel.style.width).toBe(`${window.innerWidth}px`)
  fireEvent.click(screen.getByRole('button', { name: 'Shrink calculator' }))
  expect(panel.style.width).toBe('450px')
})
