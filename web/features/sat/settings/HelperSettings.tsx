'use client'

import React, { useEffect, useState } from 'react'
import { SatApiError, satApi } from '../api'
import type { HelperPreset, HelperView } from '../types'

const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)

/** A chain of free or local models does the quick jobs, and keeps you studying (in order) if your AI plan runs out. */
export function HelperSettings() {
  const [rowNote, setRowNote] = useState<{ id: string; kind: 'ok' | 'error'; text: string } | null>(null)
  const [helpers, setHelpers] = useState<HelperView[]>([])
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
      .then(v => setHelpers(v.helpers ?? []))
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
  const add = () =>
    run(async () => {
      const id = preset || 'custom'
      const v = await satApi.saveLlm({ add_helper: { id, base_url: baseUrl.trim(), model: model.trim(), ...(key.trim() ? { key } : {}) } })
      setHelpers(v.helpers ?? [])
      setPreset('')
      setBaseUrl('')
      setModel('')
      setKey('') // the page forgets it straight away
      setNote({ kind: 'ok', text: 'Added. It joins the fallback chain below, tried in the order shown.' })
    })
  const test = () => run(async () => setNote({ kind: 'ok', text: `It works. The helper answered (${(await satApi.helperTest({ base_url: baseUrl, model, id: preset || 'custom', ...(key.trim() ? { key } : {}) })).model}).` }))
  // the result shows on the row that was tested, where the student is looking
  const testSaved = async (h: HelperView) => {
    setBusy(true)
    setRowNote({ id: h.id, kind: 'ok', text: 'Testing…' })
    try {
      setRowNote({ id: h.id, kind: 'ok', text: `It works (${(await satApi.helperTest({ base_url: h.base_url, model: h.model, id: h.id })).model}).` })
    } catch (e) {
      setRowNote({ id: h.id, kind: 'error', text: message(e) })
    } finally {
      setBusy(false)
    }
  }
  const moveUp = (id: string) =>
    run(async () => {
      const v = await satApi.saveLlm({ move_helper_up: id })
      setHelpers(v.helpers ?? [])
    })
  const remove = (id: string) =>
    run(async () => {
      const v = await satApi.saveLlm({ remove_helper: id })
      setHelpers(v.helpers ?? [])
      setNote({ kind: 'ok', text: 'Removed.' })
    })

  const ready = baseUrl.trim() && model.trim()
  return (
    <details open={helpers.length > 0} className="space-y-3 rounded-md border border-[var(--border)] px-4 py-3">
      <summary className="cursor-pointer text-sm font-medium">Save your plan: free or local helper models {helpers.length > 0 ? `(${helpers.length} on)` : ''}</summary>
      <div className="space-y-3 pt-3 text-sm">
        <p className="max-w-[66ch] text-[var(--muted-foreground)]">
          Hints, short explanations and tips can run on a free or local model, so they use none of your AI plan. If your plan runs out, the chain below takes over everything except picture questions &mdash; each one is tried in order until one answers &mdash; so you can keep studying until your plan resets.
        </p>
        {helpers.length > 0 && (
          <ul className="space-y-2">
            {helpers.map((h, i) => (
              <li key={h.id} className="flex items-center justify-between gap-3 rounded-md border border-[var(--border)] px-3 py-2">
                <span>
                  <span className="font-medium">{i + 1}. {presets.find(p => p.id === h.id)?.label ?? h.id}</span>
                  <span className="text-[var(--muted-foreground)]"> &mdash; {h.model} {h.key.set && `(key ending ${h.key.hint?.replace('…', '')})`}</span>
                  {presets.find(p => p.id === h.id)?.needs_key && !h.key.set && (
                    <span className="block text-xs text-amber-700 dark:text-amber-400">No key saved: it can&apos;t answer. Remove it and add it again with its key.</span>
                  )}
                  {rowNote?.id === h.id && (
                    <span role={rowNote.kind === 'error' ? 'alert' : 'status'} className={`block text-xs ${rowNote.kind === 'error' ? 'text-red-700 dark:text-red-400' : 'text-green-700 dark:text-green-400'}`}>
                      {rowNote.text}
                    </span>
                  )}
                </span>
                <span className="flex shrink-0 gap-1">
                  <button type="button" disabled={busy} onClick={() => void testSaved(h)} className="rounded-md border px-2 py-1 text-xs disabled:opacity-50">
                    Test
                  </button>
                  {i > 0 && (
                    <button type="button" disabled={busy} onClick={() => void moveUp(h.id)} aria-label={`Try ${presets.find(p => p.id === h.id)?.label ?? h.id} earlier`} className="rounded-md border px-2 py-1 text-xs">
                      Move up
                    </button>
                  )}
                  <button type="button" disabled={busy} onClick={() => void remove(h.id)} className="rounded-md border px-2 py-1 text-xs">
                    Remove
                  </button>
                </span>
              </li>
            ))}
          </ul>
        )}
        <div className="space-y-3 rounded-md border border-dashed border-[var(--border)] p-3">
          <p className="font-medium">Add a helper to the chain</p>
          <label className="block space-y-1">
            <span className="font-medium">Start from</span>
            <select value={preset} onChange={e => pick(e.target.value)} className="block rounded-md border border-[var(--border)] bg-[var(--card)] px-3 py-2">
              <option value="">Choose a free option…</option>
              {presets.map(p => (
                <option key={p.id} value={p.id} disabled={helpers.some(h => h.id === p.id)}>
                  {p.label}{helpers.some(h => h.id === p.id) ? ' (already added)' : ''}
                </option>
              ))}
            </select>
          </label>
          {chosen && <p className="text-[var(--muted-foreground)]">{chosen.help}</p>}
          {chosen?.needs_key && !key.trim() && <p className="text-amber-700 dark:text-amber-400">This one needs a key: paste it below before adding it.</p>}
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
            <span className="block font-medium">Key (only if the server needs one)</span>
            <input type="password" autoComplete="off" spellCheck={false} value={key} onChange={e => setKey(e.target.value)} className="w-full max-w-md rounded-md border border-[var(--border)] bg-transparent px-3 py-2" />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy || !ready} onClick={() => void test()} className="rounded-md border px-3 py-2 disabled:opacity-50">
              Test it
            </button>
            <button type="button" disabled={busy || !ready} onClick={() => void add()} className="rounded-md bg-[var(--primary)] px-3 py-2 font-medium text-white disabled:opacity-50">
              Add to chain
            </button>
          </div>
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
