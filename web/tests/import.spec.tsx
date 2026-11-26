import React from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  handoffPrompt: vi.fn(), previewHistory: vi.fn(), commitHistory: vi.fn(), diagnostic: vi.fn(), diagnosticSubmit: vi.fn(), skillMap: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})

import ImportPage from '@/app/import/page'
import DiagnosticPage from '@/app/diagnostic/page'
import { HistoryImport } from '@/features/sat/import/HistoryImport'
import { SkillMapView } from '@/features/sat/home/SkillMapView'

const good = { ok: true, errors: [], fix_prompt: null, preview: { total: 120, tests: 3, misses: 18, unmapped_skills: 2, missing_fields: ['time_seconds'], skipped: 0 } }

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.handoffPrompt.mockResolvedValue({ prompt: 'PROMPT for the practice test' })
  api.previewHistory.mockResolvedValue(good)
  api.commitHistory.mockResolvedValue({ inserted: 120 })
  Object.assign(navigator, { clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } })
})

it('the import page offers a practice test, a prep course, and the in-app diagnostic', async () => {
  render(<ImportPage />)
  expect(screen.getByRole('button', { name: /I took a practice test/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /I use a prep course or app/ })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Take a diagnostic here/ })).toHaveAttribute('href', '/diagnostic')
})

it('choosing a practice test shows the steps for it', async () => {
  render(<ImportPage />)
  fireEvent.click(screen.getByRole('button', { name: /I took a practice test/ }))
  await screen.findByDisplayValue(/PROMPT for the practice test/)
  expect(api.handoffPrompt).toHaveBeenCalledWith('practice_test')
  fireEvent.click(screen.getByRole('button', { name: /I use a prep course or app/ }))
  await waitFor(() => expect(api.handoffPrompt).toHaveBeenCalledWith('prep_course'))
})

it('copies the prompt', async () => {
  render(<HistoryImport source="practice_test" />)
  await screen.findByDisplayValue(/PROMPT/)
  fireEvent.click(screen.getByRole('button', { name: 'Copy the prompt' }))
  await waitFor(() => expect(navigator.clipboard.writeText).toHaveBeenCalledWith('PROMPT for the practice test'))
  expect(await screen.findByText('Copied')).toBeInTheDocument()
})

it('checks the pasted reply, shows what it found, then imports it', async () => {
  const onDone = vi.fn()
  render(<HistoryImport source="practice_test" onDone={onDone} />)
  await screen.findByDisplayValue(/PROMPT/)
  const check = screen.getByRole('button', { name: 'Check it' })
  expect(check).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Paste the reply here'), { target: { value: '{"schema":"sat-history/v1"}' } })
  fireEvent.click(check)
  expect(await screen.findByText(/Found 120 answers from 3 tests/)).toBeInTheDocument()
  expect(api.previewHistory).toHaveBeenCalledWith('{"schema":"sat-history/v1"}')
  expect(screen.getByText(/18 wrong/)).toBeInTheDocument()
  expect(screen.getByText(/2 skills couldn't be matched/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Import 120 answers' }))
  expect(await screen.findByText(/Added 120 answers/)).toBeInTheDocument()
  expect(api.commitHistory).toHaveBeenCalledWith('{"schema":"sat-history/v1"}')
  expect(onDone).toHaveBeenCalled()
  expect(screen.getByRole('link', { name: 'See my plan' })).toHaveAttribute('href', '/plan')
})

