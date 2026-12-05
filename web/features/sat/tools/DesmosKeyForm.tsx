'use client'

import React, { useEffect, useState } from 'react'
import { SatApiError, satApi } from '../api'

/** Where the Desmos key is pasted. It is kept in the app's private settings file on this computer, never in any repository. */
export function DesmosKeyForm() {
  const [isSet, setIsSet] = useState<boolean | null>(null)
  const [hint, setHint] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    satApi
      .desmosConfig()
      .then(({ key }) => {
        setIsSet(Boolean(key))
        setHint(key ? `…${key.slice(-4)}` : null)
      })
      .catch(() => setIsSet(false))
  }, [])

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const status = await satApi.desmosSetKey(draft.trim())
      setIsSet(status.set)
      setHint(status.hint)
      setDraft('')
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      className="space-y-2"
      onSubmit={e => {
        e.preventDefault()
        void save()
      }}
    >
      <p className="text-sm text-[var(--muted-foreground)]">
        {isSet ? `Desmos key saved (${hint}). Paste a new one to replace it.` : (
          <>
            The calculator needs a Desmos API key, which Desmos gives out on request at{' '}
            <a href="https://www.desmos.com/api" target="_blank" rel="noreferrer" className="underline">desmos.com/api</a>. Paste it here once.
          </>
        )}
      </p>
      <div className="flex gap-2">
        <input
          aria-label="Desmos API key"
          type="password"
          autoComplete="off"
          value={draft}
          onChange={e => setDraft(e.target.value)}
          placeholder="Desmos API key"
          className="min-w-0 flex-1 rounded-lg border bg-transparent px-3 py-2 text-sm"
        />
        <button type="submit" disabled={busy || !draft.trim()} className="rounded-lg bg-[var(--primary)] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
          Save key
        </button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-[var(--bad)]">
          {error}
        </p>
      )}
    </form>
  )
}
