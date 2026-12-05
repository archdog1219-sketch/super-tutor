import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ llm: vi.fn(), saveLlm: vi.fn(), saveKey: vi.fn(), helperPresets: vi.fn(), helperTest: vi.fn(), planStatus: vi.fn() }))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})
import { HelperSettings } from '@/features/sat/settings/HelperSettings'
import { PlanBanner } from '@/features/sat/PlanBanner'

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.llm.mockResolvedValue({ helpers: [] })
  api.helperPresets.mockResolvedValue({ presets: [{ id: 'ollama', label: 'Ollama, on this computer', base_url: 'http://localhost:11434/v1', model: 'gemma3:4b', needs_key: false, help: 'Install Ollama first.' }] })
})

it('a preset fills in the helper, Add to chain stores the key separately and then forgets it', async () => {
  api.saveKey.mockResolvedValue({})
  api.saveLlm.mockResolvedValue({ helpers: [{ id: 'ollama', base_url: 'http://localhost:11434/v1', model: 'gemma3:4b', key: { set: true, source: 'file', hint: '…1234' } }] })
  render(<HelperSettings />)
  fireEvent.change(await screen.findByLabelText('Start from'), { target: { value: 'ollama' } })
  fireEvent.change(screen.getByLabelText(/^Key/), { target: { value: 'sk-test-1234567890abcdef' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add to chain' }))
  await waitFor(() => expect(api.saveLlm).toHaveBeenCalledWith({ add_helper: { id: 'ollama', base_url: 'http://localhost:11434/v1', model: 'gemma3:4b', key: 'sk-test-1234567890abcdef' } }))
  expect(api.saveKey).not.toHaveBeenCalled()  // the key travels with the helper, saved only if the address is accepted
  expect(await screen.findByRole('status')).toHaveTextContent('Added')
  expect(screen.getByLabelText(/^Key/)).toHaveValue('')
})

it('several helpers show as a numbered chain, and each can be removed', async () => {
  api.llm.mockResolvedValue({
    helpers: [
      { id: 'groq', base_url: 'http://groq/v1', model: 'g1', key: { set: true, source: 'file', hint: '…aaaa' } },
      { id: 'ollama', base_url: 'http://localhost:11434/v1', model: 'gemma3:4b', key: { set: false, source: null, hint: null } },
    ],
  })
  api.saveLlm.mockResolvedValue({ helpers: [{ id: 'ollama', base_url: 'http://localhost:11434/v1', model: 'gemma3:4b', key: { set: false, source: null, hint: null } }] })
  render(<HelperSettings />)
  const items = await screen.findAllByRole('listitem')
  expect(items[0]).toHaveTextContent('1.')
  expect(items[0]).toHaveTextContent('g1')
  expect(items[1]).toHaveTextContent('2.')
  expect(items[1]).toHaveTextContent('gemma3:4b')
  fireEvent.click(screen.getAllByRole('button', { name: 'Remove' })[0])
  await waitFor(() => expect(api.saveLlm).toHaveBeenCalledWith({ remove_helper: 'groq' }))
})

it('a failing helper test shows the reason', async () => {
  api.helperTest.mockRejectedValue(new Error('The helper model could not be reached.'))
  render(<HelperSettings />)
  fireEvent.change(await screen.findByLabelText('Start from'), { target: { value: 'ollama' } })
  fireEvent.click(screen.getByRole('button', { name: 'Test it' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be reached')
})

it('the banner appears only when the plan has run out, and says what is happening', async () => {
  api.planStatus.mockResolvedValue({ limit_active: false, seconds_left: 0, helper_set: false })
  const { container, rerender } = render(<PlanBanner />)
  await waitFor(() => expect(api.planStatus).toHaveBeenCalled())
  expect(container).toBeEmptyDOMElement()
  api.planStatus.mockResolvedValue({ limit_active: true, seconds_left: 600, helper_set: true })
  rerender(<PlanBanner key="b" />)
  expect(await screen.findByRole('status')).toHaveTextContent('free helper model is answering')
})
