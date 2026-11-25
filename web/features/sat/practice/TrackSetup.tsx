'use client'

import React from 'react'
import type { PracticeTrack } from '../types'

const CHOICES: { track: PracticeTrack; title: string; blurb: string }[] = [
  { track: 'math', title: 'Practice math', blurb: 'Algebra, Advanced Math, Problem-Solving and Data Analysis, Geometry and Trigonometry.' },
  { track: 'rw', title: 'Practice writing', blurb: 'Craft and Structure, Information and Ideas, Standard English Conventions, Expression of Ideas.' },
  { track: 'mixed', title: 'Practice a mix', blurb: 'Reading & Writing and Math, alternating area by area.' },
]

export function TrackSetup({ onStart }: { onStart: (track: PracticeTrack) => void }) {
  return (
    <section aria-label="Choose what to practice" className="space-y-4">
      <p className="text-sm text-[var(--muted-foreground,#6b7280)]">
        Pick a path. You&apos;ll work through each area skill by skill, take a checkpoint after every few skills, and
        finish each area with a test.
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
