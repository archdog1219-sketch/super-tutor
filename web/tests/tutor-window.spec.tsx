import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  next: vi.fn(), diagnostic: vi.fn(), answer: vi.fn(), explain: vi.fn(), hint: vi.fn(), setFlag: vi.fn(), tagMistake: vi.fn(),
  tutorLog: vi.fn(), tutorChat: vi.fn(), tutorClear: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
vi.mock('next/navigation', () => ({ usePathname: () => '/practice/' }))
vi.mock('@/lib/otto', () => ({ paint: vi.fn(), paintRagdoll: vi.fn() }))

import { SatApiError } from '@/features/sat/api'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import { TutorWindow } from '@/features/sat/tutor/TutorWindow'
import { AppBar } from '@/components/AppBar'
import { Mascot } from '@/components/Mascot'
import { resetTutorStore, openTutor } from '@/lib/tutorStore'
import { currentTutorAnchor, resetTutorPresence } from '@/lib/tutorPresence'
import { onMascot } from '@/lib/mascot'
import { readCalculator, registerCalculator, resetCalculatorBridge } from '@/lib/desmos'

const question = {
  id: 'q1', skill_id: 'linear-functions', skill_name: 'Linear functions', kind: 'mcq' as const, difficulty: 'easy' as const, section: 'math',
  stem_latex: 'Solve $x+1=2$.',
  choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })),
}

const Screen = () => (
  <>
    <AppBar />
    <TutorWindow />
    <PracticeSession mode="practice" />
  </>
)

beforeEach(() => {
  resetTutorStore()
  resetTutorPresence()
  resetCalculatorBridge()
  localStorage.clear()
  Object.values(api).forEach(fn => fn.mockReset())
  api.next.mockResolvedValue(question)
  api.answer.mockResolvedValue({ attempt_id: 'a1', correct: false, correct_answer: 'B' })
  api.explain.mockResolvedValue({ text: 'Subtract 1 from both sides.', model: 'haiku', cached: false })
  api.tutorLog.mockResolvedValue({ log: [] })
  api.tutorClear.mockResolvedValue({ log: [] })
  api.tutorChat.mockResolvedValue({ reply: 'Adding would make it bigger.', changes: [], sets: [] })
  api.setFlag.mockResolvedValue({ flagged: false })
})

