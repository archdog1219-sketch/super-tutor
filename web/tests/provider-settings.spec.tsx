import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  llm: vi.fn(), saveLlm: vi.fn(), saveKey: vi.fn(), removeKey: vi.fn(), testLlm: vi.fn(), llmModels: vi.fn(),
}))
vi.mock('@/features/sat/api', async () => {
  const actual = await vi.importActual<typeof import('@/features/sat/api')>('@/features/sat/api')
  return { ...actual, satApi: api }
})

import { SatApiError } from '@/features/sat/api'
import { ProviderSettings } from '@/features/sat/settings/ProviderSettings'

const KEY = 'sk-test-1234567890abcdefghijklmnop'
const provider = (id: string, over = {}) => ({
  id, label: `${id} label`, needs_key: id !== 'claude_code', key_help: `${id} help`,
  defaults: { fast: `${id}-f`, balanced: `${id}-b`, deep: `${id}-d` }, models: { fast: `${id}-f`, balanced: `${id}-b`, deep: `${id}-d` },
  key: { set: false, source: null, hint: null }, ...over,
})
const view = (over = {}) => ({
  found: ['claude_code'], recommended: 'claude_code', provider: 'claude_code', pin_tier: null, claude: { installed: true, logged_in: true, detail: 'Signed in to Claude Code.' },
  providers: [provider('claude_code'), provider('anthropic'), provider('openai'), provider('gemini')], ...over,
})

beforeEach(() => {
  Object.values(api).forEach(fn => fn.mockReset())
  api.llm.mockResolvedValue(view())
  api.llmModels.mockResolvedValue({ models: [] })
})

it('offers the four services and shows Claude Code status when no key is needed', async () => {
  render(<ProviderSettings />)
  expect(await screen.findByRole('radio', { name: /claude_code label/ })).toBeChecked()
  for (const id of ['anthropic', 'openai', 'gemini']) expect(screen.getByRole('radio', { name: new RegExp(`${id} label`) })).not.toBeChecked()
  expect(screen.getByText('Signed in to Claude Code.')).toBeInTheDocument()
  expect(screen.queryByLabelText('API key')).toBeNull()
})

it('choosing a service saves it', async () => {
  api.saveLlm.mockResolvedValue(view({ provider: 'openai' }))
  render(<ProviderSettings />)
  fireEvent.click(await screen.findByRole('radio', { name: /openai label/ }))
  await waitFor(() => expect(api.saveLlm).toHaveBeenCalledWith({ provider: 'openai' }))
  expect(await screen.findByLabelText('API key')).toBeInTheDocument()
})

it('the key box hides what is typed, and is cleared as soon as the key is saved', async () => {
  api.llm.mockResolvedValue(view({ provider: 'openai' }))
  api.saveKey.mockResolvedValue({ set: true, source: 'keychain', hint: '…mnop' })
  render(<ProviderSettings />)
  const box = (await screen.findByLabelText('API key')) as HTMLInputElement
  expect(box.type).toBe('password')
  fireEvent.change(box, { target: { value: KEY } })
  api.llm.mockResolvedValue(view({ provider: 'openai', providers: [provider('claude_code'), provider('anthropic'), provider('openai', { key: { set: true, source: 'keychain', hint: '…mnop' } }), provider('gemini')] }))
  fireEvent.click(screen.getByRole('button', { name: 'Save key' }))
  await waitFor(() => expect(api.saveKey).toHaveBeenCalledWith('openai', KEY))
  expect(await screen.findByText(/stored in your computer.s keychain/)).toBeInTheDocument()
  expect(document.body.innerHTML).not.toContain(KEY)
  expect((screen.getByLabelText('Replace the key') as HTMLInputElement).value).toBe('')
})

it('will not save an empty key', async () => {
  api.llm.mockResolvedValue(view({ provider: 'gemini' }))
  render(<ProviderSettings />)
  await screen.findByLabelText('API key')
  expect(screen.getByRole('button', { name: 'Save key' })).toBeDisabled()
})

