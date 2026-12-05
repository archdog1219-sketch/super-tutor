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

  const providerId = view?.provider
  const canList = view ? !view.providers.find(p => p.id === view.provider)?.needs_key || view.providers.find(p => p.id === view.provider)?.key.set : false
  useEffect(() => {
    setAvailable([])
    if (!providerId || !canList) return
    let live = true
    Promise.resolve(satApi.llmModels(providerId))
      .then(r => live && setAvailable(r?.models ?? []))
      .catch(() => undefined)
    return () => {
      live = false
    }
  }, [providerId, canList])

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
  const setModel = (tier: Tier, model: string) =>
    run(async () => apply(await satApi.saveLlm({ models: { [current.id]: { [tier]: model } } })))
  const pin = (on: boolean) => run(async () => apply(await satApi.saveLlm(on ? { pin_tier: 'fast' } : { clear_pin: true })))

  const foundLabels = view.found.map(id => view.providers.find(p => p.id === id)?.label ?? id)
  return (
    <div className="space-y-6">
      {foundLabels.length > 0 ? (
        <p role="status" className="rounded-md border border-green-600/40 bg-green-600/10 p-3 text-sm">
          {`Found on this computer: ${foundLabels.join(', ')}. Use “Test connection” to check ${foundLabels.length === 1 ? 'it works' : 'which ones work'}.`}
        </p>
      ) : (
        <p role="status" className="rounded-md border border-[var(--border)] bg-[var(--card)] p-3 text-sm">
          No AI sign-in found yet. The quickest free choice is Google Gemini: create a free key at aistudio.google.com and paste it below.
        </p>
      )}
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
            <button type="button" data-bouncy disabled={busy || !keyText.trim()} onClick={() => void saveKey()} className="rounded-md bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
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
        <p className="text-sm" role="status">{(view.subscriptions?.[current.id] ?? view.claude).detail}</p>
      )}

      <section className="space-y-3">
        <h2 className="text-base font-semibold">Models</h2>
        <p className="text-sm text-[var(--muted-foreground)]">
          {current.needs_key && !current.key.set ? 'Save your key to see the models it can use.' : 'Pick from the models your account can use.'}
        </p>
        {(['fast', 'balanced', 'deep'] as Tier[]).map(tier => {
          const options = Array.from(new Set([current.models[tier], ...Object.values(current.defaults), ...available]))
          return (
            <label key={tier} className="block text-sm">
              <span className="mb-1 block font-medium">{TIER_LABEL[tier]}</span>
              <select
                value={current.models[tier]}
                disabled={busy}
                onChange={e => void setModel(tier, e.target.value)}
                className="w-full max-w-md rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2"
              >
                {options.map(m => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </label>
          )
        })}
        <div className="flex flex-wrap gap-2">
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
