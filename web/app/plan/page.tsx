'use client'

import Link from 'next/link'
import { MistakePanel } from '@/features/sat/home/MistakePanel'
import { PlanPanel } from '@/features/sat/home/PlanPanel'
import { SkillMapView } from '@/features/sat/home/SkillMapView'

export default function SatHomePage() {
  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Your SAT plan</h1>
        <div className="flex flex-wrap gap-2">
          {[
            ['math', 'Practice math'],
            ['rw', 'Practice writing'],
            ['mixed', 'Practice a mix'],
          ].map(([section, label]) => (
            <Link
              key={section}
              href={section === 'mixed' ? '/practice' : `/practice?section=${section}`}
              className="rounded-md bg-[var(--primary,#2563eb)] px-4 py-2 text-sm font-medium text-white"
            >
              {label}
            </Link>
          ))}
        </div>
      </div>
      <PlanPanel />
      <MistakePanel />
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Skills</h2>
        <SkillMapView />
      </section>
    </div>
  )
}
