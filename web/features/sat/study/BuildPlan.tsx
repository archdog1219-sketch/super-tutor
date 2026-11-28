'use client'

import React, { useState } from 'react'
import Link from 'next/link'
import { SatApiError, satApi } from '../api'
import type { StudyState } from '../types'
import { DeepConfirm } from '../DeepConfirm'

/** Before there is a plan: ask for results if there are none, otherwise have the tutor build one. */
export function BuildPlan({ state, onBuilt }: { state: StudyState; onBuilt: (next: StudyState) => void }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const build = async () => {
    setBusy(true)
    setError(null)
    try {
      onBuilt(await satApi.studyPlan({ confirmed: true }))
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-label="Build your study plan" className="max-w-[68ch] space-y-4">
      <div className="space-y-2">
        <h1 className="text-xl font-semibold">Your study plan</h1>
        <p className="text-[15px]">
          Your tutor reads your results and lists the areas you need to work on, weakest first. Then it gives you practice problems from your question banks in those areas, picking the path and the difficulty as you go.
        </p>
        <p className="text-[15px]">
          Every problem shows you the right answer afterwards, and a wrong one is walked through step by step. You start with a problem, not a lesson. If you struggle, your tutor stops to teach the idea.
        </p>
        <p className="text-[15px]">You can also tell your tutor how you want to study, for example that you have a test soon and only want hard problems.</p>
      </div>
      {error && (
        <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}
      {state.enough_data ? (
        <button type="button" data-bouncy disabled={busy} onClick={() => setConfirm(true)} className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white disabled:opacity-50">
          {busy ? 'Your tutor is building your plan…' : 'Build my study plan'}
        </button>
      ) : (
        <div className="space-y-3 rounded border bg-[var(--card)] p-4">
          <p className="text-[15px]">
            {`Your tutor needs at least ${state.min_attempts} answers to build a plan, and you have ${state.attempts}. Bring in your results so the plan fits you:`}
          </p>
          <div className="flex flex-wrap gap-2">
            <Link href="/diagnostic" className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
              Take the diagnostic
            </Link>
            <Link href="/import" className="rounded border px-4 py-2 text-sm font-medium">
              Add results from a test or course
            </Link>
          </div>
        </div>
      )}
      {confirm && (
        <DeepConfirm
          title="Build your plan with your most capable model?"
          detail="It reads all your results once to choose the order. If you decline, nothing is built."
          onCancel={() => setConfirm(false)}
          onConfirm={() => {
            setConfirm(false)
            void build()
          }}
        />
      )}
    </section>
  )
}
