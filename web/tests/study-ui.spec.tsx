import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  study: vi.fn(), studyPlan: vi.fn(), studyLesson: vi.fn(), studyLessonDone: vi.fn(), studyNext: vi.fn(), studyAnswer: vi.fn(),
  studyCheckStart: vi.fn(), studyCheckSubmit: vi.fn(), studyDefer: vi.fn(), explain: vi.fn(), chat: vi.fn(), predict: vi.fn(),
  tagMistake: vi.fn(), profile: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
vi.mock('next/dynamic', () => ({ default: () => () => null }))

import { StudyScreen } from '@/features/sat/study/StudyScreen'
import { ScoreCard } from '@/features/sat/study/ScoreCard'
import type { StudyState, StudyUnit } from '@/features/sat/types'

const prediction = { total: { low: 1180, mid: 1220, high: 1260 }, rw: { low: 590, mid: 610, high: 630 }, math: { low: 590, mid: 610, high: 630 }, confidence: 'medium' as const, n_used: 80, note: 'An estimate from your answers so far, not an official score.', domains: [], levers: [{ id: 'geo', name: 'Geometry and Trigonometry', points: 30 }] }

const unit = (over: Partial<StudyUnit> = {}): StudyUnit => ({
  skill_id: 'circles', name: 'Circles', domain: 'Geometry and Trigonometry', section: 'math', reason: 'Weakest.', stage: 'learn', fast_track: false, defers: 0,
  practice: { n: 0, right: 0, min: 6, recent: [], recent_window: 5, recent_needed: 3 }, check: { fails: 0, best: null, n: 5 }, stuck: false, can_defer: false, ...over,
})
const state = (over: Partial<StudyState> = {}): StudyState => ({
  attempts: 100, min_attempts: 20, enough_data: true, has_plan: true, summary: 'plan', ai: true, done: 2, total: 29, percent: 7, finished: false,
  current: unit(), prediction,
  units: [
    { skill_id: 'a', name: 'Percentages', domain: 'PSDA', section: 'math', reason: '', fast_track: false, defers: 0, status: 'done' },
    { skill_id: 'b', name: 'Inferences', domain: 'Info', section: 'rw', reason: '', fast_track: false, defers: 0, status: 'done' },
    { skill_id: 'circles', name: 'Circles', domain: 'Geometry and Trigonometry', section: 'math', reason: '', fast_track: false, defers: 0, status: 'current' },
    { skill_id: 'c', name: 'Transitions', domain: 'Expression', section: 'rw', reason: '', fast_track: false, defers: 0, status: 'locked' },
  ],
  ...over,
})
const question = (id: string) => ({ id, skill_id: 'circles', kind: 'mcq', difficulty: 'easy', stem_latex: `Stem ${id}`, choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.study.mockResolvedValue(state())
  api.studyLesson.mockResolvedValue({ text: 'The key idea is the radius.', model: 'sonnet', cached: false })
  api.studyNext.mockResolvedValue(question('q1'))
  api.explain.mockResolvedValue({ text: 'Square the radius.', model: 'haiku', cached: false })
  api.profile.mockResolvedValue({ tutor_style: 'coach', styles: {} })
})

// ---- before a plan ---------------------------------------------------------------

