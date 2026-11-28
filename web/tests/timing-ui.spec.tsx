import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ timing: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, timing: api.timing } }
})

import { QuestionCard } from '@/features/sat/practice/QuestionCard'
import { TimePanel } from '@/features/sat/home/TimePanel'
import { clock } from '@/features/sat/practice/QuestionTimer'

const q = (id: string, section: 'math' | 'rw' = 'math') => ({ id, skill_id: 'circles', kind: 'mcq', difficulty: 'easy', section, stem_latex: 'Solve.', choices: ['A', 'B'].map(label => ({ label, text_latex: `option ${label}` })) }) as never

beforeEach(() => { vi.useFakeTimers(); localStorage.clear() })
afterEach(() => { vi.useRealTimers() })

it('formats seconds as minutes and seconds', () => {
  expect(clock(0)).toBe('0:00'); expect(clock(65)).toBe('1:05'); expect(clock(600)).toBe('10:00')
})

it('shows a running timer on every question that starts again for the next one', () => {
  const { rerender } = render(<QuestionCard key="a" question={q('a')} onSubmit={() => undefined} />)
  expect(screen.getByRole('timer')).toHaveTextContent('0:00')
  act(() => { vi.advanceTimersByTime(5000) })
  expect(screen.getByRole('timer')).toHaveTextContent('0:05')
  rerender(<QuestionCard key="b" question={q('b')} onSubmit={() => undefined} />)
  expect(screen.getByRole('timer')).toHaveTextContent('0:00')       // a new question, a new clock
  act(() => { vi.advanceTimersByTime(2000) })
  expect(screen.getByRole('timer')).toHaveTextContent('0:02')
})

it('stops at the answer time once the question is answered', () => {
  const { rerender } = render(<QuestionCard key="a" question={q('a')} onSubmit={() => undefined} />)
  act(() => { vi.advanceTimersByTime(7000) })
  rerender(<QuestionCard key="a" question={q('a')} onSubmit={() => undefined} disabled />)
  act(() => { vi.advanceTimersByTime(9000) })
  expect(screen.getByRole('timer')).toHaveTextContent('0:07')
})

it('turns amber then red as the question runs past the pace for its section', () => {
  render(<QuestionCard key="a" question={q('a', 'math')} onSubmit={() => undefined} />)
  const timer = screen.getByRole('timer')
  expect(timer).toHaveAttribute('data-pace', 'on')
  act(() => { vi.advanceTimersByTime(65 * 1000) })                    // past the 60 second math pace
  expect(timer).toHaveAttribute('data-pace', 'over')
  act(() => { vi.advanceTimersByTime(60 * 1000) })                    // far past it
  expect(timer).toHaveAttribute('data-pace', 'way-over')
})

it('can be hidden, and remembers that', () => {
  const { unmount } = render(<QuestionCard key="a" question={q('a')} onSubmit={() => undefined} />)
  fireEvent.click(screen.getByRole('button', { name: 'Hide timer' }))
  expect(screen.queryByRole('timer')).toBeNull()
  unmount()
  render(<QuestionCard key="b" question={q('b')} onSubmit={() => undefined} />)
  expect(screen.queryByRole('timer')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Show timer' }))
  expect(screen.getByRole('timer')).toBeInTheDocument()
})

const report = {
  n: 40, avg: 82, pace: { math: 60, rw: 71 },
  sections: [{ section: 'math', name: 'Math', n: 25, avg: 88, pace: 60, ratio: 1.47 }, { section: 'rw', name: 'Reading and writing', n: 15, avg: 70, pace: 71, ratio: 0.98 }],
  domains: [], difficulty: [{ level: 'easy', n: 10, avg: 40 }, { level: 'hard', n: 8, avg: 120 }], right_wrong: { right: 80, wrong: 90 },
  skills: [{ id: 'circles', name: 'Circles', section: 'math', n: 5, avg: 110, pace: 60, ratio: 1.83 }, { id: 'inferences', name: 'Inferences', section: 'rw', n: 4, avg: 60, pace: 71, ratio: 0.85 }],
  slowest: [{ id: 'circles', name: 'Circles', section: 'math', n: 5, avg: 110, pace: 60, ratio: 1.83 }],
  insights: ['Circles is your slowest kind: 1:50 on average against about 1:00 the test allows.'],
}

it('the time panel shows the average, the slowest kinds against the pace, and the tutor\'s advice', async () => {
  vi.useRealTimers()
  api.timing.mockResolvedValue(report)
  render(<TimePanel />)
  expect(await screen.findByText(/Circles is your slowest kind/)).toBeInTheDocument()
  expect(screen.getByTestId('time-avg')).toHaveTextContent('1:22')
  expect(screen.getByRole('list', { name: 'Slowest kinds of question' })).toHaveTextContent('Circles')
  expect(screen.getByRole('list', { name: 'Slowest kinds of question' })).toHaveTextContent('1:50')
})

it('with no timed answers yet the panel says how it works', async () => {
  vi.useRealTimers()
  api.timing.mockResolvedValue({ ...report, n: 0, avg: null, sections: [], skills: [], slowest: [], difficulty: [], right_wrong: { right: null, wrong: null }, insights: ['Answer some questions and your tutor will start tracking how long each kind takes you.'] })
  render(<TimePanel />)
  expect(await screen.findByText(/start tracking how long/)).toBeInTheDocument()
})
