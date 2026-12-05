'use client'

import { ScoreCardLoader } from '@/features/sat/study/ScoreCard'

/** The predicted score lives here on its own, so it only shows when the student goes looking for it. */
export default function ScorePage() {
  return (
    <div className="space-y-5">
      <h1 className="text-xl font-semibold">Predicted score</h1>
      <ScoreCardLoader />
    </div>
  )
}
