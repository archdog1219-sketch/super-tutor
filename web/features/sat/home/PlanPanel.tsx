'use client'

import React, { useEffect, useState } from 'react'
import { SatApiError, satApi } from '../api'
import type { StudyPlan } from '../types'
import { DeepConfirm } from '../DeepConfirm'

export function PlanPanel() {
  const [plan, setPlan] = useState<StudyPlan | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // A saved plan costs nothing; an unconfirmed request for a new one is refused (409) and ignored here.
    Promise.resolve(satApi.plan({}))
      .then(p => p && setPlan(p))
      .catch(() => undefined)
  }, [])

  const build = async (force: boolean) => {
    setBusy(true)
    setError(null)
    try {
      setPlan(await satApi.plan({ confirmed: true, force }))
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Your study plan</h2>
      {error && (
        <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}
      {plan ? (
        <div className="space-y-2">
          <p className="text-sm">{plan.summary}</p>
          <ol className="list-decimal space-y-1 pl-5 text-sm">
            {plan.focus.map(item => (
              <li key={item.skill_id}>
                <strong>{item.skill_id.replace(/-/g, ' ')}</strong>: {item.reason} ({item.target_questions} questions)
              </li>
            ))}
          </ol>
          <button type="button" disabled={busy} onClick={() => setConfirm(true)} className="rounded-md border px-3 py-2 text-sm">
            Rebuild plan
          </button>
        </div>
      ) : (
        <button type="button" disabled={busy} onClick={() => setConfirm(true)} className="rounded-md bg-[var(--primary,#2563eb)] px-4 py-2 text-sm font-medium text-white">
          Build my study plan
        </button>
      )}
      {confirm && (
        <DeepConfirm
          title="Build your plan with your most capable model?"
          onCancel={() => setConfirm(false)}
          onConfirm={() => {
            setConfirm(false)
            void build(plan !== null)
          }}
        />
      )}
    </section>
  )
}
