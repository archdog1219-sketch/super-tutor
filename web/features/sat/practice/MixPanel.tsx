'use client'

import React from 'react'
import type { MixSection, MixView } from '../types'
import { Pips } from './Pips'

const LABEL: Record<string, string> = { easy: 'Easy', medium: 'Medium', hard: 'Hard' }

function Ladder({ section, needed, window }: { section: MixSection; needed: number; window: number }) {
  const title = `${section.section === 'math' ? 'Math' : 'English'}: ${section.name}`
  const current = section.levels.find(l => l.status === 'current')
  return (
    <section aria-label={title} className="min-w-0 flex-1 space-y-3">
      <h2 className="text-sm font-semibold">{title}</h2>
      <ol className="m-0 flex list-none p-0">
        {section.levels.map((l, i) => (
          <li
            key={l.level}
            data-status={l.status}
            aria-current={l.status === 'current' ? 'step' : undefined}
            className={`-ml-px flex items-center gap-2 border px-3 py-1.5 text-sm first:ml-0 first:rounded-l last:rounded-r ${l.status === 'current' ? 'border-[var(--primary)] bg-[var(--primary-soft)] font-bold shadow-[inset_0_-3px_0_var(--primary)]' : l.status === 'done' ? 'border-[var(--border)] bg-[var(--card)]' : 'border-[var(--border)] bg-[var(--card)] text-[var(--muted-foreground)]'}`}
          >
            <span
              aria-hidden="true"
              className={`flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full border-[1.5px] text-xs font-bold ${l.status === 'todo' ? 'border-current' : 'border-[var(--primary)] bg-[var(--primary)] text-white'}`}
            >
              {l.status === 'done' ? '✓' : i + 1}
            </span>
            {LABEL[l.level] ?? l.level}
          </li>
        ))}
      </ol>
      {section.mastered || !current ? (
        <p className="text-[15px]">{`Mastered. You got ${needed} of your last ${window} right at every difficulty, easy to hard. Keep drilling to stay sharp.`}</p>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <Pips recent={current.recent} window={window} />
          <p className="max-w-[40ch] text-[15px]">
            <b className="font-extrabold">{`Finish ${LABEL[current.level] ?? current.level}:`}</b>{' '}
            {`get ${needed} of your last ${window} right.`}
          </p>
        </div>
      )}
    </section>
  )
}

/** Mixed practice: no skill plan, just how far up the difficulty ladder each section has climbed. */
export function MixPanel({ mix, onChange, sections }: { mix: MixView; onChange: () => void; sections?: ('math' | 'rw')[] }) {
  return (
    <div className="space-y-3 rounded border bg-[var(--card)] px-5 py-4">
      <div className="flex flex-wrap gap-x-10 gap-y-4">
        {mix.sections.filter(s => !sections || sections.includes(s.section)).map(s => (
          <Ladder key={s.section} section={s} needed={mix.needed} window={mix.window} />
        ))}
      </div>
      <div className="flex justify-end">
        <button type="button" onClick={onChange} className="rounded border px-3 py-1 text-xs">
          Change areas
        </button>
      </div>
    </div>
  )
}
