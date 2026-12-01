'use client'

import { Suspense, useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { satApi } from '@/features/sat/api'
import { MixPanel } from '@/features/sat/practice/MixPanel'
import { MixSetup } from '@/features/sat/practice/MixSetup'
import { PracticeSession } from '@/features/sat/practice/PracticeSession'
import { StylePicker } from '@/features/sat/practice/StylePicker'
import { TrackSetup } from '@/features/sat/practice/TrackSetup'
import type { MixChoice, MixView, PracticeTrack } from '@/features/sat/types'

/** Parse ?section= (a link from another page) into a path, or null to show the choices. */
const fromLink = (value: string | null): PracticeTrack | null =>
  value === 'math' || value === 'rw' || value === 'mixed' ? value : null

const SECTIONS: Record<PracticeTrack, ('math' | 'rw')[]> = { math: ['math'], rw: ['rw'], mixed: ['math', 'rw'] }

/** Practice one of the problem sets the tutor built. */
function SetPractice({ id }: { id: string }) {
  const [title, setTitle] = useState<string | null>(null)
  const [missing, setMissing] = useState(false)
  useEffect(() => {
    satApi.getSet(id).then(s => setTitle(s.title)).catch(() => setMissing(true))
  }, [id])
  if (missing)
    return (
      <p role="alert" className="text-sm">
        That set isn&apos;t saved any more. <Link href="/practice" className="underline">Back to free practice</Link>
      </p>
    )
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{title ?? 'Practice set'}</h1>
        <Link href="/practice" className="rounded-lg border bg-[var(--card)] px-3 py-1.5 text-sm font-medium hover:bg-[var(--muted)]">
          Free practice
        </Link>
      </div>
      <PracticeSession mode="practice" setId={id} />
    </div>
  )
}

/** Free practice: pick math, English or both, pick an area (or Random), and drill. No plan, no order. */
function PracticeScreen() {
  const [track, setTrack] = useState<PracticeTrack | null>(fromLink(useSearchParams().get('section')))
  const [choice, setChoice] = useState<MixChoice | null>(null)
  const [view, setView] = useState<MixView | null>(null)

  const refresh = useCallback(() => {
    if (choice) satApi.mix(choice).then(setView).catch(() => setView(null))
  }, [choice])
  useEffect(refresh, [refresh])

  const pick = (next: PracticeTrack | null) => {
    setTrack(next)
    setChoice(null)
    setView(null)
    window.history.replaceState(null, '', next ? `/practice?section=${next}` : '/practice')
  }

  if (!track)
    return (
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-semibold">Free practice</h1>
          <StylePicker />
        </div>
        <TrackSetup onStart={pick} />
      </div>
    )

  const sections = SECTIONS[track]
  if (!choice) return <MixSetup sections={sections} onStart={setChoice} onBack={() => pick(null)} />

  return (
    <div className="space-y-5">
      {view && <MixPanel mix={view} sections={sections} onChange={() => (setChoice(null), setView(null))} />}
      <PracticeSession key={`${choice.math}|${choice.rw}|${track}`} mode="practice" mix={choice} sections={sections} onAnswered={refresh} />
    </div>
  )
}

/** One of the tutor's sets, or the free-practice chooser. A wrapper picks between them so neither skips the other's hooks. */
function PracticeRoute() {
  const setId = useSearchParams().get('set')
  return setId ? <SetPractice key={setId} id={setId} /> : <PracticeScreen />
}

export default function PracticePage() {
  return (
    <Suspense fallback={null}>
      <PracticeRoute />
    </Suspense>
  )
}
