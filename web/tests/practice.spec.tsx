import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'


const api = vi.hoisted(() => ({
  next: vi.fn(),
  diagnostic: vi.fn(),
  answer: vi.fn(),
  explain: vi.fn(),
  tutorLog: vi.fn(),
  tutorChat: vi.fn(),
  tutorClear: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})

import { SatApiError } from '@/features/sat/api'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import { TutorWindow } from '@/features/sat/tutor/TutorWindow'
import { resetTutorStore } from '@/lib/tutorStore'
import { resetTutorPresence } from '@/lib/tutorPresence'

/** The practice screen with the tutor window, which is where explanations now appear. */
const Screen = () => (
  <>
    <TutorWindow />
    <PracticeSession mode="practice" />
  </>
)


const question = (id = 'q1') => ({
  id,
  skill_id: 'linear-functions',
  kind: 'mcq' as const,
  difficulty: 'easy' as const,
  stem_latex: 'Solve $x+1=2$.',
  choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })),
})

beforeEach(() => {
  resetTutorStore()
  resetTutorPresence()
  Object.values(api).forEach(fn => fn.mockReset())
  api.tutorLog.mockResolvedValue({ log: [] })
  api.tutorClear.mockResolvedValue({ log: [] })
  api.next.mockResolvedValue(question())
  api.answer.mockResolvedValue({ correct: false, correct_answer: 'B' })
  api.explain.mockResolvedValue({ text: 'Because x is 1.', model: 'haiku', cached: false })
})

async function answerWith(label: string) {
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByLabelText(new RegExp(`option ${label}`)))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/Correct answer: B/)
}

it('a wrong answer opens the tutor and explains it by itself, once', async () => {
  render(<Screen />)
  await answerWith('A')
  expect(await screen.findByText(/Because x is 1/)).toBeInTheDocument()
  expect(screen.getByLabelText('Tutor')).toBeInTheDocument()
  expect(api.explain).toHaveBeenCalledTimes(1)
  expect(api.explain).toHaveBeenCalledWith({ question_id: 'q1', answer: 'A', deep: false })
  expect(api.answer).toHaveBeenCalledWith(expect.objectContaining({ question_id: 'q1', answer: 'A' }))
})

it('after answering, the card marks the correct choice and the wrong pick', async () => {
  render(<Screen />)
  expect(await screen.findByTestId('row-B')).not.toHaveAttribute('data-mark') // nothing given away while the question is open
  await answerWith('A')
  expect(screen.getByTestId('row-B')).toHaveAttribute('data-mark', 'correct')
  expect(screen.getByTestId('row-B')).toHaveTextContent('Correct answer')
  expect(screen.getByTestId('row-A')).toHaveAttribute('data-mark', 'wrong')
  expect(screen.getByTestId('row-C')).not.toHaveAttribute('data-mark')
})

