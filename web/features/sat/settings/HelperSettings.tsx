'use client'

import React, { useEffect, useState } from 'react'
import { SatApiError, satApi } from '../api'
import type { HelperPreset, HelperView } from '../types'

const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)

/** A free or local model does the quick jobs, and keeps you studying if your AI plan runs out. */
export function HelperSettings() {
  const [helper, setHelper] = useState<HelperView | null>(null)
  const [presets, setPresets] = useState<HelperPreset[]>([])
  const [preset, setPreset] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [key, setKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)

  useEffect(() => {
    void Promise.resolve(satApi.helperPresets()).then(r => setPresets(r?.presets ?? [])).catch(() => undefined)
    void Promise.resolve(satApi.llm())
      .then(v => {
        setHelper(v.helper ?? null)
        setBaseUrl(v.helper?.base_url ?? '')
        setModel(v.helper?.model ?? '')
      })
      .catch(() => undefined)
  }, [])

  const chosen = presets.find(p => p.id === preset)
  const pick = (id: string) => {
    setPreset(id)
    const p = presets.find(x => x.id === id)
    if (p) {
      setBaseUrl(p.base_url)
      setModel(p.model)
    }
  }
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
  const save = () =>
    run(async () => {
      if (key.trim()) await satApi.saveKey('helper' as never, key)
      const v = await satApi.saveLlm({ helper: { base_url: baseUrl.trim(), model: model.trim() } })
      setHelper(v.helper ?? null)
      setKey('') // the page forgets it straight away
      setNote({ kind: 'ok', text: 'Saved. Hints and short explanations now use the helper. If your AI plan runs out, it keeps you studying.' })
    })
  const test = () => run(async () => setNote({ kind: 'ok', text: `It works. The helper answered (${(await satApi.helperTest({ base_url: baseUrl, model })).model}).` }))
  const remove = () =>
    run(async () => {
      await satApi.saveLlm({ clear_helper: true })
      setHelper(null)
      setBaseUrl('')
      setModel('')
      setPreset('')
      setNote({ kind: 'ok', text: 'Helper removed.' })
    })

  const ready = baseUrl.trim() && model.trim()
  return (
    <details open={Boolean(helper)} className="space-y-3 rounded-md border border-[var(--border)] px-4 py-3">
      <summary className="cursor-pointer text-sm font-medium">Save your plan: a free or local helper model {helper ? '(on)' : ''}</summary>
      <div className="space-y-3 pt-3 text-sm">
        <p className="max-w-[66ch] text-[var(--muted-foreground)]">
          Hints, short explanations and tips can run on a free or local model, so they use none of your AI plan. If your plan runs out, the helper takes over everything except picture questions, so you can keep studying until it resets.
        </p>
        <label className="block space-y-1">
          <span className="font-medium">Start from</span>
          <select value={preset} onChange={e => pick(e.target.value)} className="block rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2">
            <option value="">Choose a free option…</option>
            {presets.map(p => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
        </label>
        {chosen && <p className="text-[var(--muted-foreground)]">{chosen.help}</p>}
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1">
            <span className="block font-medium">Server address</span>
            <input value={baseUrl} onChange={e => setBaseUrl(e.target.value)} placeholder="http://localhost:11434/v1" className="w-full rounded-md border border-[var(--border)] bg-transparent px-3 py-2" />
          </label>
          <label className="space-y-1">
            <span className="block font-medium">Model name</span>
            <input value={model} onChange={e => setModel(e.target.value)} placeholder="gemma3:4b" className="w-full rounded-md border border-[var(--border)] bg-transparent px-3 py-2" />
          </label>
        </div>
        <label className="block space-y-1">
          <span className="block font-medium">Key {helper?.key.set ? `(one is saved, ending ${helper.key.hint?.replace('…', '')}; leave empty to keep it)` : '(only if the server needs one)'}</span>
          <input type="password" autoComplete="off" spellCheck={false} value={key} onChange={e => setKey(e.target.value)} className="w-full max-w-md rounded-md border border-[var(--border)] bg-transparent px-3 py-2" />
        </label>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy || !ready} onClick={() => void test()} className="rounded-md border px-3 py-2">
            Test it
          </button>
          <button type="button" disabled={busy || !ready} onClick={() => void save()} className="rounded-md bg-[var(--primary)] px-3 py-2 font-medium text-white disabled:opacity-50">
            Save
          </button>
          {helper && (
            <button type="button" disabled={busy} onClick={() => void remove()} className="rounded-md border px-3 py-2">
              Remove helper
            </button>
          )}
        </div>
        {note && (
          <p role={note.kind === 'error' ? 'alert' : 'status'} className={`rounded-md border p-3 ${note.kind === 'error' ? 'border-red-500/40 bg-red-500/10' : 'border-green-600/40 bg-green-600/10'}`}>
            {note.text}
          </p>
        )}
      </div>
    </details>
  )
}