/** Picks an answer and submits it. Not async on purpose: the next thing the test does must be to wait, so React's updates land inside that wait. */
const pickAndSubmit = (label = 'A') => {
  fireEvent.click(screen.getByLabelText(new RegExp(`option ${label}`)))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
}
const say = (text: string) => {
  fireEvent.change(screen.getByLabelText('Message the tutor'), { target: { value: text } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
}

it('the blue Tutor button in the top bar opens and closes the tutor window, which greets with suggestions', async () => {
  render(<Screen />)
  await screen.findByText(/option A/)
  expect(screen.queryByLabelText('Tutor')).toBeNull()
  const button = screen.getByRole('button', { name: 'Tutor' })
  expect(button.className).toContain('bg-[var(--primary)]')
  fireEvent.click(button)
  expect(screen.getByLabelText('Tutor')).toBeInTheDocument()
  expect(screen.getByText('What are we working on?')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Make a set of hard geometry questions' })).toBeInTheDocument()
  expect(document.body.dataset.tutor).toBe('open')
  fireEvent.click(screen.getByRole('button', { name: 'Close tutor' }))
  expect(screen.queryByLabelText('Tutor')).toBeNull()
  expect(document.body.dataset.tutor).toBe('')
})

it('there is no separate Ask tutor page link any more', () => {
  render(<AppBar />)
  expect(screen.queryByRole('link', { name: 'Ask tutor' })).toBeNull()
})

it('while a question is open the tutor sees it, says so, and sends its id but never an answer', async () => {
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  expect(screen.getByTestId('tutor-context')).toHaveTextContent('Looking at: Linear functions · open')
  expect(screen.getByText(/Open question: I won’t give its answer/)).toBeInTheDocument()
  say('What is this question about?')
  expect(await screen.findByText(/Adding would make it bigger/)).toBeInTheDocument()
  expect(api.tutorChat).toHaveBeenCalledWith({ message: 'What is this question about?', question_id: 'q1', answered: false, calculator: [] })
})

it('does not send a blank message, and shows why a message failed', async () => {
  api.tutorChat.mockRejectedValue(new SatApiError('usage_limit', 'Claude usage limit reached', 503))
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  fireEvent.change(screen.getByLabelText('Message the tutor'), { target: { value: '   ' } })
  expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  say('hello')
  expect(await screen.findByText(/usage limit reached/)).toBeInTheDocument()
  expect(api.tutorChat).toHaveBeenCalledTimes(1)
})

it('when a question is answered the tutor opens by itself, judges the timing, shows the official explanation, and explains a wrong answer', async () => {
  api.answer.mockResolvedValue({
    attempt_id: 'a1', correct: false, correct_answer: 'B', rationale_text: 'Choice B is correct because x is 1.',
    timing: { seconds: 150, par: 95, verdict: 'over', message: 'That took 2:30; the test allows about 1:35.', tip: 'Skip the algebra and graph it.' },
  })
  render(<Screen />)
  expect(screen.queryByLabelText('Tutor')).toBeNull()
  await screen.findByText(/option A/)
  pickAndSubmit('A')
  expect(await screen.findByLabelText('Tutor')).toBeInTheDocument()                              // opened without being asked
  expect(await screen.findByText('Timing: Over time')).toBeInTheDocument()
  expect(screen.getByText('That took 2:30; the test allows about 1:35.')).toBeInTheDocument()
  expect(screen.getByText(/Skip the algebra and graph it/)).toBeInTheDocument()
  expect(screen.getByLabelText('Official explanation')).toHaveTextContent('Choice B is correct because x is 1.')
  expect(await screen.findByText('Subtract 1 from both sides.')).toBeInTheDocument()             // the AI explanation, automatically, because it was wrong
  expect(api.explain).toHaveBeenCalledWith({ question_id: 'q1', answer: 'A', deep: false })
  expect(screen.getByTestId('tutor-context')).toHaveTextContent('answered')
  expect(screen.queryByLabelText('Hint tutor')).toBeNull()                                       // the hint window is a different thing and stays closed
})

it('after a right answer the tutor offers an explanation instead of writing one', async () => {
  api.answer.mockResolvedValue({ attempt_id: 'a1', correct: true, correct_answer: 'B' })
  render(<Screen />)
  await screen.findByText(/option A/)
  pickAndSubmit('B')
  expect(await screen.findByText(/That one is right/)).toBeInTheDocument()
  expect(api.explain).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Explain with AI' })).toBeInTheDocument()
})

it('an old "Explain with AI" / "Explain deeper" offer still explains its own question after moving on to the next one', async () => {
  api.answer.mockResolvedValue({ attempt_id: 'a1', correct: true, correct_answer: 'B' })
  api.next.mockResolvedValueOnce(question).mockResolvedValueOnce({ ...question, id: 'q2', stem_latex: 'Second stem' })
  render(<Screen />)
  await screen.findByText(/option A/)
  pickAndSubmit('B')
  await screen.findByText(/That one is right/)
  fireEvent.click(screen.getByRole('button', { name: 'Next question' }))
  await screen.findByText('Second stem')
  fireEvent.click(screen.getByRole('button', { name: 'Explain with AI' }))
  await screen.findByText('Subtract 1 from both sides.')
  expect(api.explain).toHaveBeenLastCalledWith({ question_id: 'q1', answer: 'B', deep: false })
  expect(screen.getByText('Explanation of the previous question')).toBeInTheDocument() // not mistaken for the open one
  fireEvent.click(screen.getByRole('button', { name: 'Explain deeper' }))
  fireEvent.click(await screen.findByRole('button', { name: /Use Opus|Continue|Yes/ }))
  await waitFor(() => expect(api.explain).toHaveBeenLastCalledWith({ question_id: 'q1', answer: 'B', deep: true, confirmed: true }))
})

it('the student can type to the tutor about a question after it is over, whether or not it was explained', async () => {
  api.answer.mockResolvedValue({ attempt_id: 'a1', correct: true, correct_answer: 'B' })
  render(<Screen />)
  await screen.findByText(/option A/)
  pickAndSubmit('B')
  await screen.findByText(/That one is right/)
  say('Is there a faster way?')                                                                    // no explanation was ever requested
  await screen.findByText(/Adding would make it bigger/)
  expect(api.tutorChat).toHaveBeenCalledWith(expect.objectContaining({ message: 'Is there a faster way?', question_id: 'q1' }))
  expect(api.explain).not.toHaveBeenCalled()
  api.explain.mockClear()
  fireEvent.click(screen.getByRole('button', { name: 'Explain with AI' }))                          // and once explained, the explanation travels with later messages
  await screen.findByText('Subtract 1 from both sides.')
  say('Why not add?')
  await waitFor(() => expect(api.tutorChat).toHaveBeenLastCalledWith(expect.objectContaining({ message: 'Why not add?', explanation: 'Subtract 1 from both sides.' })))
})

it('"I don\'t know" records a miss and the tutor explains it by itself', async () => {
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: "I don't know" }))
  await screen.findByText(/Correct answer: B/)
  expect(api.answer).toHaveBeenCalledWith(expect.objectContaining({ question_id: 'q1', answer: 'IDK' }))
  expect(screen.getByText("Let's learn this one")).toBeInTheDocument()
  await screen.findByText(/Subtract 1/)
  expect(api.explain).toHaveBeenCalledWith({ question_id: 'q1', answer: 'IDK', deep: false })
})

