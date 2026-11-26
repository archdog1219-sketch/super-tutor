'use client'

import React from 'react'
import type { PracticeTrack } from '../types'

const CHOICES: { track: PracticeTrack; title: string; blurb: string }[] = [
  { track: 'math', title: 'Math', blurb: 'Algebra, Advanced Math, Problem-Solving and Data Analysis, Geometry and Trigonometry.' },
  { track: 'rw', title: 'Reading and writing', blurb: 'Craft and Structure, Information and Ideas, Standard English Conventions, Expression of Ideas.' },
  { track: 'mixed', title: 'A mix of both', blurb: 'Math and English questions in turn.' },
]

export function TrackSetup({ onStart }: { onStart: (track: PracticeTrack) => void }) {
  return (
    <section aria-label="Choose what to practice" className="space-y-4">
      <p className="max-w-[64ch] text-sm text-[var(--muted-foreground,#6b7280)]">
        Practice whatever you like, in any order. Nothing here changes your study plan.
      </p>
      <div className="grid gap-3 sm:grid-cols-3">
        {CHOICES.map(c => (
          <button
            key={c.track}
            type="button"
            onClick={() => onStart(c.track)}
            className="space-y-1 rounded-xl border p-4 text-left shadow-sm transition hover:border-[var(--primary,#2563eb)]"
          >
            <span className="block text-lg font-semibold">{c.title}</span>
            <span className="block text-sm text-[var(--muted-foreground,#6b7280)]">{c.blurb}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
