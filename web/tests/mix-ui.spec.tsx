import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  next: vi.fn(), answer: vi.fn(), explain: vi.fn(), chat: vi.fn(), tagMistake: vi.fn(), mastery: vi.fn(), mix: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})

import { MixPanel } from '@/features/sat/practice/MixPanel'
import { MixSetup } from '@/features/sat/practice/MixSetup'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import type { MixView } from '@/features/sat/types'

const domains = [
  ['algebra', 'Algebra', 'math'], ['advanced-math', 'Advanced Math', 'math'], ['geometry-and-trigonometry', 'Geometry and Trigonometry', 'math'],
  ['craft-and-structure', 'Craft and Structure', 'rw'], ['standard-english-conventions', 'Standard English Conventions', 'rw'],
].map(([id, name, section]) => ({ id, name, section, status: 'new', current_skill: null, items: [] }))

const level = (name: string, status: 'done' | 'current' | 'todo', recent: boolean[] = []) => ({ level: name, status, recent, n: recent.length, correct: recent.filter(Boolean).length })
const view = (over: Partial<MixView> = {}): MixView => ({
  needed: 4, window: 5,
  sections: [
    { section: 'math', area: 'geometry-and-trigonometry', name: 'Geometry and Trigonometry', current: 'medium', mastered: false,
      levels: [level('easy', 'done', [true, true, true, true, false]), level('medium', 'current', [true, false]), level('hard', 'todo')] },
    { section: 'rw', area: 'random', name: 'All reading and writing areas', current: 'easy', mastered: false,
      levels: [level('easy', 'current'), level('medium', 'todo'), level('hard', 'todo')] },
  ],
  ...over,
})

const question = {
  id: 'q1', skill_id: 'x', kind: 'mcq' as const, difficulty: 'easy' as const, stem_latex: 'Solve.',
  choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })),
}

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.mastery.mockResolvedValue({ track: 'mixed', current: null, course_percent: 0, skill_needed: 4, skill_window: 5, domains })
  api.next.mockResolvedValue(question)
  api.answer.mockResolvedValue({ attempt_id: 'a1', correct: true, correct_answer: 'B' })
})

it('setup asks for a math area and a writing area, each defaulting to random', async () => {
  const onStart = vi.fn()
  render(<MixSetup onStart={onStart} onBack={() => {}} />)
  await screen.findByRole('radio', { name: 'Algebra' })
  const math = screen.getByRole('radiogroup', { name: 'Math area' })
  const rw = screen.getByRole('radiogroup', { name: 'English area' })
  expect(within(math).getAllByRole('radio').map(r => r.getAttribute('aria-label'))).toEqual(['Random', 'Algebra', 'Advanced Math', 'Geometry and Trigonometry'])
  expect(within(rw).getAllByRole('radio')).toHaveLength(3)
  expect(within(math).getByRole('radio', { name: /Random/ })).toBeChecked()
  expect(within(rw).getByRole('radio', { name: /Random/ })).toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'Start mixed practice' }))
  expect(onStart).toHaveBeenCalledWith({ math: 'random', rw: 'random' })
})

it('setup starts with the areas the student picked', async () => {
  const onStart = vi.fn()
  render(<MixSetup onStart={onStart} onBack={() => {}} />)
  fireEvent.click(await screen.findByRole('radio', { name: 'Geometry and Trigonometry' }))
  fireEvent.click(screen.getByRole('radio', { name: 'Craft and Structure' }))
  fireEvent.click(screen.getByRole('button', { name: 'Start mixed practice' }))
  expect(onStart).toHaveBeenCalledWith({ math: 'geometry-and-trigonometry', rw: 'craft-and-structure' })
})

it('setup can go back to the three choices', async () => {
  const onBack = vi.fn()
  render(<MixSetup onStart={() => {}} onBack={onBack} />)
  await screen.findByRole('radio', { name: 'Algebra' })
  fireEvent.click(screen.getByRole('button', { name: 'Back' }))
  expect(onBack).toHaveBeenCalled()
})

it('the panel shows each section as an easy, medium, hard ladder with the current level marked', () => {
  render(<MixPanel mix={view()} onChange={() => {}} />)
  const math = screen.getByRole('region', { name: 'Math: Geometry and Trigonometry' })
  const steps = within(math).getAllByRole('listitem')
  expect(steps.map(s => s.getAttribute('data-status'))).toEqual(['done', 'current', 'todo'])
  expect(steps.map(s => s.textContent)).toEqual([expect.stringContaining('Easy'), expect.stringContaining('Medium'), expect.stringContaining('Hard')])
  expect(within(math).getByText(/Finish Medium:/)).toBeInTheDocument()
  expect(within(math).getByText(/get 4 of your last 5 right/)).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'English: All reading and writing areas' })).toBeInTheDocument()
})

it('the panel shows the last answers at the current level', () => {
  render(<MixPanel mix={view()} onChange={() => {}} />)
  const pips = within(screen.getByRole('region', { name: 'Math: Geometry and Trigonometry' })).getAllByTestId('pip')
  expect(pips.map(p => p.getAttribute('data-result'))).toEqual(['right', 'wrong', 'none', 'none', 'none'])
})

it('the panel says so when a section is mastered, and offers to change areas', () => {
  const done = view()
  done.sections[0] = { ...done.sections[0], current: null, mastered: true, levels: ['easy', 'medium', 'hard'].map(l => level(l, 'done', [true, true, true, true, true])) }
  const onChange = vi.fn()
  render(<MixPanel mix={done} onChange={onChange} />)
  expect(within(screen.getByRole('region', { name: 'Math: Geometry and Trigonometry' })).getByText(/Mastered/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Change areas' }))
  expect(onChange).toHaveBeenCalled()
})

it('the panel has no area tabs, skip button or area tests', () => {
  render(<MixPanel mix={view()} onChange={() => {}} />)
  expect(screen.queryByRole('button', { name: /Skip/ })).toBeNull()
  expect(screen.queryByText(/Area test/)).toBeNull()
  expect(screen.queryByRole('group', { name: 'Areas' })).toBeNull()
})

it('a mixed session alternates math and English questions from the chosen areas', async () => {
  api.next.mockResolvedValueOnce({ ...question, id: 'm1' }).mockResolvedValueOnce({ ...question, id: 'r1' }).mockResolvedValueOnce({ ...question, id: 'm2' })
  const mix = { math: 'geometry-and-trigonometry', rw: 'craft-and-structure' }
  render(<PracticeSession mode="practice" mix={mix} />)
  await screen.findByText(/option A/)
  const go = async () => {
    fireEvent.click(screen.getByLabelText(/option A/))
    fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
    await screen.findByText('Correct')
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Next question' }))
    })
  }
  await go()
  await waitFor(() => expect(api.next).toHaveBeenCalledTimes(2))
  await screen.findByText(/option A/)
  await go()
  await waitFor(() => expect(api.next).toHaveBeenCalledTimes(3))
  await waitFor(() => expect(screen.queryByText('Correct')).toBeNull())      // the third question has loaded
  expect(api.next.mock.calls.map(c => c[0].section)).toEqual(['math', 'rw', 'math'])
  expect(api.next.mock.calls.every(c => c[0].mix.math === 'geometry-and-trigonometry' && c[0].mix.rw === 'craft-and-structure')).toBe(true)
})
