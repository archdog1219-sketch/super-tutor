'use client'

import React, { useCallback, useEffect, useState } from 'react'
import { SatApiError, satApi } from '../api'
import type { LlmView, ProviderId, ProviderInfo, Tier } from '../types'

const TIER_LABEL: Record<Tier, string> = { fast: 'Fast (explanations, hints)', balanced: 'Balanced (tutor chat)', deep: 'Deep (study plan, big PDFs)' }
const SOURCE_LABEL = { env: 'an environment variable', keychain: 'your computer’s keychain', file: 'a private file in the app folder' }
const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)

/** Choose the AI service, save its key safely, and check that it works. The key is never shown again after saving. */
export function ProviderSettings({ onChanged }: { onChanged?: (view: LlmView) => void }) {
  const [view, setView] = useState<LlmView | null>(null)
  const [keyText, setKeyText] = useState('')
  const [note, setNote] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [available, setAvailable] = useState<string[]>([])

  const apply = useCallback(
    (next: LlmView) => {
      setView(next)
      onChanged?.(next)
    },
    [onChanged]
  )
  useEffect(() => {
    void satApi.llm().then(apply).catch(e => setNote({ kind: 'error', text: message(e) }))
  }, [apply])

  if (!view) return <p className="text-sm">Loading…</p>
  const current = view.providers.find(p => p.id === view.provider) as ProviderInfo

  const run = async (work: () => Promise<void>) => {
    setBusy(true)
    setNote(null)
    try {
      await work()
    } catch (e) {
      setNote({ kind: 'error', text: message(e) })
    } finally {
      setBusy(false)
    }
  }
  const choose = (id: ProviderId) => run(async () => { setAvailable([]); apply(await satApi.saveLlm({ provider: id })) })
  const saveKey = () =>
    run(async () => {
      await satApi.saveKey(current.id, keyText)
      setKeyText('') // the page forgets it straight away
      apply(await satApi.llm())
      setNote({ kind: 'ok', text: 'Key saved.' })
    })
  const removeKey = () => run(async () => { await satApi.removeKey(current.id); apply(await satApi.llm()); setNote({ kind: 'ok', text: 'Key removed.' }) })
  const test = () => run(async () => { const r = await satApi.testLlm(current.id); setNote({ kind: 'ok', text: `Working. Replied using ${r.model}.` }) })
  const loadModels = () => run(async () => setAvailable((await satApi.llmModels(current.id)).models))
  const setModel = (tier: Tier, model: string) =>
    run(async () => apply(await satApi.saveLlm({ models: { [current.id]: { [tier]: model } } })))
  const pin = (on: boolean) => run(async () => apply(await satApi.saveLlm(on ? { pin_tier: 'fast' } : { clear_pin: true })))

  return (
    <div className="space-y-6">
      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="sr-only">AI service</legend>
        {view.providers.map(p => (
          <label
            key={p.id}
            className={`flex cursor-pointer gap-3 rounded-md border p-4 ${p.id === view.provider ? 'border-[var(--primary)] bg-[var(--primary-soft)]' : 'border-[var(--border)]'}`}
          >
            <input type="radio" name="provider" checked={p.id === view.provider} onChange={() => void choose(p.id)} className="mt-1" />
            <span>
              <span className="block font-medium">{p.label}</span>
              <span className="block text-sm text-[var(--muted-foreground)]">{p.key_help}</span>
              {p.needs_key && p.key.set && <span className="mt-1 block text-xs text-[var(--ok)]">Key saved ({p.key.hint})</span>}
            </span>
          </label>
        ))}
      </fieldset>

      {current.needs_key ? (
        <section className="space-y-3" aria-label={`${current.label} key`}>
          {current.key.set ? (
            <p className="text-sm">
              Your key ({current.key.hint}) is stored in {current.key.source ? SOURCE_LABEL[current.key.source] : 'the app'}.
              {current.key.source === 'file' && ' That file is not encrypted; only your user account can read it.'}
            </p>
          ) : null}
          <label className="block text-sm">
            <span className="mb-1 block font-medium">{current.key.set ? 'Replace the key' : 'API key'}</span>
            <input
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={keyText}
              onChange={e => setKeyText(e.target.value)}
              placeholder="Paste your key"
              className="w-full max-w-md rounded-md border border-[var(--border)] bg-transparent px-3 py-2"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy || !keyText.trim()} onClick={() => void saveKey()} className="rounded-md bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
              Save key
            </button>
            {current.key.set && current.key.source !== 'env' && (
              <button type="button" disabled={busy} onClick={() => void removeKey()} className="rounded-md border px-4 py-2 text-sm">
                Remove key
              </button>
            )}
          </div>
        </section>
      ) : (
        <p className="text-sm" role="status">{view.claude.detail}</p>
      )}

      <section className="space-y-3">
        <h2 className="text-base font-semibold">Models</h2>
        <p className="text-sm text-[var(--muted-foreground)]">Model names change often. Pick from the list or type the exact name.</p>
        {(['fast', 'balanced', 'deep'] as Tier[]).map(tier => (
          <label key={tier} className="block text-sm">
            <span className="mb-1 block font-medium">{TIER_LABEL[tier]}</span>
            <input
              key={`${current.id}-${tier}-${current.models[tier]}`}
              list={`models-${current.id}`}
              defaultValue={current.models[tier]}
              onBlur={e => e.target.value.trim() && e.target.value !== current.models[tier] && void setModel(tier, e.target.value.trim())}
              className="w-full max-w-md rounded-md border border-[var(--border)] bg-transparent px-3 py-2"
            />
          </label>
        ))}
        <datalist id={`models-${current.id}`}>{available.map(m => <option key={m} value={m} />)}</datalist>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy || (current.needs_key && !current.key.set)} onClick={() => void loadModels()} className="rounded-md border px-3 py-1.5 text-sm">
            Show available models
          </button>
          <button type="button" disabled={busy || (current.needs_key && !current.key.set)} onClick={() => void test()} className="rounded-md border px-3 py-1.5 text-sm">
            Test connection
          </button>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={view.pin_tier === 'fast'} onChange={e => void pin(e.target.checked)} />
          Always use the fast model (cheapest; skips the confirmation for big jobs)
        </label>
      </section>

      {note && (
        <p role={note.kind === 'error' ? 'alert' : 'status'} className={`rounded-md border p-3 text-sm ${note.kind === 'error' ? 'border-red-500/40 bg-red-500/10' : 'border-green-600/40 bg-green-600/10'}`}>
          {note.text}
        </p>
      )}
    </div>
  )
}
