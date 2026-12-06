import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  next: vi.fn(), answer: vi.fn(), hint: vi.fn(), setFlag: vi.fn(), tutorLog: vi.fn(), tutorChat: vi.fn(), tutorClear: vi.fn(),
  desmosConfig: vi.fn(), desmosSetKey: vi.fn(), desmosMakeSet: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
vi.mock('next/navigation', () => ({ usePathname: () => '/desmos/' }))

import { applyDesmosAction, parseDesmosBlocks, readCalculator, registerCalculator, resetCalculatorBridge, setCalculatorOpen, type CalculatorPort } from '@/lib/desmos'
import { Bubble } from '@/features/sat/chat/ChatParts'
import { DesmosCalculator } from '@/features/sat/tools/DesmosCalculator'
import { DesmosKeyForm } from '@/features/sat/tools/DesmosKeyForm'
import DesmosPage from '@/app/desmos/page'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import { TutorWindow } from '@/features/sat/tutor/TutorWindow'
import { resetTutorStore } from '@/lib/tutorStore'
import { resetTutorPresence } from '@/lib/tutorPresence'

/** A stand-in for the calculator window: it remembers what was put on the graph. */
function fakeCalculator() {
  const rows: string[] = []
  const port: CalculatorPort = {
    apply: vi.fn(action => {
      if (action.clear) rows.splice(0)
      rows.push(...action.expressions)
    }),
    read: () => rows,
  }
  return { calc: port, rows }
}

beforeEach(() => {
  resetTutorStore()
  resetTutorPresence()
  resetCalculatorBridge()
  Object.values(api).forEach(fn => fn.mockReset())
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
  rows.push('y=x^2')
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

it('the calculator runs in a sandboxed frame, is given the key once the frame says it is ready, and then takes the tutor\'s moves', async () => {
  api.desmosConfig.mockResolvedValue({ key: 'k'.repeat(32) })
  const { unmount } = render(<DesmosCalculator />)
  const frame = (await screen.findByTitle('Desmos graphing calculator')) as HTMLIFrameElement
  expect(frame.getAttribute('sandbox')).toBe('allow-scripts')                       // no same-origin access to the app
  expect(frame.getAttribute('src')).toBe('/desmos-frame.html')
  const posted = vi.spyOn(frame.contentWindow!, 'postMessage')
  const fromFrame = (data: unknown, source: MessageEventSource | null = frame.contentWindow) => act(() => void window.dispatchEvent(new MessageEvent('message', { data, source })))
  fromFrame({ type: 'ready' })
  await waitFor(() => expect(posted).toHaveBeenCalledWith({ type: 'init', key: 'k'.repeat(32), state: null }, '*'))
  fromFrame({ type: 'loaded' })
  fromFrame({ type: 'update', expressions: ['y=x^2', 7, 'y=3'], state: { any: 'thing' } })
  expect(readCalculator()).toEqual(['y=x^2', 'y=3'])                                // what the student has typed is what the tutor can read
  applyDesmosAction({ expressions: ['y=x'] })
  expect(posted).toHaveBeenCalledWith({ type: 'apply', action: { expressions: ['y=x'] } }, '*')
  unmount()
  expect(readCalculator()).toEqual([])
})

it('messages that do not come from the calculator frame are ignored', async () => {
  api.desmosConfig.mockResolvedValue({ key: 'k'.repeat(32) })
  render(<DesmosCalculator />)
  await screen.findByTitle('Desmos graphing calculator')
  act(() => void window.dispatchEvent(new MessageEvent('message', { data: { type: 'loaded' }, source: window })))
  act(() => void window.dispatchEvent(new MessageEvent('message', { data: { type: 'error', message: 'planted' }, source: null })))
  expect(screen.queryByText('planted')).toBeNull()
  expect(readCalculator()).toEqual([])
})

it('an error from the frame is shown, and with no key saved the window says what to do', async () => {
  api.desmosConfig.mockResolvedValue({ key: 'k'.repeat(32) })
  const first = render(<DesmosCalculator />)
  const frame = (await screen.findByTitle('Desmos graphing calculator')) as HTMLIFrameElement
  act(() => void window.dispatchEvent(new MessageEvent('message', { data: { type: 'error', message: "The calculator couldn't load." }, source: frame.contentWindow })))
  expect(await screen.findByRole('alert')).toHaveTextContent("couldn't load")
  first.unmount()
  api.desmosConfig.mockResolvedValue({ key: null })
  render(<DesmosCalculator />)
  expect(await screen.findByRole('alert')).toHaveTextContent(/Add your Desmos key/)
})

it('the key form saves a key, then shows only its last four characters', async () => {
  api.desmosConfig.mockResolvedValue({ key: null })
  api.desmosSetKey.mockResolvedValue({ set: true, hint: '…wxyz' })
  render(<DesmosKeyForm />)
  await screen.findByText(/needs a Desmos API key/)
  fireEvent.change(screen.getByLabelText('Desmos API key'), { target: { value: 'a'.repeat(28) + 'wxyz' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save key' }))
  expect(await screen.findByText(/Desmos key saved \(…wxyz\)/)).toBeInTheDocument()
  expect(api.desmosSetKey).toHaveBeenCalledWith('a'.repeat(28) + 'wxyz')
  expect((screen.getByLabelText('Desmos API key') as HTMLInputElement).value).toBe('')
})

it('the Desmos page makes a set with the chosen topic and then practises it, and the calculator opens from its button', async () => {
  api.desmosConfig.mockResolvedValue({ key: 'k'.repeat(32) })
  api.desmosMakeSet.mockResolvedValue({ added: 3, ids: ['a', 'b', 'c'] })
  api.next.mockResolvedValue({ id: 'dz-1', skill_id: 'linear-functions', kind: 'mcq', difficulty: 'easy', tool: 'desmos', stem_latex: 'Where do the lines cross?', choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })
  render(<DesmosPage />)
  fireEvent.change(screen.getByPlaceholderText(/systems of equations/), { target: { value: 'quadratics' } })
  fireEvent.click(screen.getByRole('button', { name: 'Make questions' }))
  expect(await screen.findByText(/Made 3 new questions/)).toBeInTheDocument()
  expect(api.desmosMakeSet).toHaveBeenCalledWith({ count: 5, topic: 'quadratics' })
  await screen.findByText(/option A/)
  expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ tool: 'desmos' }))
  expect(screen.queryByRole('dialog', { name: 'Calculator' })).toBeNull()                     // never covers the question by itself
  fireEvent.click(screen.getByRole('button', { name: /Calculator/ }))
  await screen.findByRole('dialog', { name: 'Calculator' })
})

it('after a Desmos question is answered, the tutor shows the steps for doing it on Desmos', async () => {
  api.next.mockResolvedValue({ id: 'dz-1', skill_id: 'linear-functions', kind: 'mcq', difficulty: 'easy', tool: 'desmos', stem_latex: 'Where do they cross?', choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })
  api.answer.mockResolvedValue({ attempt_id: 'a', correct: true, correct_answer: 'B', desmos_method: '1. Type y=2x+1.\n2. Click the crossing.' })
  api.desmosConfig.mockResolvedValue({ key: null })
  api.tutorLog.mockResolvedValue({ log: [] })
  render(
    <>
      <TutorWindow />
      <PracticeSession mode="practice" tool="desmos" />
    </>
  )
  await screen.findByText(/option A/)
  expect(screen.queryByText(/How to do it on Desmos/)).toBeNull()                     // the steps wait until it is answered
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
