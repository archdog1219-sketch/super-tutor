import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const params = vi.hoisted(() => ({ current: new URLSearchParams('') }))
vi.mock('next/navigation', async () => {
  const React = await import('react')
  // Next's own useSearchParams is a real React hook, and the crash only happens when a page returns early after calling one
  return { usePathname: () => '/practice/', useSearchParams: () => React.useMemo(() => params.current, [params.current]), useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }
})
const api = vi.hoisted(() => ({ next: vi.fn(), getSet: vi.fn(), mix: vi.fn(), tutorLog: vi.fn(), desmosConfig: vi.fn(), answer: vi.fn(), setFlag: vi.fn(), resumeGet: vi.fn(), resumeSave: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, ...api } }
})

import PracticePage from '@/app/practice/page'

const question = { id: 'q1', skill_id: 'circles', kind: 'mcq', difficulty: 'hard', section: 'math', stem_latex: 'Stem one', choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) }

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.next.mockResolvedValue(question)
  api.getSet.mockResolvedValue({ id: 'set-1', title: 'Hard Circles', count: 3 })
  api.resumeGet.mockResolvedValue({ question: null, state: {} })
  api.resumeSave.mockResolvedValue({ ok: true })
  params.current = new URLSearchParams('')
})

it('opens a set from the same page that shows the chooser, without crashing, and asks only for that set', async () => {
  const { rerender } = render(<PracticePage />)
  expect(await screen.findByText(/Practice whatever you like/)).toBeInTheDocument()
  params.current = new URLSearchParams('set=set-1')          // the tutor's "Practice this set" button changes the address while the page is open
  rerender(<PracticePage />)
  expect(await screen.findByRole('heading', { name: 'Hard Circles' })).toBeInTheDocument()
  await screen.findByText(/option A/)
  expect(api.next).toHaveBeenCalledWith(expect.objectContaining({ set_id: 'set-1' }))
  params.current = new URLSearchParams('')                    // and back again
  rerender(<PracticePage />)
  await waitFor(() => expect(screen.getByText(/Practice whatever you like/)).toBeInTheDocument())
})

it('says so when a set is no longer saved', async () => {
  api.getSet.mockRejectedValue(new Error('gone'))
  params.current = new URLSearchParams('set=set-gone')
  render(<PracticePage />)
  expect(await screen.findByRole('alert')).toHaveTextContent(/isn.t saved any more/)
})
