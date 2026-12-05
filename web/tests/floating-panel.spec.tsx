import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { FloatingPanel, clampRect } from '@/features/sat/tools/FloatingPanel'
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
  expect(clampRect({ x: 5000, y: 5000, w: 400, h: 400 }, view)).toMatchObject({ x: 920, y: 660 })
  expect(clampRect({ x: -5000, y: -50, w: 400, h: 400 }, view).x).toBeGreaterThan(-400)
  expect(clampRect({ x: 0, y: 0, w: 10, h: 10 }, view)).toMatchObject({ w: 280, h: 200 })
  expect(clampRect({ x: 0, y: 0, w: 9999, h: 9999 }, view)).toMatchObject({ w: 1000, h: 700 })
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
