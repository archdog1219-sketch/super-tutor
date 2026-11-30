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
  api.llm.mockResolvedValue({ helper: null })
  api.helperPresets.mockResolvedValue({ presets: [{ id: 'ollama', label: 'Ollama, on this computer', base_url: 'http://localhost:11434/v1', model: 'gemma3:4b', needs_key: false, help: 'Install Ollama first.' }] })
})

it('a preset fills in the helper, Save stores the key separately and then forgets it', async () => {
  api.saveKey.mockResolvedValue({})
  api.saveLlm.mockResolvedValue({ helper: { base_url: 'http://localhost:11434/v1', model: 'gemma3:4b', key: { set: true, source: 'file', hint: '…1234' } } })
  render(<HelperSettings />)
  fireEvent.change(await screen.findByLabelText('Start from'), { target: { value: 'ollama' } })
  fireEvent.change(screen.getByLabelText(/^Key/), { target: { value: 'sk-test-1234567890abcdef' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(api.saveLlm).toHaveBeenCalledWith({ helper: { base_url: 'http://localhost:11434/v1', model: 'gemma3:4b' } }))
  expect(api.saveKey).toHaveBeenCalledWith('helper', 'sk-test-1234567890abcdef')
  expect(await screen.findByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByLabelText(/^Key/)).toHaveValue('')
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
