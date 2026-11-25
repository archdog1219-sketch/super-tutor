'use client'

import React from 'react'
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
      {result.rationale_image && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={bankImageUrl(questionId, 'rationale')}
          alt="Official explanation"
          className="max-w-full rounded bg-white"
        />
      )}
    </section>
  )
}
