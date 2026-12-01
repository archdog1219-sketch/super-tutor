import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  next: vi.fn(), answer: vi.fn(), hint: vi.fn(), setFlag: vi.fn(),
  desmosConfig: vi.fn(), desmosSetKey: vi.fn(), desmosMakeSet: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
vi.mock('next/navigation', () => ({ usePathname: () => '/desmos/' }))

import { applyDesmosAction, parseDesmosBlocks, readCalculator, registerCalculator, resetCalculatorBridge, setCalculatorOpen, type DesmosCalculatorLike } from '@/lib/desmos'
import { Bubble } from '@/features/sat/chat/ChatParts'
import { DesmosCalculator } from '@/features/sat/tools/DesmosCalculator'
import { DesmosKeyForm } from '@/features/sat/tools/DesmosKeyForm'
import DesmosPage from '@/app/desmos/page'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'

/** A stand-in for Desmos's own object: it remembers what was typed. */
function fakeCalculator() {
  const rows: { id: string; type: string; latex: string }[] = []
  const calc = {
    setExpression: vi.fn((e: { id: string; latex: string }) => {
      const at = rows.findIndex(r => r.id === e.id)
      if (at >= 0) rows[at].latex = e.latex
      else rows.push({ id: e.id, type: 'expression', latex: e.latex })
    }),
    setBlank: vi.fn(() => rows.splice(0)),
    getExpressions: () => rows,
    getState: vi.fn(() => ({ expressions: { list: [...rows] } })),
    setState: vi.fn(),
    resize: vi.fn(),
    destroy: vi.fn(),
  }
  return { calc: calc as unknown as DesmosCalculatorLike, rows, spies: calc }
}

beforeEach(() => {
  resetCalculatorBridge()
  Object.values(api).forEach(fn => fn.mockReset())
  delete (window as unknown as { Desmos?: unknown }).Desmos
})

it('reads the tutor\'s calculator block, keeps it strict, and removes it from the words', () => {
  const reply = 'Graph both lines.\n```desmos\n{"expressions": ["y=2x+1", "y=-x+4", 5, "' + 'x'.repeat(201) + '"], "note": "Click the crossing"}\n```\nThen read the x-value.'
  const out = parseDesmosBlocks(reply)
  expect(out.text).toBe('Graph both lines.\n\nThen read the x-value.')
  expect(out.actions).toEqual([{ expressions: ['y=2x+1', 'y=-x+4'], note: 'Click the crossing' }])
  expect(parseDesmosBlocks('```desmos\nnot json\n```ok').actions).toEqual([])             // a broken block is dropped, not shown
  expect(parseDesmosBlocks('```desmos\n{"expressions": []}\n```').actions).toEqual([])    // nothing to do
  expect(parseDesmosBlocks('```desmos\n{"clear": true}\n```').actions).toEqual([{ expressions: [], clear: true }])
  const many = JSON.stringify({ expressions: Array.from({ length: 20 }, (_, i) => `y=${i}`) })
  expect(parseDesmosBlocks('```desmos\n' + many + '\n```').actions[0].expressions).toHaveLength(8)
})

it('puts the tutor\'s expressions on the student\'s graph beside their own, and the tutor can read the graph back', () => {
  const { calc, rows } = fakeCalculator()
  rows.push({ id: 'mine', type: 'expression', latex: 'y=x^2' })
  registerCalculator(calc)
  applyDesmosAction({ expressions: ['y=2x+1', 'y=-x+4'] })
  expect(readCalculator()).toEqual(['y=x^2', 'y=2x+1', 'y=-x+4'])
  applyDesmosAction({ expressions: ['y=3'], clear: true })
  expect(readCalculator()).toEqual(['y=3'])
})

it('opens the calculator when the tutor asks while it is closed, and applies the moves once it is ready', () => {
  applyDesmosAction({ expressions: ['y=2x'] })        // closed: queued and the window is asked for
  const { calc } = fakeCalculator()
  registerCalculator(calc)
  expect(readCalculator()).toEqual(['y=2x'])
})

