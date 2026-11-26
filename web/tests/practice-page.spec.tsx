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
  fireEvent.click(await screen.findByRole('button', { name: /A mix of both/ }))
  expect(await screen.findByRole('radiogroup', { name: 'Math area' })).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Areas' })).toBeNull()
  expect(api.next).not.toHaveBeenCalled()                       // no question until they choose
})

it('choosing areas starts the ladder and asks for a math question first, from those areas', async () => {
  render(<PracticePage />)
  fireEvent.click(await screen.findByRole('button', { name: /A mix of both/ }))
  await screen.findByRole('radio', { name: 'Algebra' })
  fireEvent.click(screen.getByRole('radio', { name: 'Algebra' }))
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Start practicing' }))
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
  fireEvent.click(await screen.findByRole('button', { name: /A mix of both/ }))
  await screen.findByRole('radio', { name: 'Algebra' })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Start practicing' }))
  })
  await screen.findByText(/option A/)
  fireEvent.click(await screen.findByRole('button', { name: 'Change areas' }))
  expect(await screen.findByRole('radiogroup', { name: 'Math area' })).toBeInTheDocument()
})

it('math-only practice asks for just a math area, then drills math only, with no roadmap or skip', async () => {
  query = 'section=math'
  render(<PracticePage />)
  expect(await screen.findByRole('radiogroup', { name: 'Math area' })).toBeInTheDocument()
  expect(screen.queryByRole('radiogroup', { name: 'English area' })).toBeNull()
  await screen.findByRole('radio', { name: 'Algebra' })
  fireEvent.click(screen.getByRole('radio', { name: 'Algebra' }))
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Start practicing' }))
  })
  await screen.findByText(/option A/)
  expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ section: 'math' }))
  expect(screen.queryByRole('region', { name: /English/ })).toBeNull()
  expect(screen.queryByRole('group', { name: 'Areas' })).toBeNull()
  expect(screen.queryByRole('button', { name: /Skip/ })).toBeNull()
})

it('English-only practice only ever asks for English questions', async () => {
  query = 'section=rw'
  render(<PracticePage />)
  await screen.findByRole('radiogroup', { name: 'English area' })
  expect(screen.queryByRole('radiogroup', { name: 'Math area' })).toBeNull()
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Start practicing' }))
  })
  await screen.findByText(/option A/)
  expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ section: 'rw' }))
})

it('opens on three plain choices and says nothing here changes the study plan', async () => {
  render(<PracticePage />)
  for (const name of [/^Math/, /Reading and writing/, /A mix of both/]) expect(await screen.findByRole('button', { name })).toBeInTheDocument()
  expect(screen.getByText(/Nothing here changes your study plan/)).toBeInTheDocument()
})
