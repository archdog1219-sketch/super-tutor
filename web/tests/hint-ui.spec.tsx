import React from 'react'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  next: vi.fn(),
  answer: vi.fn(),
  hint: vi.fn(),
  setFlag: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
vi.mock('next/navigation', () => ({ usePathname: () => '/practice/' }))
vi.mock('@/lib/otto', () => ({ paint: vi.fn(), paintRagdoll: vi.fn() }))

import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import { Mascot } from '@/components/Mascot'
import { resetTutorPresence } from '@/lib/tutorPresence'

const question = {
  id: 'q1', skill_id: 'linear-functions', kind: 'mcq' as const, difficulty: 'easy' as const,
  stem_latex: 'Solve $x+1=2$.',
  choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })),
}

beforeEach(() => {
  resetTutorPresence()
  localStorage.clear()
  Object.values(api).forEach(fn => fn.mockReset())
  api.next.mockResolvedValue(question)
  api.setFlag.mockResolvedValue({ flagged: true })
  let n = 0
  api.hint.mockImplementation(async () => {
    n += 1
    return { text: `nudge ${n}`, model: 'haiku', hints_used: n, still_learning: n > 3 }
  })
})

const ask = (text: string) => {
  fireEvent.change(screen.getByLabelText('Ask the tutor for a hint'), { target: { value: text } })
  fireEvent.click(screen.getByRole('button', { name: 'Send' }))
}

it('has no chat open to begin with, and the Hint button opens one beside the question', async () => {
  render(<PracticeSession mode="practice" />)
  await screen.findByText(/option A/)
  expect(screen.queryByLabelText('Hint tutor')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /^Hint/ }))
  expect(screen.getByLabelText('Hint tutor')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Hint' })).toBeInTheDocument() // titled apart from the top-bar Tutor window
  expect(screen.getByText(/I won.t give the answer away/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Close hint tutor' }))
  expect(screen.queryByLabelText('Hint tutor')).toBeNull()
})

it('shows the thinking graphic while the tutor works, then the hint, and sends what the student is leaning towards', async () => {
  let release: (v: unknown) => void = () => undefined
  api.hint.mockImplementationOnce(() => new Promise(r => (release = r)))
  render(<PracticeSession mode="practice" />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByLabelText(/option C/))
  fireEvent.click(screen.getByRole('button', { name: /^Hint/ }))
  ask('Where do I start?')
  expect(await screen.findByLabelText(/Thinking/)).toBeInTheDocument()
  expect(api.hint).toHaveBeenCalledWith(expect.objectContaining({ question_id: 'q1', message: 'Where do I start?', picked: 'C', history: [] }))
  await act(async () => release({ text: 'Undo the plus first.', model: 'haiku', hints_used: 1, still_learning: false }))
  expect(await screen.findByText(/Undo the plus first/)).toBeInTheDocument()
  expect(screen.queryByLabelText(/Thinking/)).toBeNull()
  expect(screen.getByRole('button', { name: /Hint \(1 of 3\)/ })).toBeInTheDocument()
})

it('marks the question Still learning after more than three hints, and not before', async () => {
  render(<PracticeSession mode="practice" />)
  await screen.findByText(/option A/)
  fireEvent.click(screen.getByRole('button', { name: /^Hint/ }))
  for (let i = 1; i <= 3; i++) {
    ask(`hint ${i}`)
    await screen.findByText(`nudge ${i}`)
  }
  expect(screen.queryAllByText('Still learning')).toHaveLength(0)
  ask('hint 4')
  await screen.findByText('nudge 4')
  expect((await screen.findAllByText('Still learning')).length).toBeGreaterThan(0)
  expect(screen.getByText(/more than 3 hints/)).toBeInTheDocument()
})

it('the octopus appears only while the tutor chat is open', async () => {
  render(
    <>
      <Mascot />
      <PracticeSession mode="practice" />
    </>
  )
  await screen.findByText(/option A/)
  expect(screen.queryByTestId('otto')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /^Hint/ }))
  await waitFor(() => expect(screen.getByTestId('otto')).toBeInTheDocument())
  fireEvent.click(screen.getByRole('button', { name: 'Close hint tutor' }))
  await waitFor(() => expect(screen.queryByTestId('otto')).toBeNull())
})

it('the theme toggle flips the page between light and dark and remembers it', async () => {
  const { ThemeToggle, THEME_KEY } = await import('@/components/ThemeToggle')
  document.documentElement.dataset.theme = 'light'
  render(<ThemeToggle />)
  fireEvent.click(screen.getByRole('button', { name: 'Switch to dark mode' }))
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(localStorage.getItem(THEME_KEY)).toBe('dark')
  fireEvent.click(screen.getByRole('button', { name: 'Switch to light mode' }))
  expect(document.documentElement.dataset.theme).toBe('light')
})
