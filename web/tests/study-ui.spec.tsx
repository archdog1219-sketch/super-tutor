import React from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  study: vi.fn(), studyPlan: vi.fn(), studyLesson: vi.fn(), studyLessonDone: vi.fn(), studyNext: vi.fn(), studyAnswer: vi.fn(),
  studyTips: vi.fn(), studyTipsClear: vi.fn(), studyDefer: vi.fn(), explain: vi.fn(), chat: vi.fn(), predict: vi.fn(),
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

const practice = (over: Partial<StudyUnit['practice']> = {}): StudyUnit['practice'] => ({ n: 0, right: 0, recent: [], levels: [], window: 5, needed: 4, next_level: 'medium', ...over })
const noTips = { prefs: { levels: [], section: null, areas: [], max_units: null, summary: 'no special instructions', empty: true }, log: [] }
const unit = (over: Partial<StudyUnit> = {}): StudyUnit => ({
  skill_id: 'circles', name: 'Circles', domain: 'Geometry and Trigonometry', section: 'math', reason: 'Weakest.', stage: 'practice', fast_track: false, defers: 0, lessons: 0,
  practice: practice(), stuck: false, can_defer: false, ...over,
})
const state = (over: Partial<StudyState> = {}): StudyState => ({
  attempts: 100, min_attempts: 20, enough_data: true, has_plan: true, summary: 'plan', ai: true, done: 2, total: 29, percent: 7, finished: false,
  current: unit(), prediction, tips: noTips,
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

it('shows one plain bar for the plan and how the current area is going', async () => {
  api.study.mockResolvedValue(state({ current: unit({ practice: practice({ n: 3, right: 2, recent: [true, false, true], levels: ['medium', 'medium', 'hard'], next_level: 'hard' }) }) }))
  render(<StudyScreen />)
  const bar = await screen.findByRole('progressbar', { name: 'Plan progress' })
  expect(bar).toHaveAttribute('aria-valuenow', '2')
  expect(bar).toHaveAttribute('aria-valuetext', '2 of 29 areas finished')
  expect(screen.getByRole('heading', { name: 'Area 3 of 29: Circles' })).toBeInTheDocument()
  expect(screen.getByText(/get 4 of your last 5 right, mostly on medium and hard questions/)).toBeInTheDocument()
  expect(screen.getByText(/a harder question next/)).toBeInTheDocument()
  expect(screen.getAllByTestId('pip').map(p => p.getAttribute('data-result'))).toEqual(['right', 'wrong', 'right', 'none', 'none'])
})

// ---- no skipping -----------------------------------------------------------------------

it('the rest of the plan is listed but nothing in it can be opened', async () => {
  render(<StudyScreen />)
  const outline = (await screen.findByText('The areas in your plan')).closest('details')!
  const items = within(outline).getAllByRole('listitem')
  expect(items.map(i => i.getAttribute('data-status'))).toEqual(['done', 'done', 'current', 'locked'])
  expect(within(outline).queryAllByRole('button')).toHaveLength(0)
  expect(screen.queryByRole('button', { name: /skip/i })).toBeNull()
})

it('the set-aside option appears only once the tutor says the student is stuck', async () => {
  api.study.mockResolvedValue(state({ current: unit({ stuck: true, can_defer: true, lessons: 2 }) }))
  api.studyDefer.mockResolvedValue(state({ current: unit({ skill_id: 'c', name: 'Transitions' }) }))
  render(<StudyScreen />)
  fireEvent.click(await screen.findByRole('button', { name: 'Set this area aside for now' }))
  await waitFor(() => expect(api.studyDefer).toHaveBeenCalledWith('circles'))
  await screen.findByRole('heading', { name: /Transitions/ })
})

// ---- problems first, a lesson only when you struggle -----------------------------------------

it('opens on a problem, not a lesson', async () => {
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  expect(api.studyLesson).not.toHaveBeenCalled()
  expect(screen.queryByText(/The key idea is the radius/)).toBeNull()
  expect(api.studyNext).toHaveBeenCalledWith(expect.objectContaining({ skill_id: 'circles' }))
})

it('every answer shows the right answer, and a wrong one is walked through without asking', async () => {
  api.studyAnswer.mockResolvedValue({ attempt_id: 'a1', correct: false, correct_answer: 'B', unit: unit({ practice: practice({ n: 1, recent: [false], levels: ['medium'], next_level: 'easy' }) }) })
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/Square the radius/)
  expect(screen.getByText(/Correct answer: B/)).toBeInTheDocument()
  expect(api.explain).toHaveBeenCalledWith({ question_id: 'q1', answer: 'A', deep: false })
  expect(screen.getByRole('button', { name: 'Next question' })).toBeInTheDocument()
})

it('a right answer also shows the correct answer', async () => {
  api.studyAnswer.mockResolvedValue({ attempt_id: 'a1', correct: true, correct_answer: 'B', unit: unit({ practice: practice({ n: 1, recent: [true], levels: ['medium'] }) }) })
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  fireEvent.click(screen.getByLabelText(/option B/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  expect(await screen.findByText(/Correct answer: B/)).toBeInTheDocument()
  expect(api.explain).not.toHaveBeenCalled()
})

it('struggling: the wrong answer is explained first, then the tutor offers the lesson, then back to an easier problem', async () => {
  api.studyAnswer.mockResolvedValue({ attempt_id: 'a1', correct: false, correct_answer: 'B', unit: unit({ stage: 'learn', practice: practice({ n: 2, recent: [false, false], levels: ['medium', 'medium'] }) }) })
  api.studyLessonDone.mockResolvedValue(state({ current: unit({ lessons: 1, practice: practice({ next_level: 'easy' }) }) }))
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/Square the radius/)                    // the walk-through stays on screen
  expect(screen.queryByText(/The key idea is the radius/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Go over the idea' }))
  await screen.findByText(/The key idea is the radius/)
  expect(screen.getByText(/Let's slow down/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Back to practice' }))
  await waitFor(() => expect(api.studyLessonDone).toHaveBeenCalledWith('circles'))
  await screen.findByRole('button', { name: 'Review the lesson' })
})

it('a unit that is already in the lesson stage (after a reload) opens on the lesson', async () => {
  api.study.mockResolvedValue(state({ current: unit({ stage: 'learn' }) }))
  render(<StudyScreen />)
  await screen.findByText(/The key idea is the radius/)
  expect(api.studyNext).not.toHaveBeenCalled()
})

it('finishing an area shows its last answer first, then moves on to the next area', async () => {
  api.studyAnswer.mockResolvedValue({ attempt_id: 'a1', correct: true, correct_answer: 'B', unit: unit({ stage: 'done', practice: practice({ n: 5, recent: [true, true, true, true, true], levels: ['medium', 'medium', 'hard', 'hard', 'hard'] }) }) })
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  fireEvent.click(screen.getByLabelText(/option B/))
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  await screen.findByText(/Correct answer: B/)
  api.study.mockResolvedValue(state({ done: 3, current: unit({ skill_id: 'c', name: 'Transitions' }) }))
  fireEvent.click(screen.getByRole('button', { name: 'Area finished. Next: Transitions' }))
  await screen.findByRole('heading', { name: 'Area 4 of 29: Transitions' })
})

// ---- telling the tutor how to study ---------------------------------------------------------

it('the student can tell the tutor how to study and the plan updates', async () => {
  const hard = { prefs: { levels: ['hard'], section: null, areas: [], max_units: 6, summary: 'hard questions only, at most 6 units', empty: false }, log: [{ role: 'student' as const, text: 'test soon, only hard' }, { role: 'tutor' as const, text: 'Hard problems only, six skills.' }] }
  api.studyTips.mockResolvedValue(state({ total: 6, tips: hard }))
  render(<StudyScreen />)
  await screen.findByText('Stem q1')
  fireEvent.change(screen.getByLabelText('Message to your tutor'), { target: { value: 'test soon, only hard' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  await waitFor(() => expect(api.studyTips).toHaveBeenCalledWith('test soon, only hard'))
  expect(await screen.findByText('Hard problems only, six skills.')).toBeInTheDocument()
  expect(screen.getByText(/hard questions only, at most 6 units/)).toBeInTheDocument()
  api.studyTipsClear.mockResolvedValue(state())
  fireEvent.click(screen.getByRole('button', { name: 'Clear my instructions' }))
  await waitFor(() => expect(api.studyTipsClear).toHaveBeenCalled())
})

it('quick ideas fill the conversation without typing', async () => {
  api.studyTips.mockResolvedValue(state())
  render(<StudyScreen />)
  fireEvent.click(await screen.findByRole('button', { name: /only give me hard problems/ }))
  await waitFor(() => expect(api.studyTips).toHaveBeenCalledWith('I have a test soon, so only give me hard problems'))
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
