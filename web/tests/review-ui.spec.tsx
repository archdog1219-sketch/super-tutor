import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ reviewMissed: vi.fn(), reviewDone: vi.fn(), explain: vi.fn(), chat: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
vi.mock('next/dynamic', () => ({ default: () => () => null }))

import { ReviewScreen } from '@/features/sat/review/ReviewScreen'

const item = (id: string, reviewed = false) => ({
  question: { id, skill_id: 'circles', kind: 'mcq', difficulty: 'easy', stem_latex: `Stem ${id}`, choices: ['A', 'B'].map(label => ({ label, text_latex: `option ${label}` })) },
  your_answer: 'A', correct_answer: 'B', skill_name: 'Circles', reviewed,
})

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.explain.mockResolvedValue({ text: 'Square the radius.', model: 'haiku', cached: false })
  api.reviewDone.mockResolvedValue({ ok: true })
})

it('walks through each missed diagnostic question: your answer, the right one, and the tutor explaining', async () => {
  api.reviewMissed.mockResolvedValue({ items: [item('q1'), item('q2')], reviewed: 0, total: 2 })
  render(<ReviewScreen />)
  expect(await screen.findByText('Stem q1')).toBeInTheDocument()
  expect(screen.getByText('Question 1 of 2 that you missed in the diagnostic')).toBeInTheDocument()
  expect(screen.getByText(/You answered A/)).toBeInTheDocument()
  expect(screen.getByText('Correct answer: B')).toBeInTheDocument()
  expect(await screen.findByText(/Square the radius/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Next missed question' }))
  expect(await screen.findByText('Stem q2')).toBeInTheDocument()
  await waitFor(() => expect(api.reviewDone).toHaveBeenCalledWith('q1'))
  fireEvent.click(screen.getByRole('button', { name: 'Finish review' }))
  expect(await screen.findByText('Review finished')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Go to your study plan' })).toHaveAttribute('href', '/study')
})

it('starts with the questions not yet reviewed', async () => {
  api.reviewMissed.mockResolvedValue({ items: [item('q1', true), item('q2')], reviewed: 1, total: 2 })
  render(<ReviewScreen />)
  expect(await screen.findByText('Stem q2')).toBeInTheDocument()
  expect(screen.getByText('Question 1 of 1 that you missed in the diagnostic')).toBeInTheDocument()
})

it('with nothing missed it points to the diagnostic', async () => {
  api.reviewMissed.mockResolvedValue({ items: [], reviewed: 0, total: 0 })
  render(<ReviewScreen />)
  expect(await screen.findByRole('link', { name: 'Take the diagnostic' })).toHaveAttribute('href', '/diagnostic')
})
