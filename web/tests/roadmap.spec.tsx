import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'


const api = vi.hoisted(() => ({
  next: vi.fn(), diagnostic: vi.fn(), answer: vi.fn(), explain: vi.fn(), chat: vi.fn(), tagMistake: vi.fn(),
  mastery: vi.fn(), skipDomain: vi.fn(), unskipDomain: vi.fn(), quizStart: vi.fn(), quizSubmit: vi.fn(),
  profile: vi.fn(), updateProfile: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
const nav = vi.hoisted(() => ({ section: null as string | null }))
vi.mock('next/navigation', () => ({
  useSearchParams: () => ({ get: (k: string) => (k === 'section' ? nav.section : null) }),
}))

import { QuizRunner } from '@/features/sat/practice/QuizRunner'
import { Roadmap } from '@/features/sat/practice/Roadmap'
import { TrackSetup } from '@/features/sat/practice/TrackSetup'
import PracticePage from '@/app/practice/page'
import type { MasteryView, RoadmapItem } from '@/features/sat/types'


const skill = (id: string, name: string, status: string, right = 0, n = 0, recent: boolean[] = []): RoadmapItem => ({
  kind: 'skill', id, name, status, recent_correct: right, recent_n: n, recent, quiz_id: null,
})
const algebra = {
  id: 'algebra', name: 'Algebra', section: 'math', status: 'learning' as const, current_skill: 'linear-functions',
  items: [
    skill('linear-equations', 'Linear equations', 'done', 5, 5, [true, true, true, true, true]),
    skill('linear-functions', 'Linear functions', 'learning', 3, 5, [true, false, true, true, false]),
    skill('systems', 'Systems', 'new'),
    { kind: 'checkpoint' as const, id: 'algebra:cp1', name: 'Checkpoint', status: 'locked', recent_correct: 0, recent_n: 0, recent: [], quiz_id: 'algebra:cp1' },
    skill('inequalities', 'Inequalities', 'new'),
    { kind: 'test' as const, id: 'algebra:test', name: 'Area test', status: 'locked', recent_correct: 0, recent_n: 0, recent: [], quiz_id: 'algebra:test' },
  ],
}
const advanced = { id: 'advanced-math', name: 'Advanced Math', section: 'math', status: 'new' as const, current_skill: 'nonlinear', items: [skill('nonlinear', 'Nonlinear', 'new')] }
const done = { ...advanced, id: 'geometry', name: 'Geometry', status: 'mastered' as const, current_skill: null }
const view = (over: Partial<MasteryView> = {}): MasteryView => ({
  track: 'math', current: 'algebra', course_percent: 12, skill_needed: 4, skill_window: 5,
  domains: [algebra, advanced, done], ...over,
})

const handlers = () => ({
  onSelect: vi.fn(), onStartQuiz: vi.fn(), onSkip: vi.fn(), onUnskip: vi.fn(), onChangeTrack: vi.fn(),
})

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  nav.section = null
})

it('lists every area and marks the one you are on', () => {
  render(<Roadmap mastery={view()} selected={null} {...handlers()} />)
  expect(screen.queryByText(/Course mastery/)).toBeNull()
  expect(screen.getByRole('button', { name: /Algebra/ })).toHaveAttribute('aria-current', 'step')
  expect(screen.getByRole('button', { name: /Advanced Math/ })).not.toHaveAttribute('aria-current')
  expect(screen.getByRole('button', { name: /Geometry/ })).toHaveTextContent('✓')
})

it('draws one box per skill, a checkpoint and the area test, filled by progress', () => {
  render(<Roadmap mastery={view()} selected={null} {...handlers()} />)
  expect(screen.getByTestId('box-linear-equations')).toHaveAttribute('data-status', 'done')
  expect(screen.getByTestId('box-linear-functions')).toHaveAttribute('data-status', 'learning')
  expect(screen.getByTestId('box-systems')).toHaveAttribute('data-status', 'new')
  expect(screen.getByTestId('box-algebra:cp1')).toHaveAttribute('data-status', 'locked')
  expect(screen.getByTestId('box-algebra:test')).toHaveAttribute('data-status', 'locked')
  expect(screen.getAllByTestId(/^box-/)).toHaveLength(6)
})

it('shows your last five answers on the current skill and what finishes it', () => {
  render(<Roadmap mastery={view()} selected={null} {...handlers()} />)
  expect(screen.getAllByTestId('pip').map(p => p.getAttribute('data-result'))).toEqual(['right', 'wrong', 'right', 'right', 'wrong'])
  expect(screen.getByRole('img', { name: /last 5 answers.*right, wrong, right, right, wrong/ })).toBeInTheDocument()
  expect(screen.getByText(/get 4 of your last 5 right\. You have 3\./)).toBeInTheDocument()
  expect(screen.getByText('Algebra: 1 of 4 skills done.')).toBeInTheDocument()
  expect(screen.getByTestId('box-linear-functions')).toHaveAttribute('aria-current', 'step')
})

it('shows empty boxes for answers not given yet', () => {
  const fresh = { ...algebra, current_skill: 'systems' }
  render(<Roadmap mastery={view({ domains: [fresh, advanced, done] })} selected={null} {...handlers()} />)
  expect(screen.getAllByTestId('pip').map(p => p.getAttribute('data-result'))).toEqual(['none', 'none', 'none', 'none', 'none'])
  expect(screen.getByText(/get 4 of your last 5 right\./)).toBeInTheDocument()
  expect(screen.queryByText(/You have/)).toBeNull()
})

it('lets you pick another area, and any quiz box can be taken even before it is ready', () => {
  const h = handlers()
  render(<Roadmap mastery={view()} selected={null} {...h} />)
  fireEvent.click(screen.getByRole('button', { name: /Advanced Math/ }))
  expect(h.onSelect).toHaveBeenCalledWith('advanced-math')
  fireEvent.click(within(screen.getByTestId('box-algebra:cp1')).getByRole('button'))
  fireEvent.click(within(screen.getByTestId('box-algebra:test')).getByRole('button'))
  expect(h.onStartQuiz.mock.calls).toEqual([['algebra:cp1'], ['algebra:test']])
})

it('offers skip, resume and changing what you practice', () => {
  const h = handlers()
  const { rerender } = render(<Roadmap mastery={view()} selected={null} {...h} />)
  fireEvent.click(screen.getByRole('button', { name: 'Skip this area' }))
  expect(h.onSkip).toHaveBeenCalledWith('algebra')
  fireEvent.click(screen.getByRole('button', { name: 'Change what I\'m practicing' }))
  expect(h.onChangeTrack).toHaveBeenCalled()
  rerender(<Roadmap mastery={view({ domains: [{ ...algebra, status: 'skipped' }, advanced, done] })} selected="algebra" {...h} />)
  fireEvent.click(screen.getByRole('button', { name: 'Resume this area' }))
  expect(h.onUnskip).toHaveBeenCalledWith('algebra')
})

it('points to the area test when every skill is done', () => {
  const ready = { ...algebra, status: 'quiz_ready' as const, current_skill: null,
    items: algebra.items.map(i => (i.kind === 'skill' ? { ...i, status: 'done', recent_correct: 5, recent_n: 5 } : i.kind === 'test' ? { ...i, status: 'ready' } : i)) }
  render(<Roadmap mastery={view({ domains: [ready, advanced, done] })} selected={null} {...handlers()} />)
  expect(screen.getByText(/Every skill in Algebra is done/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Take the Algebra area test' })).toBeInTheDocument()
})

it('says so when every area is mastered or skipped', () => {
  render(<Roadmap mastery={view({ current: null, domains: [done] })} selected={null} {...handlers()} />)
  expect(screen.getByText(/Every area is mastered or skipped/)).toBeInTheDocument()
})

it('starts from three clear choices', () => {
  const onStart = vi.fn()
  render(<TrackSetup onStart={onStart} />)
  for (const name of ['Practice math', 'Practice writing', 'Practice a mix']) fireEvent.click(screen.getByRole('button', { name: new RegExp(name) }))
  expect(onStart.mock.calls).toEqual([['math'], ['rw'], ['mixed']])
})

const quizQuestions = [1, 2].map(i => ({
  id: `z${i}`, skill_id: 'linear-functions', kind: 'mcq' as const, difficulty: 'hard' as const, stem_latex: `Quiz question ${i}`,
  choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `opt ${label}` })),
}))