it('the tutor can show plan changes and problem sets, with a button that starts the set', async () => {
  api.tutorChat.mockResolvedValue({
    reply: 'Done. I made you a set.',
    changes: ['Study plan rebuilt: hard geometry only.', 'Set “Hard geometry” made with 5 questions.'],
    sets: [{ id: 'set-1', title: 'Hard geometry', count: 5, desmos: true }],
  })
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  say('make my plan only hard geometry and a set of 5')
  expect(await screen.findByText('Study plan rebuilt: hard geometry only.')).toBeInTheDocument()
  expect(screen.getByText('Hard geometry')).toBeInTheDocument()
  expect(screen.getByText('5 questions · with Desmos')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Practice this set' })).toHaveAttribute('href', '/practice?set=set-1')
})

it('a suggestion sends its message with one tap', async () => {
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  fireEvent.click(screen.getByRole('button', { name: 'What should I work on?' }))
  await waitFor(() => expect(api.tutorChat).toHaveBeenCalledWith(expect.objectContaining({ message: expect.stringMatching(/What should I work on next/) })))
})

it('the saved conversation comes back when the window opens, and New chat clears it', async () => {
  api.tutorLog.mockResolvedValue({ log: [{ role: 'student', kind: 'text', text: 'Where am I slow?' }, { role: 'tutor', kind: 'text', text: 'Geometry.' }] })
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  expect(await screen.findByText('Geometry.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'New chat' }))
  expect(screen.queryByText('Geometry.')).toBeNull()
  expect(api.tutorClear).toHaveBeenCalled()
})

it('tells the mascot the tutor is thinking and then done', async () => {
  const seen: string[] = []
  const off = onMascot(e => seen.push(e))
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  say('hi')
  await screen.findByText(/Adding would make it bigger/)
  expect(seen.slice(-2)).toEqual(['thinking', 'done'])
  off()
})

it('both the tutor and the hint window can put expressions on the Desmos calculator', async () => {
  const rows: string[] = []
  registerCalculator({ apply: a => rows.push(...a.expressions), read: () => rows })
  api.tutorChat.mockResolvedValue({ reply: 'Plot this.\n```desmos\n{"expressions": ["y=2x+1"], "note": "Plot the line"}\n```', changes: [], sets: [] })
  api.hint.mockResolvedValue({ text: 'Try this.\n```desmos\n{"expressions": ["y=x"]}\n```', model: 'm', hints_used: 1, still_learning: false })
  render(<Screen />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  say('graph it')
  const tutor = screen.getByLabelText('Tutor')
  fireEvent.click(await within(tutor).findByRole('button', { name: 'Show on calculator' }))
  expect(readCalculator()).toEqual(['y=2x+1'])
  fireEvent.click(screen.getByRole('button', { name: /^Hint/ }))
  const hint = screen.getByLabelText('Hint tutor')
  fireEvent.change(within(hint).getByLabelText('Ask the tutor for a hint'), { target: { value: 'help' } })
  fireEvent.click(within(hint).getByRole('button', { name: 'Send' }))
  fireEvent.click(await within(hint).findByRole('button', { name: 'Show on calculator' }))
  expect(readCalculator()).toEqual(['y=2x+1', 'y=x'])
})

it('the octopus is in only one tutor window at a time: the one opened last, and back to the other when it closes', async () => {
  render(
    <>
      <Mascot />
      <Screen />
    </>
  )
  await screen.findByText(/option A/)
  expect(screen.queryByTestId('otto')).toBeNull()                                                  // no tutor window, no octopus
  fireEvent.click(screen.getByRole('button', { name: /^Hint/ }))
  expect(currentTutorAnchor()).toBe('hint')
  await waitFor(() => expect(screen.getAllByTestId('otto')).toHaveLength(1))
  fireEvent.click(screen.getByRole('button', { name: 'Tutor' }))
  expect(currentTutorAnchor()).toBe('tutor')                                                       // moved, not duplicated
  expect(screen.getAllByTestId('otto')).toHaveLength(1)
  expect(document.querySelectorAll('[data-tutor-anchor]')).toHaveLength(2)
  fireEvent.click(screen.getByRole('button', { name: 'Close tutor' }))
  expect(currentTutorAnchor()).toBe('hint')
  fireEvent.click(screen.getByRole('button', { name: 'Close hint tutor' }))
  await waitFor(() => expect(screen.queryByTestId('otto')).toBeNull())
})

it('scrolls the result into view as soon as an answer is graded, and the I-don\'t-know button is then disabled', async () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  render(<PracticeSession mode="practice" />)
  await screen.findByText(/option A/)
  expect(scroll).not.toHaveBeenCalled()
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText('Wrong')
  await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1))
  expect(screen.getByRole('button', { name: "I don't know" })).toBeDisabled()
})

it('tells the server which path the roadmap is on, and opens only the set asked for', async () => {
  render(<PracticeSession mode="practice" track="math" domainId="algebra" />)
  await screen.findByText(/option A/)
  expect(api.next).toHaveBeenLastCalledWith(expect.objectContaining({ track: 'math', domain_id: 'algebra' }))
  api.next.mockClear()
  render(<PracticeSession mode="practice" setId="set-9" />)
  await waitFor(() => expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ set_id: 'set-9' })))
  act(() => void openTutor())
})