it('with too few answers it asks for results instead of building a plan', async () => {
  api.study.mockResolvedValue(state({ has_plan: false, enough_data: false, attempts: 4, current: null, units: [] }))
  render(<StudyScreen />)
  expect(await screen.findByText(/at least 20 answers/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Take the diagnostic' })).toHaveAttribute('href', '/diagnostic')
  expect(screen.getByRole('link', { name: /Add results/ })).toHaveAttribute('href', '/import')
  expect(screen.queryByRole('button', { name: /Build my study plan/ })).toBeNull()
})

it('builds the plan after the student confirms the capable model', async () => {
  api.study.mockResolvedValue(state({ has_plan: false, current: null, units: [], done: 0, total: 0, percent: 0 }))
  api.studyPlan.mockResolvedValue(state())
  render(<StudyScreen />)
  fireEvent.click(await screen.findByRole('button', { name: 'Build my study plan' }))
  expect(api.studyPlan).not.toHaveBeenCalled()                       // asks first
  fireEvent.click(await screen.findByRole('button', { name: /Use|Continue|Confirm|Yes/ }))
  await screen.findByRole('progressbar', { name: 'Plan progress' })
  expect(api.studyPlan).toHaveBeenCalledWith({ confirmed: true })
})

// ---- the progress bar ----------------------------------------------------------------

it('shows one plain bar for the plan and three steps for this unit', async () => {
  render(<StudyScreen />)
  const bar = await screen.findByRole('progressbar', { name: 'Plan progress' })
  expect(bar).toHaveAttribute('aria-valuenow', '2')
  expect(bar).toHaveAttribute('aria-valuemax', '29')
  expect(bar).toHaveAttribute('aria-valuetext', '2 of 29 units finished')
  expect(screen.getByRole('heading', { name: 'Unit 3 of 29: Circles' })).toBeInTheDocument()
  const steps = within(screen.getByRole('list', { name: 'Steps in this unit' })).getAllByRole('listitem')
  expect(steps.map(s => s.getAttribute('data-status'))).toEqual(['current', 'todo', 'todo'])
  expect(steps.map(s => s.textContent)).toEqual(['1Lesson', '2Practice', '3Mastery check'])
})

it('in practice the bar says exactly what opens the check, with the last answers as boxes', async () => {
  api.study.mockResolvedValue(state({ current: unit({ stage: 'practice', practice: { n: 3, right: 2, min: 6, recent: [true, false, true], recent_window: 5, recent_needed: 3 } }) }))
  render(<StudyScreen />)
  expect(await screen.findByText(/answer at least 6 questions and get 3 of your last 5 right. You have answered 3/)).toBeInTheDocument()
  expect(screen.getAllByTestId('pip').map(p => p.getAttribute('data-result'))).toEqual(['right', 'wrong', 'right', 'none', 'none'])
})

// ---- rigid ----------------------------------------------------------------------------

it('the rest of the plan is listed but nothing in it can be opened', async () => {
  render(<StudyScreen />)
  const outline = (await screen.findByText('Your whole plan, in order')).closest('details')!
  const items = within(outline).getAllByRole('listitem')
  expect(items.map(i => i.getAttribute('data-status'))).toEqual(['done', 'done', 'current', 'locked'])
  expect(within(outline).queryAllByRole('button')).toHaveLength(0)
  expect(within(outline).queryAllByRole('link')).toHaveLength(0)
  expect(screen.queryByRole('button', { name: /skip/i })).toBeNull()
})

it('the set-aside option appears only once the tutor says the student is stuck', async () => {
  api.study.mockResolvedValue(state({ current: unit({ stage: 'practice', stuck: true, can_defer: true, check: { fails: 2, best: null, n: 5 } }) }))
  api.studyDefer.mockResolvedValue(state({ current: unit({ skill_id: 'c', name: 'Transitions' }) }))
  render(<StudyScreen />)
  fireEvent.click(await screen.findByRole('button', { name: 'Set this unit aside for now' }))
  await waitFor(() => expect(api.studyDefer).toHaveBeenCalledWith('circles'))
  await screen.findByRole('heading', { name: /Transitions/ })
})

// ---- lesson and guided practice --------------------------------------------------------

it('the lesson comes first, and starting practice tells the server', async () => {
  api.studyLessonDone.mockResolvedValue(state({ current: unit({ stage: 'practice' }) }))
  render(<StudyScreen />)
  await screen.findByText(/The key idea is the radius/)
  expect(api.studyNext).not.toHaveBeenCalled()                       // no questions before the lesson
  fireEvent.click(screen.getByRole('button', { name: 'Start guided practice' }))
  await screen.findByText('Stem q1')
  expect(api.studyLessonDone).toHaveBeenCalledWith('circles')
  expect(api.studyNext).toHaveBeenCalledWith(expect.objectContaining({ skill_id: 'circles' }))
})

it('a wrong answer in guided practice is explained without asking, and the bar updates', async () => {
  api.study.mockResolvedValue(state({ current: unit({ stage: 'practice' }) }))
  api.studyAnswer.mockResolvedValue({ attempt_id: 'a1', correct: false, correct_answer: 'B', unit: unit({ stage: 'practice', practice: { n: 1, right: 0, min: 6, recent: [false], recent_window: 5, recent_needed: 3 } }) })
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/Square the radius/)
  expect(api.studyAnswer).toHaveBeenCalledWith(expect.objectContaining({ skill_id: 'circles', question_id: 'q1', answer: 'A' }))
  expect(api.explain).toHaveBeenCalledWith({ question_id: 'q1', answer: 'A', deep: false })
  expect(screen.getByText(/You have answered 1/)).toBeInTheDocument()
})

it('when the check unlocks, the next button becomes "Start the mastery check" and opens it', async () => {
  api.study.mockResolvedValue(state({ current: unit({ stage: 'practice', practice: { n: 5, right: 5, min: 6, recent: [true, true, true, true, true], recent_window: 5, recent_needed: 3 } }) }))
  api.studyAnswer.mockResolvedValue({ attempt_id: 'a1', correct: true, correct_answer: 'B', unit: unit({ stage: 'check', practice: { n: 6, right: 6, min: 6, recent: [true, true, true, true, true], recent_window: 5, recent_needed: 3 } }) })
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  fireEvent.click(screen.getByLabelText(/option B/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Start the mastery check' }))
  expect(await screen.findByRole('region', { name: 'Mastery check' })).toBeInTheDocument()
  expect(screen.getByText(/Get 4 right to finish the unit/)).toBeInTheDocument()
})

// ---- the mastery check -------------------------------------------------------------------

const checkQuiz = { skill_id: 'circles', title: 'Mastery check: Circles', n: 2, pass_needed: 2, questions: [question('c1'), question('c2')] }
const atCheck = () => api.study.mockResolvedValue(state({ current: unit({ stage: 'check' }) }))

async function takeCheck(letters = ['A', 'A']) {
  fireEvent.click(await screen.findByRole('button', { name: 'Start the check' }))
  for (let i = 0; i < letters.length; i++) {
    await screen.findByText(`Question ${i + 1} of ${letters.length}`)
    fireEvent.click(screen.getByLabelText(new RegExp(`option ${letters[i]}`)))
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: i + 1 === letters.length ? 'Finish check' : 'Next' }))
    })
  }
}