async function takeQuiz(pick = 'B') {
  for (let i = 1; i <= 2; i++) {
    await screen.findByText(`Quiz question ${i}`)
    expect(screen.getByText(`Question ${i} of 2`)).toBeInTheDocument()
    fireEvent.click(screen.getByLabelText(new RegExp(`opt ${pick}`)))
    // the last click sends the quiz; let its response land inside act
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: i === 2 ? 'Finish quiz' : 'Next' }))
    })
  }
}

it('runs a quiz with no feedback until the end, then reports the result', async () => {
  api.quizStart.mockResolvedValue({ quiz_id: 'algebra:cp1', title: 'Algebra checkpoint 1', n: 2, pass_needed: 2, questions: quizQuestions })
  api.quizSubmit.mockResolvedValue({ quiz_id: 'algebra:cp1', correct: 2, n: 2, needed: 2, passed: true,
    results: [{ question_id: 'z1', correct: true, correct_answer: 'B' }, { question_id: 'z2', correct: true, correct_answer: 'B' }] })
  const onFinished = vi.fn(), onExit = vi.fn()
  render(<QuizRunner quizId="algebra:cp1" onExit={onExit} onFinished={onFinished} />)
  expect(await screen.findByText('Algebra checkpoint 1')).toBeInTheDocument()
  await takeQuiz('B')
  expect(api.quizSubmit).toHaveBeenCalledWith('algebra:cp1', [
    expect.objectContaining({ question_id: 'z1', answer: 'B' }), expect.objectContaining({ question_id: 'z2', answer: 'B' }),
  ])
  expect(await screen.findByText('You passed!')).toBeInTheDocument()
  expect(screen.getByText('2 of 2 correct')).toBeInTheDocument()
  expect(onFinished).toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Back to practice' }))
  expect(onExit).toHaveBeenCalled()
})

