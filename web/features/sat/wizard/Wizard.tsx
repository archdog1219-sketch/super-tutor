'use client'

import React, { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { satApi } from '../api'
import { BankUploader } from '../bank/BankUploader'
import { ProviderSettings } from '../settings/ProviderSettings'
import type { LlmView } from '../types'

type Step = 'ai' | 'bank'

export function Wizard() {
  const router = useRouter()
  const [step, setStep] = useState<Step>('ai')
  const [llm, setLlm] = useState<LlmView | null>(null)
  const [bankSize, setBankSize] = useState<number | null>(null)

  useEffect(() => {
    Promise.resolve(satApi.bankCounts())
      .then(c => setBankSize(Object.values(c ?? {}).reduce((a, b) => a + b, 0)))
      .catch(() => setBankSize(0))
  }, [])

  const chosen = llm?.providers.find(p => p.id === llm.provider)
  // A subscription choice only counts once its app is installed and signed in.
  const signIn = llm && (llm.subscriptions?.[llm.provider] ?? llm.claude)
  const ready = Boolean(chosen && (chosen.needs_key ? chosen.key.set : signIn?.logged_in))

  const finish = async () => {
    await satApi.updateProfile({ onboarded: true })
    router.push('/practice')
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">Set up Super Tutor</h1>
      {step === 'ai' && (
        <section className="space-y-4">
          <h2 className="text-lg font-semibold">Choose your AI</h2>
          <p className="max-w-prose text-sm text-[var(--muted-foreground)]">
            Super Tutor sends your questions to the AI service you pick (and to any free helper model you add later). You can change this later in Settings.
          </p>
          <ProviderSettings onChanged={setLlm} />
          <button
            type="button"
            data-bouncy
            disabled={!ready}
            onClick={() => setStep('bank')}
            className="rounded-md bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Continue
          </button>
          {llm && !ready && (
            <button type="button" onClick={() => setStep('bank')} className="ml-3 text-sm underline">
              Skip for now
            </button>
          )}
        </section>
      )}
      {step === 'bank' && (
        <section className="space-y-4">
          <h2 className="text-lg font-semibold">Your questions</h2>
          <p className="max-w-prose text-sm text-[var(--muted-foreground)]">
            {bankSize
              ? `${bankSize} questions are already loaded. You can add more from PDFs you own at any time in the Question bank.`
              : 'Add a PDF of SAT questions you own. Claude, ChatGPT or Gemini reads it and files each question by skill.'}
          </p>
          <BankUploader />
          <button type="button" data-bouncy onClick={() => void finish()} className="rounded-md bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
            Start studying
          </button>
        </section>
      )}
    </div>
  )
}
