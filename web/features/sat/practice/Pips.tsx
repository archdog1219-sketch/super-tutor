'use client'

import React from 'react'

/** Boxes for a skill's last answers, oldest first: green tick for right, red cross for wrong, empty for not yet. */
export function Pips({ recent, window }: { recent: boolean[]; window: number }) {
  const label = recent.length ? `Your last ${recent.length} answers: ${recent.map(r => (r ? 'right' : 'wrong')).join(', ')}` : 'No answers yet'
  return (
    <div role="img" aria-label={label} className="flex gap-1.5">
      {Array.from({ length: window }, (_, i) => {
        const r = recent[i]
        return (
          <span
            key={i}
            data-testid="pip"
            data-result={r === undefined ? 'none' : r ? 'right' : 'wrong'}
            className={`flex h-[26px] w-[26px] items-center justify-center rounded border text-[13px] font-extrabold ${r === undefined ? 'border-[var(--border)] bg-[var(--card)]' : r ? 'border-[var(--ok)] bg-[var(--ok)] text-white' : 'border-[var(--bad)] bg-[var(--bad)] text-white'}`}
          >
            {r === undefined ? '' : r ? '✓' : '✗'}
          </span>
        )
      })}
    </div>
  )
}