it('a check shows no right or wrong until the end', async () => {
  atCheck()
  api.studyCheckStart.mockResolvedValue(checkQuiz)
  api.studyCheckSubmit.mockResolvedValue({ skill_id: 'circles', correct: 2, n: 2, needed: 2, passed: true, results: [], review: null, unit: unit({ stage: 'done' }), next: { skill_id: 'c', name: 'Transitions' } })
  render(<StudyScreen />)
  fireEvent.click(await screen.findByRole('button', { name: 'Start the check' }))
  await screen.findByText('Question 1 of 2')
  fireEvent.click(screen.getByLabelText(/option B/))
  fireEvent.click(screen.getByRole('button', { name: 'Next' }))
  await screen.findByText('Question 2 of 2')
  expect(screen.queryByText(/Correct answer/)).toBeNull()
  expect(api.studyCheckSubmit).not.toHaveBeenCalled()
})

it('passing says the unit is complete and names the next one', async () => {
  atCheck()
  api.studyCheckStart.mockResolvedValue(checkQuiz)
  api.studyCheckSubmit.mockResolvedValue({ skill_id: 'circles', correct: 2, n: 2, needed: 2, passed: true, results: [], review: null, unit: unit({ stage: 'done' }), next: { skill_id: 'c', name: 'Transitions' } })
  render(<StudyScreen />)
  await takeCheck(['B', 'B'])
  expect(await screen.findByText('Unit complete!')).toBeInTheDocument()
  expect(screen.getByText(/Next up: Transitions/)).toBeInTheDocument()
  api.study.mockResolvedValue(state({ done: 3, current: unit({ skill_id: 'c', name: 'Transitions' }) }))
  fireEvent.click(screen.getByRole('button', { name: 'Continue to the next unit' }))
  await screen.findByRole('heading', { name: 'Unit 4 of 29: Transitions' })
})

