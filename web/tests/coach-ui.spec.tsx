import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ coach: vi.fn(), coachChat: vi.fn(), coachReset: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, ...api } }
})

import { CoachScreen } from '@/features/sat/coach/CoachScreen'

const rules = (over = {}) => ({ right: 4, window: 5, min_n: 5, hard_min: 3, summary: '4 of your last 5 right (at least 5 answers, 3 of them on medium or hard)', default: true, ...over })

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.coach.mockResolvedValue({ log: [], rules: rules() })
})

it('shows the current rule for finishing a unit and quick questions to ask', async () => {
  render(<CoachScreen />)
  expect(await screen.findByText(/4 of your last 5 right/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'What have I been getting wrong?' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: "I'm short on time: speed up my plan" })).toBeInTheDocument()
})

it('sends a message, shows the tutor\'s answer, and lists what it changed in the plan', async () => {
  api.coachChat.mockResolvedValue({
    reply: 'You keep missing Circles, 2:30 each.', changes: ['Study plan rule: finish an area with 3 of your last 4 right (was 4 of your last 5 right).'],
    log: [{ role: 'student', text: 'speed it up' }, { role: 'tutor', text: 'You keep missing Circles, 2:30 each.' }], rules: rules({ right: 3, window: 4, default: false, summary: '3 of your last 4 right' }),
  })
  render(<CoachScreen />)
  fireEvent.change(await screen.findByLabelText('Message to your tutor'), { target: { value: 'speed it up' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
  await waitFor(() => expect(api.coachChat).toHaveBeenCalledWith('speed it up'))
  expect(await screen.findByText('You keep missing Circles, 2:30 each.')).toBeInTheDocument()
  expect(screen.getByText(/finish an area with 3 of your last 4 right/)).toBeInTheDocument()
  expect(screen.getAllByText(/3 of your last 4 right/).length).toBeGreaterThan(0)
  expect(screen.getByRole('button', { name: 'Back to the standard rule' })).toBeInTheDocument()
})

it('can put the standard rule back', async () => {
  api.coach.mockResolvedValue({ log: [], rules: rules({ right: 3, window: 4, default: false, summary: '3 of your last 4 right' }) })
  api.coachReset.mockResolvedValue({ log: [], rules: rules() })
  render(<CoachScreen />)
  fireEvent.click(await screen.findByRole('button', { name: 'Back to the standard rule' }))
  await waitFor(() => expect(api.coachReset).toHaveBeenCalled())
  expect(await screen.findByText(/4 of your last 5 right/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Back to the standard rule' })).toBeNull()
})

it('a quick question sends itself', async () => {
  api.coachChat.mockResolvedValue({ reply: 'Circles.', changes: [], log: [], rules: rules() })
  render(<CoachScreen />)
  fireEvent.click(await screen.findByRole('button', { name: 'Where am I slowest?' }))
  await waitFor(() => expect(api.coachChat).toHaveBeenCalledWith('Where am I slowest?'))
})
