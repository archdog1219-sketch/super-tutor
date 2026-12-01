import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ brain: vi.fn(), brainCourseNote: vi.fn(), brainNote: vi.fn(), brainAdd: vi.fn(), brainDelete: vi.fn(), brainYoutube: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: { ...actual.satApi, ...api } }
})
import { BrainScreen, cleanTranscript } from '@/features/sat/brain/BrainScreen'

const overview = () => ({
  course: [{ title: 'Percents', folder: 'Non-Desmos', chars: 100, skills: ['percentages'] }, { title: 'Regression', folder: 'Desmos', chars: 90, skills: [] }],
  mine: [{ id: 'n1', title: 'My video', skill_ids: [], source: 'file', added_at: 1, chars: 12 }],
  skills: [{ id: 'percentages', name: 'Percentages' }],
  memory: { answers: 10, accuracy: 0.7, weakest: [{ skill: 'Percentages', answers: 5, accuracy: 0.4 }], strongest: [], why_you_miss: {}, plan: { now: null, instructions: null }, asked_most: [{ skill: 'Percentages', times: 3 }], recent_questions: [], chat_messages: 4, sets: [], added_notes: [] },
})

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.brain.mockResolvedValue(overview())
})

it('lists course notes by folder, searches, and opens one with the skills that use it', async () => {
  api.brainCourseNote.mockResolvedValue({ title: 'Percents', text: 'Start times decimal = end' })
  render(<BrainScreen />)
  await screen.findByRole('button', { name: 'Percents' })
  fireEvent.change(screen.getByLabelText('Search course notes'), { target: { value: 'reg' } })
  expect(screen.queryByRole('button', { name: 'Percents' })).toBeNull()
  fireEvent.change(screen.getByLabelText('Search course notes'), { target: { value: '' } })
  fireEvent.click(screen.getByRole('button', { name: 'Percents' }))
  await screen.findByText(/Start times decimal/)
  expect(screen.getByText(/Used when you work on: Percentages/)).toBeInTheDocument()
})

it('saves an added note and shows what the tutor remembers', async () => {
  api.brainAdd.mockResolvedValue({ id: 'n2' })
  render(<BrainScreen />)
  await screen.findByRole('tab', { name: /My notes/ })
  fireEvent.click(screen.getByRole('tab', { name: /My notes/ }))
  expect(screen.getByRole('button', { name: 'Save note' })).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Note title'), { target: { value: 'Video' } })
  fireEvent.change(screen.getByLabelText('Note text'), { target: { value: 'Divide by the multiplier' } })
  fireEvent.change(screen.getByLabelText('Skill'), { target: { value: 'percentages' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save note' }))
  await waitFor(() => expect(api.brainAdd).toHaveBeenCalledWith({ title: 'Video', body: 'Divide by the multiplier', skill_ids: ['percentages'], source: 'pasted' }))
  fireEvent.click(screen.getByRole('tab', { name: 'What it remembers' }))
  expect(screen.getByText(/10 answers, 70% right/)).toBeInTheDocument()
  expect(screen.getByText('Percentages: 3 times')).toBeInTheDocument()
})

it('strips timestamps from caption files', () => {
  const vtt = 'WEBVTT\n\n1\n00:00:01.000 --> 00:00:03.000\n<c>Hello</c> there\n\n2\n00:00:03.000 --> 00:00:05.000\nsecond line'
  expect(cleanTranscript('talk.vtt', vtt)).toBe('Hello there second line')
  expect(cleanTranscript('notes.txt', '1\nkeep')).toBe('1\nkeep')
})

it('imports a YouTube video for the chosen skills', async () => {
  api.brainYoutube.mockResolvedValue({ id: 'n3' })
  render(<BrainScreen />)
  fireEvent.click(await screen.findByRole('tab', { name: /My notes/ }))
  const go = screen.getByRole('button', { name: 'Import video' })
  expect(go).toBeDisabled()
  fireEvent.change(screen.getByLabelText('YouTube link'), { target: { value: 'https://youtu.be/8QIaBXBsab8' } })
  expect(go).toBeDisabled()
  const select = screen.getByLabelText('Skills for this video') as HTMLSelectElement
  select.options[0].selected = true
  fireEvent.change(select)
  fireEvent.click(screen.getByRole('button', { name: 'Import video' }))
  await waitFor(() => expect(api.brainYoutube).toHaveBeenCalledWith({ url: 'https://youtu.be/8QIaBXBsab8', skill_ids: ['percentages'], title: undefined }))
})