it('says when nothing new was added', async () => {
  api.commitHistory.mockResolvedValue({ inserted: 0 })
  render(<HistoryImport source="prep_course" />)
  await screen.findByDisplayValue(/PROMPT/)
  fireEvent.change(screen.getByLabelText('Paste the reply here'), { target: { value: 'x' } })
  fireEvent.click(screen.getByRole('button', { name: 'Check it' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Import 120 answers' }))
  expect(await screen.findByText(/already in the app/)).toBeInTheDocument()
})

it('explains a reply it cannot read and offers a message to send back to the AI', async () => {
  api.previewHistory.mockResolvedValue({ ok: false, preview: null, errors: ['attempts[4]: correct field required'], fix_prompt: 'Fix these: attempts[4]' })
  render(<HistoryImport source="practice_test" />)
  await screen.findByDisplayValue(/PROMPT/)
  fireEvent.change(screen.getByLabelText('Paste the reply here'), { target: { value: 'oops' } })
  fireEvent.click(screen.getByRole('button', { name: 'Check it' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('attempts[4]: correct field required')
  expect(screen.queryByRole('button', { name: /^Import/ })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Copy a message to send back' }))
  await waitFor(() => expect(navigator.clipboard.writeText).toHaveBeenCalledWith('Fix these: attempts[4]'))
})

// ---- diagnostic -----------------------------------------------------------------------------------------------

const dq = (id: string) => ({ id, skill_id: 'x', kind: 'mcq' as const, difficulty: 'easy' as const, stem_latex: `Stem ${id}`, choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: `option ${label}` })) })

it('the diagnostic explains itself before starting and asks nothing until then', async () => {
  api.diagnostic.mockResolvedValue({ questions: [dq('d1'), dq('d2')], missing_skills: [] })
  render(<DiagnosticPage />)
  expect(await screen.findByText(/no feedback until the end/i)).toBeInTheDocument()
  expect(screen.getByText(/2 questions/)).toBeInTheDocument()
  expect(screen.queryByText('Stem d1')).toBeNull()
})

it('runs the diagnostic without feedback, then shows a report by area', async () => {
  api.diagnostic.mockResolvedValue({ questions: [dq('d1'), dq('d2')], missing_skills: [] })
  api.diagnosticSubmit.mockResolvedValue({
    correct: 1, n: 2, results: [{ question_id: 'd1', correct: true, correct_answer: 'A' }, { question_id: 'd2', correct: false, correct_answer: 'B' }],
    areas: [{ id: 'algebra', name: 'Algebra', section: 'math', correct: 1, n: 1 }, { id: 'craft-and-structure', name: 'Craft and Structure', section: 'rw', correct: 0, n: 1 }],
  })
  render(<DiagnosticPage />)
  fireEvent.click(await screen.findByRole('button', { name: 'Start the diagnostic' }))
  await screen.findByText('Stem d1')
  expect(screen.getByText('Question 1 of 2')).toBeInTheDocument()
  fireEvent.click(screen.getByLabelText(/option A/))
  fireEvent.click(screen.getByRole('button', { name: 'Next' }))
  await screen.findByText('Stem d2')
  expect(screen.queryByText('Correct')).toBeNull()                       // never told how they did mid-test
  fireEvent.click(screen.getByLabelText(/option C/))
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Finish' })) })
  expect(await screen.findByText('1 of 2 correct')).toBeInTheDocument()
  expect(api.diagnosticSubmit).toHaveBeenCalledWith([expect.objectContaining({ question_id: 'd1', answer: 'A' }), expect.objectContaining({ question_id: 'd2', answer: 'C' })])
  const algebra = screen.getByText('Algebra').closest('li')!
  expect(within(algebra).getByText('1 of 1')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'See my plan' })).toHaveAttribute('href', '/plan')
  expect(screen.getByRole('link', { name: 'Start practicing' })).toHaveAttribute('href', '/practice')
})

it('tells the student when there are no questions to build a diagnostic from', async () => {
  api.diagnostic.mockResolvedValue({ questions: [], missing_skills: [] })
  render(<DiagnosticPage />)
  expect(await screen.findByText(/no questions yet/i)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Question bank/ })).toHaveAttribute('href', '/bank')
})

// ---- the "no data" hint -----------------------------------------------------------------------------------------

const row = (id: string, n: number) => ({ id, name: id, domain: 'Algebra', accuracy: 0.5, confidence: 0, n })

it('when no skill has data yet, the skill map points to the import page and the diagnostic', async () => {
  api.skillMap.mockResolvedValue({ skills: [row('a', 0), row('b', 0)] })
  render(<SkillMapView />)
  expect(await screen.findByText(/No results yet/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Add your results' })).toHaveAttribute('href', '/import')
  expect(screen.getByRole('link', { name: 'Take a diagnostic' })).toHaveAttribute('href', '/diagnostic')
})

it('once there is data the hint goes away', async () => {
  api.skillMap.mockResolvedValue({ skills: [row('a', 4), row('b', 0)] })
  render(<SkillMapView />)
  await screen.findByText('50%')
  expect(screen.queryByText(/No results yet/)).toBeNull()
})
