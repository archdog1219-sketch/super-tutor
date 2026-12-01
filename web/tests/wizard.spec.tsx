import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const push = vi.fn()
vi.mock('next/navigation', () => ({ useRouter: () => ({ push, replace: vi.fn() }) }))

const api = vi.hoisted(() => ({
  llm: vi.fn(), saveLlm: vi.fn(), saveKey: vi.fn(), removeKey: vi.fn(), testLlm: vi.fn(), llmModels: vi.fn(),
  updateProfile: vi.fn(), bankCounts: vi.fn(), startBankImport: vi.fn(), bankImportJob: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})

import { Wizard } from '@/features/sat/wizard/Wizard'

const provider = (id: string, over = {}) => ({
  id, label: id, needs_key: id !== 'claude_code', key_help: 'help', defaults: { fast: 'f', balanced: 'b', deep: 'd' },
  models: { fast: 'f', balanced: 'b', deep: 'd' }, key: { set: false, source: null, hint: null }, ...over,
})
const view = (over = {}) => ({
  found: ['claude_code'], recommended: 'claude_code', provider: 'claude_code', pin_tier: null, claude: { installed: true, logged_in: true, detail: 'Signed in to Claude Code.' },
  providers: [provider('claude_code'), provider('anthropic'), provider('openai'), provider('gemini')], ...over,
})

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  push.mockReset()
  api.llm.mockResolvedValue(view())
  api.bankCounts.mockResolvedValue({})
  api.llmModels.mockResolvedValue({ models: [] })
  api.updateProfile.mockResolvedValue({})
})

it('starts by choosing an AI, and a service that needs a key cannot continue without one', async () => {
  api.llm.mockResolvedValue(view({ provider: 'openai' }))
  render(<Wizard />)
  expect(await screen.findByText('Choose your AI')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled()
})

it('the Claude subscription needs no key, so Continue is ready and moves on to the questions', async () => {
  render(<Wizard />)
  await screen.findByText('Signed in to Claude Code.')
  fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
  expect(await screen.findByText('Your questions')).toBeInTheDocument()
})

it('says how many questions are already loaded, so a preloaded app does not look empty', async () => {
  api.bankCounts.mockResolvedValue({ a: 100, b: 20 })
  render(<Wizard />)
  await screen.findByText('Signed in to Claude Code.')
  fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
  expect(await screen.findByText(/120 questions are already loaded/)).toBeInTheDocument()
})

it('finishes setup and opens practice', async () => {
  render(<Wizard />)
  await screen.findByText('Signed in to Claude Code.')
  fireEvent.click(screen.getByRole('button', { name: 'Continue' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Start studying' }))
  await waitFor(() => expect(api.updateProfile).toHaveBeenCalledWith({ onboarded: true }))
  expect(push).toHaveBeenCalledWith('/practice')
})

it('does not let someone without Claude carry on as if the tutor will work, but they can skip', async () => {
  const claude = { installed: false, logged_in: false, detail: 'Claude Code is not installed.' }
  api.llm.mockResolvedValue(view({ found: [], recommended: null, claude }))
  render(<Wizard />)
  await screen.findByText('Claude Code is not installed.')
  expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Skip for now' }))
  expect(await screen.findByText('Your questions')).toBeInTheDocument()
})
