'use client'

import Link from 'next/link'
import { MistakePanel } from '@/features/sat/home/MistakePanel'
import { TimePanel } from '@/features/sat/home/TimePanel'
import { SkillMapView } from '@/features/sat/home/SkillMapView'
import { ScoreCardLoader } from '@/features/sat/study/ScoreCard'

export default function ProgressPage() {
  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Your progress</h1>
        <div className="flex flex-wrap gap-2">
          <Link href="/study" className="rounded-md bg-[var(--primary,#2563eb)] px-4 py-2 text-sm font-medium text-white">
            Study plan
          </Link>
          <Link href="/practice" className="rounded-md border px-4 py-2 text-sm font-medium">
            Free practice
          </Link>
        </div>
      </div>
      <ScoreCardLoader />
      <TimePanel />
      <MistakePanel />
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Skills</h2>
        <SkillMapView />
      </section>
    </div>
  )
}