it('a right answer opens the tutor but only explains when asked, once', async () => {
  api.answer.mockResolvedValue({ correct: true, correct_answer: 'B' })
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByLabelText(/option B/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  expect(await screen.findByText(/That one is right/)).toBeInTheDocument()
  expect(api.explain).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Explain with AI' }))
  await screen.findByText(/Because x is 1/)
  expect(api.explain).toHaveBeenCalledTimes(1)
  expect(api.explain).toHaveBeenCalledWith({ question_id: 'q1', answer: 'B', deep: false })
})

it('shows the correct answer after answering', async () => {
  render(<PracticeSession mode="practice" />)
  await answerWith('A')
  expect(screen.getByText('Wrong')).toBeInTheDocument()
})

async function rightAnswer() {
  api.answer.mockResolvedValue({ correct: true, correct_answer: 'B' })
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByLabelText(/option B/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/That one is right/)
}

it('asks before using Opus and only then calls with confirmed', async () => {
  await rightAnswer()
  fireEvent.click(screen.getByRole('button', { name: 'Explain deeper' }))
  expect(await screen.findByRole('dialog', { name: 'Use the most capable model' })).toBeInTheDocument()
  expect(api.explain).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
  await waitFor(() => expect(api.explain).toHaveBeenCalledWith({ question_id: 'q1', answer: 'B', deep: true, confirmed: true }))
})

it('cancelling the Opus dialog calls nothing', async () => {
  await rightAnswer()
  fireEvent.click(screen.getByRole('button', { name: 'Explain deeper' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
  expect(api.explain).not.toHaveBeenCalled()
  expect(screen.queryByRole('dialog', { name: 'Use the most capable model' })).toBeNull()
})

it('shows the server hint in the tutor when Claude is not signed in', async () => {
  api.explain.mockRejectedValue(new SatApiError('not_logged_in', 'Run claude and enter /login', 503))
  render(<Screen />)
  await answerWith('A')
  expect(await screen.findByText('Run claude and enter /login')).toBeInTheDocument()
})

it('points at the bank page when the bank is empty', async () => {
  api.next.mockRejectedValue(new SatApiError('bank_empty', 'No questions yet.', 404))
  render(<PracticeSession mode="practice" />)
  expect(await screen.findByRole('alert')).toHaveTextContent('No questions yet.')
  expect(screen.getByRole('link', { name: 'Open the question bank' })).toHaveAttribute(
    'href',
    '/bank'
  )
})

it('walks the diagnostic and reports when it finishes', async () => {
  api.diagnostic.mockResolvedValue({
    questions: [question('d1'), question('d2')],
    missing_skills: [],
  })
  const done = vi.fn()
  render(<PracticeSession mode="diagnostic" onFinish={done} />)
  await screen.findByText('Question 1 of 2')
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/Correct answer: B/)
  fireEvent.click(screen.getByRole('button', { name: 'Next question' }))
  await screen.findByText('Question 2 of 2')
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/Correct answer: B/)
  fireEvent.click(screen.getByRole('button', { name: 'Finish' }))
  expect(done).toHaveBeenCalledTimes(1)
})

it('shows the passage beside the question and hides math tools for reading questions', async () => {
  api.next.mockResolvedValue({
    ...question(),
    section: 'rw',
    passage_latex: 'The old lighthouse stood alone.',
  })
  render(<PracticeSession mode="practice" />)
  expect(await screen.findByText(/old lighthouse/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Calculator' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Reference' })).toBeNull()
})

it('offers a calculator and reference sheet on math questions', async () => {
  api.next.mockResolvedValue({ ...question(), section: 'math' })
  render(<PracticeSession mode="practice" />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Reference' }))
  expect(await screen.findByRole('dialog', { name: 'Reference' })).toBeInTheDocument()
  for (const name of ['Circle', 'Rectangle', 'Triangle', 'Pythagorean theorem', '30-60-90 and 45-45-90 triangles', 'Rectangular solid', 'Cylinder', 'Sphere', 'Cone', 'Pyramid'])
    expect(screen.getByRole('img', { name })).toBeInTheDocument()
  expect(screen.getByText(/degrees of arc in a circle is/)).toBeInTheDocument()
  expect(screen.getByText(/radians of arc in a circle is/)).toBeInTheDocument()
  expect(screen.getByText(/angles of a triangle is/)).toBeInTheDocument()
})

it('lets the student cross out and restore an answer choice', async () => {
  render(<PracticeSession mode="practice" />)
  await screen.findByText(/option A/)
  expect(screen.queryByRole('button', { name: 'Eliminate choice B' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Eliminate answers' }))
  fireEvent.click(screen.getByRole('button', { name: 'Eliminate choice B' }))
  expect(screen.getByRole('button', { name: 'Restore choice B' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Restore choice B' }))
  expect(screen.getByRole('button', { name: 'Eliminate choice B' })).toBeInTheDocument()
})

it('shows the official explanation free after answering, and loads a picture question as an image', async () => {
  api.next.mockResolvedValue({
    ...question('cb-1'),
    image: true,
    section: 'math',
    stem_latex: '',
    choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: '' })),
  })
  api.answer.mockResolvedValue({
    correct: true,
    correct_answer: 'B',
    rationale_text: 'Choice B is correct because x is 1.',
    rationale_image: false,
  })
  render(<Screen />)
  const picture = await screen.findByAltText('Question')
  expect(picture).toHaveAttribute('src', '/api/bank/image/cb-1/question')
  fireEvent.click(screen.getByLabelText(/B/, { selector: 'input' }))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  expect(await screen.findByLabelText('Official explanation')).toHaveTextContent(
    'Choice B is correct because x is 1.'
  )
  expect(api.explain).not.toHaveBeenCalled()
})