it('a failed quiz says how many more were needed and offers another try with new questions', async () => {
  api.quizStart.mockResolvedValue({ quiz_id: 'algebra:test', title: 'Algebra area test', n: 2, pass_needed: 2, questions: quizQuestions })
  api.quizSubmit.mockResolvedValue({ quiz_id: 'algebra:test', correct: 1, n: 2, needed: 2, passed: false,
    results: [{ question_id: 'z1', correct: true, correct_answer: 'B' }, { question_id: 'z2', correct: false, correct_answer: 'C' }] })
  render(<QuizRunner quizId="algebra:test" onExit={vi.fn()} onFinished={vi.fn()} />)
  await screen.findByText('Algebra area test')
  await takeQuiz('B')
  expect(await screen.findByText('Not yet')).toBeInTheDocument()
  expect(screen.getByText('1 of 2 correct — you needed 2')).toBeInTheDocument()
  expect(screen.getByText(/Question 2: correct answer C/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(api.quizStart).toHaveBeenCalledTimes(2))
})

it('shows why a quiz could not start', async () => {
  api.quizStart.mockRejectedValue(new Error('There are no questions for this topic yet.'))
  render(<QuizRunner quizId="algebra:test" onExit={vi.fn()} onFinished={vi.fn()} />)
  expect(await screen.findByText(/no questions for this topic/)).toBeInTheDocument()
})

const question = { id: 'q1', skill_id: 'linear-functions', kind: 'mcq' as const, difficulty: 'hard' as const,
  stem_latex: 'Solve.', skill_name: 'Linear functions', domain_name: 'Algebra',
  choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) }

it('opens on the three choices, and once you start only the roadmap and the question remain', async () => {
  api.mastery.mockResolvedValue(view())
  api.next.mockResolvedValue(question)
  api.profile.mockResolvedValue({ tutor_style: 'coach', styles: { coach: { label: 'Coach', blurb: '' } } })
  render(<PracticePage />)
  fireEvent.click(await screen.findByRole('button', { name: /Practice math/ }))
  expect(await screen.findByRole('group', { name: 'Areas' })).toBeInTheDocument()
  await screen.findByText(/option A/)
  expect(api.mastery).toHaveBeenLastCalledWith('math')
  expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ track: 'math' }))
  expect(screen.queryByLabelText('Practice area')).toBeNull()
  expect(screen.queryByRole('button', { name: /Practice writing/ })).toBeNull()
  expect(screen.queryByRole('button', { name: /Practice a mix/ })).toBeNull()
  expect(screen.getByText('Algebra · Linear functions')).toBeInTheDocument()
})

it('a link with ?section=math skips the choice screen', async () => {
  nav.section = 'math'
  api.mastery.mockResolvedValue(view())
  api.next.mockResolvedValue(question)
  render(<PracticePage />)
  expect(await screen.findByRole('group', { name: 'Areas' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Practice writing/ })).toBeNull()
})

it('changing what you practice returns to the choices', async () => {
  nav.section = 'rw'
  api.mastery.mockResolvedValue(view({ track: 'rw' }))
  api.next.mockResolvedValue(question)
  api.profile.mockResolvedValue({ tutor_style: 'coach', styles: { coach: { label: 'Coach', blurb: '' } } })
  render(<PracticePage />)
  fireEvent.click(await screen.findByRole('button', { name: 'Change what I\'m practicing' }))
  expect(await screen.findByRole('button', { name: /Practice a mix/ })).toBeInTheDocument()
})

it('taking a quiz from the roadmap replaces the question, and finishing refreshes the roadmap', async () => {
  nav.section = 'math'
  api.mastery.mockResolvedValue(view())
  api.next.mockResolvedValue(question)
  api.quizStart.mockResolvedValue({ quiz_id: 'algebra:cp1', title: 'Algebra checkpoint 1', n: 2, pass_needed: 2, questions: quizQuestions })
  api.quizSubmit.mockResolvedValue({ quiz_id: 'algebra:cp1', correct: 2, n: 2, needed: 2, passed: true, results: [] })
  render(<PracticePage />)
  await screen.findByText(/option A/)
  fireEvent.click(within(screen.getByTestId('box-algebra:cp1')).getByRole('button'))
  expect(await screen.findByText('Algebra checkpoint 1')).toBeInTheDocument()
  expect(screen.queryByText(/option A/)).toBeNull()
  const before = api.mastery.mock.calls.length
  await takeQuiz('B')
  await screen.findByText('You passed!')
  await waitFor(() => expect(api.mastery.mock.calls.length).toBeGreaterThan(before))
})
