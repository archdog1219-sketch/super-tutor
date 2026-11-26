'use client'

import React, { useEffect, useState } from 'react'
import { satApi } from '../api'
import type { Prediction, ScoreRange } from '../types'

const CONFIDENCE: Record<string, string> = {
  none: '',
  low: 'Low confidence: few answers so far',
  medium: 'Medium confidence',
  high: 'High confidence: lots of answers',
}

const range = (r: ScoreRange) => (r.low === r.high ? `${r.mid}` : `${r.low} to ${r.high}`)

/** A tiny line of the predicted total over time. Needs two points to say anything. */
function Trend({ history }: { history: NonNullable<Prediction['history']> }) {
  if (history.length < 2) return null
  const values = history.map(h => h.total)
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  const w = 160
  const h = 36
  const points = values
    .map((v, i) => `${(i / (values.length - 1)) * w},${hi === lo ? h / 2 : h - 3 - ((v - lo) / (hi - lo)) * (h - 6)}`)
    .join(' ')
  const change = values[values.length - 1] - values[0]
  return (
    <div className="flex items-center gap-3">
      <svg role="img" aria-label={`Predicted score over time, ${change >= 0 ? 'up' : 'down'} ${Math.abs(change)} points`} width={w} height={h} className="text-[var(--primary)]">
        <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
      </svg>
      <span className="text-sm text-[var(--muted-foreground)]">{`${change >= 0 ? '+' : '−'}${Math.abs(change)} since you started`}</span>
    </div>
  )
}

/** The predicted score: a range, the two sections, how sure it is, and where the next points are. */
export function ScoreCard({ prediction }: { prediction: Prediction }) {
  const { total, rw, math } = prediction
  return (
    <section aria-label="Predicted score" className="space-y-3 rounded border bg-[var(--card)] px-5 py-4">
      <h2 className="text-base font-semibold">Predicted SAT score</h2>
      {total ? (
        <>
          <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
            <p className="text-4xl font-extrabold tabular-nums" data-testid="score-total">
              {range(total)}
            </p>
            <div className="flex gap-5 pb-1 text-sm">
              {rw && (
                <p>
                  <span className="text-[var(--muted-foreground)]">Reading and writing </span>
                  <b className="tabular-nums">{range(rw)}</b>
                </p>
              )}
              {math && (
                <p>
                  <span className="text-[var(--muted-foreground)]">Math </span>
                  <b className="tabular-nums">{range(math)}</b>
                </p>
              )}
            </div>
          </div>
          {prediction.history && <Trend history={prediction.history} />}
          {prediction.levers.length > 0 && (
            <p className="text-sm">
              <b>Where the next points are: </b>
              {prediction.levers.map(l => `${l.name} (up to +${l.points})`).join(', ')}.
            </p>
          )}
          <p className="text-[13px] text-[var(--muted-foreground)]">
            {[CONFIDENCE[prediction.confidence], prediction.note].filter(Boolean).join('. ')}
          </p>
        </>
      ) : (
        <p className="text-sm">{prediction.note}</p>
      )}
    </section>
  )
}

/** The same card, loading its own numbers. */
export function ScoreCardLoader() {
  const [prediction, setPrediction] = useState<Prediction | null>(null)
  useEffect(() => {
    satApi.predict().then(setPrediction).catch(() => setPrediction(null))
  }, [])
  return prediction ? <ScoreCard prediction={prediction} /> : null
}