it('warns when the key lives in a plain file, and offers to remove it', async () => {
  api.llm.mockResolvedValue(view({ provider: 'openai', providers: [provider('claude_code'), provider('anthropic'), provider('openai', { key: { set: true, source: 'file', hint: '…mnop' } }), provider('gemini')] }))
  render(<ProviderSettings />)
  expect(await screen.findByText(/not encrypted/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Remove key' })).toBeInTheDocument()
})

it('a key from an environment variable cannot be removed here', async () => {
  api.llm.mockResolvedValue(view({ provider: 'openai', providers: [provider('claude_code'), provider('anthropic'), provider('openai', { key: { set: true, source: 'env', hint: '…mnop' } }), provider('gemini')] }))
  render(<ProviderSettings />)
  await screen.findByText(/an environment variable/)
  expect(screen.queryByRole('button', { name: 'Remove key' })).toBeNull()
})

it('tests the connection and says which model answered, or why it failed', async () => {
  api.testLlm.mockResolvedValueOnce({ ok: true, model: 'claude-haiku-5-5' })
  render(<ProviderSettings />)
  fireEvent.click(await screen.findByRole('button', { name: 'Test connection' }))
  expect(await screen.findByText('Working. Replied using claude-haiku-5-5.')).toBeInTheDocument()
  api.testLlm.mockRejectedValueOnce(new SatApiError('invalid_key', 'OpenAI rejected the API key. Check it in Settings.', 503))
  fireEvent.click(screen.getByRole('button', { name: 'Test connection' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('rejected the API key')
})

it('model choices are drop-down lists, never free text', async () => {
  api.llmModels.mockResolvedValue({ models: ['claude_code-new'] })
  render(<ProviderSettings />)
  await screen.findByRole('radio', { name: /claude_code label/ })
  expect(screen.getAllByRole('combobox')).toHaveLength(3)
  expect(screen.queryByRole('textbox')).toBeNull()
  await waitFor(() => expect(api.llmModels).toHaveBeenCalledWith('claude_code'))
})

it('the lists hold the defaults plus the models the account can use, and picking one saves it', async () => {
  api.llmModels.mockResolvedValue({ models: ['claude_code-new'] })
  api.saveLlm.mockResolvedValue(view())
  render(<ProviderSettings />)
  const fast = (await screen.findByLabelText(/Fast/)) as HTMLSelectElement
  await waitFor(() => expect([...fast.options].map(o => o.value)).toContain('claude_code-new'))
  expect([...fast.options].map(o => o.value)).toEqual(expect.arrayContaining(['claude_code-f', 'claude_code-b', 'claude_code-d']))
  fireEvent.change(fast, { target: { value: 'claude_code-new' } })
  await waitFor(() => expect(api.saveLlm).toHaveBeenCalledWith({ models: { claude_code: { fast: 'claude_code-new' } } }))
})

it('does not try to list models before a key is saved', async () => {
  api.llm.mockResolvedValue(view({ provider: 'openai' }))
  render(<ProviderSettings />)
  await screen.findByLabelText('API key')
  expect(screen.getByText('Save your key to see the models it can use.')).toBeInTheDocument()
  expect(api.llmModels).not.toHaveBeenCalled()
})

it('pins the fast model for everything when asked', async () => {
  api.saveLlm.mockResolvedValue(view({ pin_tier: 'fast' }))
  render(<ProviderSettings />)
  fireEvent.click(await screen.findByRole('checkbox', { name: /Always use the fast model/ }))
  await waitFor(() => expect(api.saveLlm).toHaveBeenCalledWith({ pin_tier: 'fast' }))
})

it('says what it found on this computer', async () => {
  api.llm.mockResolvedValue(view({ found: ['claude_code', 'gemini'] }))
  render(<ProviderSettings />)
  expect(await screen.findByText(/Found on this computer: claude_code label, gemini label\. Use “Test connection” to check which ones work/)).toBeInTheDocument()
})

it('points a student with nothing set up to the free Gemini key', async () => {
  api.llm.mockResolvedValue(view({ found: [], recommended: null }))
  render(<ProviderSettings />)
  expect(await screen.findByText(/No AI sign-in found yet/)).toBeInTheDocument()
  expect(screen.getByText(/aistudio\.google\.com/)).toBeInTheDocument()
})


it('a ChatGPT or Grok subscription shows its own sign-in status and asks for no key', async () => {
  api.llm.mockResolvedValue(view({
    provider: 'chatgpt_cli',
    providers: [provider('claude_code'), { ...provider('chatgpt_cli'), needs_key: false }, provider('anthropic')],
    subscriptions: { chatgpt_cli: { installed: true, logged_in: false, detail: 'Not signed in. Run `codex login` in a terminal.' } },
  } as never))
  render(<ProviderSettings />)
  expect(await screen.findByText(/Run `codex login` in a terminal\./)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Save key' })).toBeNull()
})
