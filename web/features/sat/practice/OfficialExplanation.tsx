'use client'

import React, { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { bankImageUrl } from '../api'
import { SatMath } from '../SatMath'
import type { AnswerResult } from '../types'

/** The College Board's own explanation, shown free after an answer (text, or a picture for math). */
export function OfficialExplanation({
  questionId,
  result,
}: {
  questionId: string
  result: AnswerResult
}) {
  if (!result.rationale_text && !result.rationale_image) return null
  return (
    <section aria-label="Official explanation" className="space-y-2 rounded-md border p-3">
      <h3 className="text-sm font-semibold">Official explanation</h3>
      {result.rationale_text && (
        <SatMath text={result.rationale_text} className="text-sm leading-relaxed" />
      )}
      {result.rationale_image && <ExplanationPicture src={bankImageUrl(questionId, 'rationale')} />}
    </section>
  )
}

/** The picture is as wide as a printed page, so in a narrow panel its words are tiny. A click shows it full size. */
function ExplanationPicture({ src }: { src: string }) {
  const [large, setLarge] = useState(false)
  useEffect(() => {
    if (!large) return
    const close = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setLarge(false)
    }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [large])

  return (
    <>
      <button type="button" onClick={() => setLarge(true)} aria-label="Enlarge the explanation" className="block w-full cursor-zoom-in text-left">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt="Official explanation" className="max-w-full rounded bg-white" />
        <span className="mt-1 block text-xs underline">Click to enlarge</span>
      </button>
      {large &&
        createPortal(
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Official explanation"
            onClick={() => setLarge(false)}
            className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 p-4"
          >
            <div onClick={e => e.stopPropagation()} className="max-h-full w-full max-w-5xl overflow-auto rounded-lg bg-white p-4 text-black">
              <button type="button" autoFocus onClick={() => setLarge(false)} className="mb-2 ml-auto block text-sm underline">
                Close
              </button>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={src} alt="Official explanation, enlarged" className="w-full" />
            </div>
          </div>,
          document.body,
        )}
    </>
  )
}
