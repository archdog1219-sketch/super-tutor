'use client'

import React, { useState } from 'react'
import Link from 'next/link'
import { HistoryImport } from '@/features/sat/import/HistoryImport'
import type { SatSource } from '@/features/sat/types'

const CARDS: { source: SatSource; title: string; blurb: string }[] = [
  { source: 'practice_test', title: 'I took a practice test', blurb: 'Bluebook, a College Board test, or a school or printed test. Bring in what you got right and wrong.' },
  { source: 'prep_course', title: 'I use a prep course or app', blurb: 'Khan Academy, a tutoring site, a school course. Bring in your completed sets.' },
]

export default function ImportPage() {
  const [source, setSource] = useState<SatSource | null>(null)
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold">Add your results</h1>
        <p className="max-w-[64ch] text-sm text-[var(--muted-foreground)]">
          The more the app knows about what you get right and wrong, the better it can aim your practice. Bring in past results, or take a quick
          diagnostic here.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        {CARDS.map(c => (
          <button
            key={c.source}
            type="button"
            aria-pressed={source === c.source}
            onClick={() => setSource(c.source)}
            className={`flex flex-col justify-start gap-1 rounded-xl border p-4 text-left shadow-sm transition hover:border-[var(--primary)] ${source === c.source ? 'border-[var(--primary)] bg-[var(--primary-soft)]' : 'bg-[var(--card)]'}`}
          >
            <span className="block text-lg font-semibold">{c.title}</span>
            <span className="block text-sm text-[var(--muted-foreground)]">{c.blurb}</span>
          </button>
        ))}
        <Link href="/diagnostic" className="space-y-1 rounded-xl border bg-[var(--card)] p-4 text-left shadow-sm transition hover:border-[var(--primary)]">
          <span className="block text-lg font-semibold">Take a diagnostic here</span>
          <span className="block text-sm text-[var(--muted-foreground)]">No results yet? Answer about 24 questions across every area and the app will find your starting point.</span>
        </Link>
      </div>
      {source && <HistoryImport source={source} />}
      <p className="text-sm text-[var(--muted-foreground)]">
        Results stay on this computer. Pasting them into an AI chat sends them to that service, so leave out anything personal such as your name.
      </p>
    </div>
  )
}
