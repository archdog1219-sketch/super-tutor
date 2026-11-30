import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ gameplan: vi.fn(), gameplanExplain: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, ...api } }
})
import { GameplanScreen } from '@/features/sat/gameplan/GameplanScreen'

const plan = {
  ready: true, answers_used: 30, message: null,
  budget: { rw: { minutes: 32, questions: 27, per_question: 71 }, math: { minutes: 35, questions: 22, per_question: 95 } },
  rw: {
    order: [
      { step: 1, name: 'Standard English Conventions', questions: 'about 16 to 22', why: '90% right, 0:40 on average' },
      { step: 2, name: 'Craft and Structure', questions: 'about 1 to 8', why: '50% right, 1:50 on average' },
    ],
    areas: [], leave_for_last: ['Craft and Structure'], notes: ['Leave Craft and Structure (questions about 1 to 8) for the end.'], move_on_at: 107,
  },
  math: { kinds: [], grab: [], park: [], notes: ['Go in order and flag the rest.'], move_on_at: 134 },
}
beforeEach(() => Object.values(api).forEach(fn => fn.mockReset()))

it('builds the plan from practice data and shows where to jump to', async () => {
  api.gameplan.mockResolvedValue(plan)
  render(<GameplanScreen />)
  fireEvent.click(screen.getByRole('button', { name: 'Build my test day plan' }))
  expect(await screen.findByText(/1\. Standard English Conventions/)).toBeInTheDocument()
  expect(screen.getByText(/questions about 16 to 22/)).toBeInTheDocument()
  expect(screen.getByText(/Leave Craft and Structure \(questions about 1 to 8\)/)).toBeInTheDocument()
})

it('asks the tutor to write it up and shows the answer', async () => {
  api.gameplan.mockResolvedValue(plan)
  api.gameplanExplain.mockResolvedValue({ text: 'Start with grammar at 16 to 22.' })
  render(<GameplanScreen />)
  fireEvent.click(screen.getByRole('button', { name: 'Build my test day plan' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Ask my tutor to write it up' }))
  expect(await screen.findByText('Start with grammar at 16 to 22.')).toBeInTheDocument()
})

it('with too little practice it says what is needed instead of guessing', async () => {
  api.gameplan.mockResolvedValue({ ...plan, ready: false, message: 'Answer a few more questions with the timer on.' })
  render(<GameplanScreen />)
  fireEvent.click(screen.getByRole('button', { name: 'Build my test day plan' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Answer a few more questions')
  expect(screen.queryByRole('button', { name: 'Ask my tutor to write it up' })).toBeNull()
})
