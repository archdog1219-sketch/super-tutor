import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ resumeGet: vi.fn(), resumeSave: vi.fn(), next: vi.fn(), answer: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, ...api } }
})
import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import { TutorWindow } from '@/features/sat/tutor/TutorWindow'
import { openTutor, resetTutorStore } from '@/lib/tutorStore'

const q = (id: string) => ({ id, skill_id: 'percentages', kind: 'mcq', difficulty: 'medium', stem_latex: `Stem ${id}`, section: 'math', choices: [{ label: 'A', text_latex: 'option A' }, { label: 'B', text_latex: 'option B' }] }) as never

beforeEach(() => {
  resetTutorStore()
  Object.values(api).forEach(fn => fn.mockReset())
  api.resumeSave.mockResolvedValue({ ok: true })
})
afterEach(() => vi.useRealTimers())

it('reopens on the exact question that was left, with the picked answer and crossed-out choices', async () => {
  api.resumeGet.mockResolvedValue({ question: q('left-off'), state: { answer: 'B', eliminated: ['A'], elapsed: 41 } })
  render(<PracticeSession mode="practice" />)
  expect(await screen.findByText('Stem left-off')).toBeInTheDocument()
  expect(api.next).not.toHaveBeenCalled()
  expect(screen.getByLabelText(/option B/)).toBeChecked()
  expect(screen.getByTestId('row-A')).toHaveAttribute('data-eliminated', 'true')
})

it('with nothing saved it starts a new question and saves its place at once', async () => {
  api.resumeGet.mockResolvedValue({ question: null, state: {} })
  api.next.mockResolvedValue(q('fresh'))
  render(<PracticeSession mode="practice" />)
  expect(await screen.findByText('Stem fresh')).toBeInTheDocument()
  await waitFor(() => expect(api.resumeSave).toHaveBeenCalledWith('practice', 'fresh', {}))
})

it('shows the answer screen again if the app was closed after answering, and the tutor still knows it was answered', async () => {
  const result = { correct: false, correct_answer: 'A', attempt_id: 'x', timing: { seconds: 95, par: 60, verdict: 'over', message: 'Too long: 1:35 against about 1:00 the test allows for this kind of question.', tip: 'Turn each percent into a multiplier.' } }
  api.resumeGet.mockResolvedValue({ question: q('done'), state: { answer: 'B', result } })
  render(
    <>
      <TutorWindow />
      <PracticeSession mode="practice" />
    </>
  )
  expect(await screen.findByText('Correct answer: A')).toBeInTheDocument()
  act(() => openTutor())
  expect(screen.getByTestId('tutor-context')).toHaveTextContent('answered')                     // it can be typed to about, though nothing opens by itself
})

it('saves the answer picked a moment after it is chosen', async () => {
  api.resumeGet.mockResolvedValue({ question: q('q9'), state: {} })
  vi.useFakeTimers({ shouldAdvanceTime: true })
  render(<PracticeSession mode="practice" />)
  await screen.findByText('Stem q9')
  fireEvent.click(screen.getByLabelText(/option A/))
  await act(async () => {
    vi.advanceTimersByTime(500)
  })
  expect(api.resumeSave).toHaveBeenCalledWith('practice', 'q9', expect.objectContaining({ answer: 'A' }))
})
