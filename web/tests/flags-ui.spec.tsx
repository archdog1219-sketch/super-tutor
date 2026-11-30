import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ setFlag: vi.fn(), flags: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, ...api } }
})
import { QuestionCard } from '@/features/sat/practice/QuestionCard'
import { FlaggedScreen } from '@/features/sat/review/FlaggedScreen'

const q = (id: string, over = {}) => ({ id, skill_id: 's', kind: 'mcq', difficulty: 'easy', stem_latex: `Stem ${id}`, choices: [{ label: 'A', text_latex: 'a' }, { label: 'B', text_latex: 'b' }], ...over }) as never

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.setFlag.mockResolvedValue({ flagged: true })
  window.localStorage.clear()
})

it('turning on eliminate stays on for the next question', () => {
  const { unmount } = render(<QuestionCard question={q('1')} onSubmit={() => undefined} />)
  const btn = () => screen.getByRole('button', { name: 'Eliminate answers' })
  expect(btn()).toHaveAttribute('aria-pressed', 'false')
  fireEvent.click(btn())
  expect(btn()).toHaveAttribute('aria-pressed', 'true')
  unmount()
  render(<QuestionCard key="2" question={q('2')} onSubmit={() => undefined} />)
  expect(btn()).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(btn())
  expect(btn()).toHaveAttribute('aria-pressed', 'false')
})

it('flagging a question is saved, and a flagged question starts flagged', () => {
  const { rerender } = render(<QuestionCard question={q('1')} onSubmit={() => undefined} />)
  fireEvent.click(screen.getByRole('button', { name: 'Flag for later' }))
  expect(api.setFlag).toHaveBeenCalledWith('1', true)
  expect(screen.getByRole('button', { name: 'Flagged' })).toHaveAttribute('aria-pressed', 'true')
  rerender(<QuestionCard key="9" question={q('9', { flagged: true })} onSubmit={() => undefined} />)
  expect(screen.getByRole('button', { name: 'Flagged' })).toBeInTheDocument()
})

it('the flagged page lists them, reveals the answer on request and removes a flag', async () => {
  api.flags.mockResolvedValue({ items: [{ question: q('1'), correct_answer: 'B', skill_name: 'Linear functions' }] })
  render(<FlaggedScreen />)
  expect(await screen.findByText('Stem 1')).toBeInTheDocument()
  expect(screen.queryByText(/Correct answer/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Show the answer' }))
  expect(screen.getByText('Correct answer: B')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Remove flag' }))
  await waitFor(() => expect(api.setFlag).toHaveBeenCalledWith('1', false))
  expect(await screen.findByText(/Nothing flagged yet/)).toBeInTheDocument()
})