it('failing shows what the tutor saw, each missed question with its answer, and can explain one', async () => {
  atCheck()
  api.studyCheckStart.mockResolvedValue(checkQuiz)
  api.studyCheckSubmit.mockResolvedValue({
    skill_id: 'circles', correct: 0, n: 2, needed: 2, passed: false, review: 'You mixed up radius and diameter.', unit: unit({ stage: 'practice', check: { fails: 1, best: null, n: 5 } }), next: null,
    results: [{ question_id: 'c1', correct: false, correct_answer: 'B', your_answer: 'A' }, { question_id: 'c2', correct: false, correct_answer: 'B', your_answer: 'A' }],
  })
  render(<StudyScreen />)
  await takeCheck()
  expect(await screen.findByText('Not yet')).toBeInTheDocument()
  expect(screen.getByText(/mixed up radius and diameter/)).toBeInTheDocument()
  expect(screen.getByText(/You needed 2/)).toBeInTheDocument()
  expect(screen.getAllByText(/Correct answer: B/)).toHaveLength(2)
  fireEvent.click(screen.getAllByRole('button', { name: 'Explain this one' })[0])
  await screen.findByText(/Square the radius/)
  expect(api.explain).toHaveBeenCalledWith({ question_id: 'c1', answer: 'A', deep: false })
  api.study.mockResolvedValue(state({ current: unit({ stage: 'practice' }) }))
  fireEvent.click(screen.getByRole('button', { name: 'Back to guided practice' }))
  await screen.findByRole('button', { name: /Review the lesson/ })
})

it('a failed check still shows the misses when the tutor could not be reached', async () => {
  atCheck()
  api.studyCheckStart.mockResolvedValue(checkQuiz)
  api.studyCheckSubmit.mockResolvedValue({ skill_id: 'circles', correct: 1, n: 2, needed: 2, passed: false, review: null, unit: unit({ stage: 'practice' }), next: null, results: [{ question_id: 'c1', correct: true, correct_answer: 'B', your_answer: 'B' }, { question_id: 'c2', correct: false, correct_answer: 'B', your_answer: 'A' }] })
  render(<StudyScreen />)
  await takeCheck()
  expect(await screen.findByText(/could not be reached/)).toBeInTheDocument()
  expect(screen.getAllByText(/Correct answer: B/)).toHaveLength(1)
})

// ---- the predicted score ------------------------------------------------------------------

it('the score card shows a range, both sections, how sure it is, and where the next points are', () => {
  render(<ScoreCard prediction={{ ...prediction, history: [{ at: 1, total: 1100, rw: 550, math: 550 }, { at: 2, total: 1220, rw: 610, math: 610 }] }} />)
  expect(screen.getByTestId('score-total')).toHaveTextContent('1180 to 1260')
  expect(screen.getAllByText('590 to 630', { selector: 'b' })).toHaveLength(2)   // reading and writing, and math
  expect(screen.getByText(/Geometry and Trigonometry \(up to \+30\)/)).toBeInTheDocument()
  expect(screen.getByText(/Medium confidence/)).toBeInTheDocument()
  expect(screen.getByRole('img', { name: /up 120 points/ })).toBeInTheDocument()
})

it('with no prediction yet the card explains what to do', () => {
  render(<ScoreCard prediction={{ ...prediction, total: null, rw: null, math: null, confidence: 'none', note: 'Answer some questions to get a prediction.', levers: [] }} />)
  expect(screen.getByText('Answer some questions to get a prediction.')).toBeInTheDocument()
})
