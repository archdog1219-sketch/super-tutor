import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

let query = ''
vi.mock('next/navigation', () => ({ useSearchParams: () => new URLSearchParams(query), usePathname: () => '/practice/' }))

const api = vi.hoisted(() => ({
  next: vi.fn(), answer: vi.fn(), explain: vi.fn(), chat: vi.fn(), tagMistake: vi.fn(), mastery: vi.fn(), mix: vi.fn(),
  skipDomain: vi.fn(), unskipDomain: vi.fn(), profile: vi.fn(), updateProfile: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})

import PracticePage from '@/app/practice/page'

const mixView = {
  needed: 4, window: 5,
  sections: [
    { section: 'math', area: 'algebra', name: 'Algebra', current: 'easy', mastered: false, levels: ['easy', 'medium', 'hard'].map((l, i) => ({ level: l, status: i ? 'todo' : 'current', recent: [], n: 0, correct: 0 })) },
    { section: 'rw', area: 'random', name: 'All reading and writing areas', current: 'easy', mastered: false, levels: ['easy', 'medium', 'hard'].map((l, i) => ({ level: l, status: i ? 'todo' : 'current', recent: [], n: 0, correct: 0 })) },
  ],
}
const domains = [['algebra', 'Algebra', 'math'], ['craft-and-structure', 'Craft and Structure', 'rw']].map(([id, name, section]) => ({ id, name, section, status: 'new', current_skill: null, items: [] }))

beforeEach(() => {
  query = ''
  Object.values(api).forEach(fn => fn.mockReset())
  api.mastery.mockResolvedValue({ track: 'mixed', current: null, course_percent: 0, skill_needed: 4, skill_window: 5, domains })
  api.mix.mockResolvedValue(mixView)
  api.profile.mockResolvedValue({ tutor_style: 'coach', styles: { coach: { label: 'Coach', blurb: '' } } })
  api.next.mockResolvedValue({ id: 'q1', skill_id: 'x', kind: 'mcq', difficulty: 'easy', stem_latex: 'Solve.', choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })
})

it('"Practice a mix" opens the area chooser first, with none of the roadmap above it', async () => {
  render(<PracticePage />)
  fireEvent.click(await screen.findByRole('button', { name: /Practice a mix/ }))
  expect(await screen.findByRole('radiogroup', { name: 'Math area' })).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Areas' })).toBeNull()
  expect(api.next).not.toHaveBeenCalled()                       // no question until they choose
})

it('choosing areas starts the ladder and asks for a math question first, from those areas', async () => {
  render(<PracticePage />)
  fireEvent.click(await screen.findByRole('button', { name: /Practice a mix/ }))
  await screen.findByRole('radio', { name: 'Algebra' })
  fireEvent.click(screen.getByRole('radio', { name: 'Algebra' }))
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Start mixed practice' }))
  })
  await screen.findByText(/option A/)
  expect(api.mix).toHaveBeenCalledWith({ math: 'algebra', rw: 'random' })
  expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ section: 'math', mix: { math: 'algebra', rw: 'random' } }))
  const panel = await screen.findByRole('region', { name: 'Math: Algebra' })
  expect(within(panel).getByText(/Finish Easy/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Skip/ })).toBeNull()
})

it('"Change areas" returns to the chooser', async () => {
  render(<PracticePage />)
  fireEvent.click(await screen.findByRole('button', { name: /Practice a mix/ }))
  await screen.findByRole('radio', { name: 'Algebra' })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Start mixed practice' }))
  })
  await screen.findByText(/option A/)
  fireEvent.click(await screen.findByRole('button', { name: 'Change areas' }))
  expect(await screen.findByRole('radiogroup', { name: 'Math area' })).toBeInTheDocument()
})

it('math-only practice still shows the area-by-area roadmap, not the ladder', async () => {
  query = 'section=math'
  api.mastery.mockResolvedValue({ track: 'math', current: 'algebra', course_percent: 0, skill_needed: 4, skill_window: 5, domains: [{ ...domains[0], current_skill: 's1', items: [{ kind: 'skill', id: 's1', name: 'Linear', status: 'new', recent_correct: 0, recent_n: 0, recent: [], quiz_id: null }] }] })
  render(<PracticePage />)
  expect(await screen.findByRole('group', { name: 'Areas' })).toBeInTheDocument()
  expect(api.mix).not.toHaveBeenCalled()
  await screen.findByText(/option A/)
})