it('the tutor\'s message shows a button that puts its expressions on the calculator', () => {
  const { calc } = fakeCalculator()
  registerCalculator(calc)
  render(<Bubble role="assistant" text={'Try this.\n```desmos\n{"expressions": ["y=2x+1"], "note": "Plot the line"}\n```'} />)
  expect(screen.queryByText(/```/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Show on calculator' }))
  expect(readCalculator()).toEqual(['y=2x+1'])
})

it('the calculator window starts Desmos with the saved key and hands it to the tutor bridge, then lets go on close', async () => {
  const { calc, spies } = fakeCalculator()
  const GraphingCalculator = vi.fn(() => calc)
  ;(window as unknown as { Desmos: unknown }).Desmos = { GraphingCalculator }
  api.desmosConfig.mockResolvedValue({ key: 'k'.repeat(32) })
  const { unmount } = render(<DesmosCalculator />)
  await waitFor(() => expect(GraphingCalculator).toHaveBeenCalled())
  applyDesmosAction({ expressions: ['y=x'] })
  expect(readCalculator()).toEqual(['y=x'])
  unmount()
  expect(spies.destroy).toHaveBeenCalled()
  expect(readCalculator()).toEqual([])
})

it('with no key saved, the calculator says what to do instead of failing quietly', async () => {
  api.desmosConfig.mockResolvedValue({ key: null })
  render(<DesmosCalculator />)
  expect(await screen.findByRole('alert')).toHaveTextContent(/Add your Desmos key/)
})

it('the key form saves a key, then shows only its last four characters', async () => {
  api.desmosConfig.mockResolvedValue({ key: null })
  api.desmosSetKey.mockResolvedValue({ set: true, hint: '…wxyz' })
  render(<DesmosKeyForm />)
  await screen.findByText(/needs your Desmos API key/)
  fireEvent.change(screen.getByLabelText('Desmos API key'), { target: { value: 'a'.repeat(28) + 'wxyz' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save key' }))
  expect(await screen.findByText(/Desmos key saved \(…wxyz\)/)).toBeInTheDocument()
  expect(api.desmosSetKey).toHaveBeenCalledWith('a'.repeat(28) + 'wxyz')
  expect((screen.getByLabelText('Desmos API key') as HTMLInputElement).value).toBe('')
})

it('the Desmos page makes a set with the chosen topic and then practises it with the calculator open', async () => {
  api.desmosConfig.mockResolvedValue({ key: 'k'.repeat(32) })
  api.desmosMakeSet.mockResolvedValue({ added: 3, ids: ['a', 'b', 'c'] })
  api.next.mockResolvedValue({ id: 'dz-1', skill_id: 'linear-functions', kind: 'mcq', difficulty: 'easy', tool: 'desmos', stem_latex: 'Where do the lines cross?', choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })
  const { calc } = fakeCalculator()
  ;(window as unknown as { Desmos: unknown }).Desmos = { GraphingCalculator: () => calc }
  render(<DesmosPage />)
  fireEvent.change(screen.getByPlaceholderText(/systems of equations/), { target: { value: 'quadratics' } })
  fireEvent.click(screen.getByRole('button', { name: 'Make questions' }))
  expect(await screen.findByText(/Made 3 new questions/)).toBeInTheDocument()
  expect(api.desmosMakeSet).toHaveBeenCalledWith({ count: 5, topic: 'quadratics' })
  await screen.findByText(/option A/)
  expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ tool: 'desmos' }))
  await screen.findByRole('dialog', { name: 'Calculator' })                                   // it opens beside the question by itself
})

it('after a Desmos question is answered, the steps for doing it on Desmos are shown', async () => {
  api.next.mockResolvedValue({ id: 'dz-1', skill_id: 'linear-functions', kind: 'mcq', difficulty: 'easy', tool: 'desmos', stem_latex: 'Where do they cross?', choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })
  api.answer.mockResolvedValue({ attempt_id: 'a', correct: true, correct_answer: 'B', desmos_method: '1. Type y=2x+1.\n2. Click the crossing.' })
  api.desmosConfig.mockResolvedValue({ key: null })
  render(<PracticeSession mode="practice" tool="desmos" />)
  await screen.findByText(/option A/)
  expect(screen.queryByText(/How to do it on Desmos/)).toBeNull()
  fireEvent.click(screen.getByLabelText(/option B/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  expect(await screen.findByText('How to do it on Desmos')).toBeInTheDocument()
  expect(screen.getByText(/Click the crossing/)).toBeInTheDocument()
})

it('every math question has a Calculator button that opens and closes the window', async () => {
  api.next.mockResolvedValue({ id: 'q1', skill_id: 'linear-functions', kind: 'mcq', difficulty: 'easy', stem_latex: 'Solve', choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })
  api.desmosConfig.mockResolvedValue({ key: null })
  render(<PracticeSession mode="practice" />)
  await screen.findByText(/option A/)
  expect(screen.queryByRole('dialog', { name: 'Calculator' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Calculator' }))
  expect(screen.getByRole('dialog', { name: 'Calculator' })).toBeInTheDocument()
  act(() => setCalculatorOpen(false))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Calculator' })).toBeNull())
})
