'use client'

import React, { useEffect, useState } from 'react'
import { satApi } from '../api'
import type { TimeRow, TimingReport } from '../types'
import { clock } from '../practice/QuestionTimer'

/** One bar for how long a kind of question takes, with a tick where the test's pace sits. */
function PaceBar({ row, max }: { row: TimeRow; max: number }) {
  const over = row.ratio >= 1.15
  return (
    <li className="grid grid-cols-[minmax(0,14rem)_1fr_3.5rem] items-center gap-3 text-sm">
      <span className="truncate" title={row.name}>
        {row.name}
      </span>
      <span className="relative h-2.5 rounded bg-[var(--border,#e5e7eb)]">
        <span className={`block h-2.5 rounded ${over ? 'bg-amber-500' : 'bg-[var(--primary,#2563eb)]'}`} style={{ width: `${Math.min(100, (row.avg / max) * 100)}%` }} />
        <span aria-hidden="true" className="absolute -top-1 w-0.5 bg-[var(--foreground)]" style={{ left: `${Math.min(100, (row.pace / max) * 100)}%`, height: 18 }} />
      </span>
      <span className="text-right tabular-nums">{clock(row.avg)}</span>
    </li>
  )
}

/** Time management: your average time, where it goes, and what your tutor suggests. */
export function TimePanel() {
  const [data, setData] = useState<TimingReport | null>(null)
  useEffect(() => {
    satApi.timing().then(setData).catch(() => setData(null))
  }, [])
  if (!data) return null
  const rows = data.skills.filter(r => r.n >= 2).slice(0, 8)
  const max = Math.max(90, ...rows.map(r => Math.max(r.avg, r.pace)))
  return (
    <section aria-label="Time management" className="space-y-3">
      <h2 className="text-lg font-semibold">Time management</h2>
      {data.n === 0 ? (
        <p className="text-sm">{data.insights[0]}</p>
      ) : (
        <>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <p>
              <span className="text-sm text-[var(--muted-foreground)]">Average per question </span>
              <b data-testid="time-avg" className="text-xl tabular-nums">
                {clock(data.avg ?? 0)}
              </b>
            </p>
            {data.sections.map(s => (
              <p key={s.section} className="text-sm">
                {s.name}: <b className="tabular-nums">{clock(s.avg)}</b>
                <span className="text-[var(--muted-foreground)]">{` (the test allows about ${clock(s.pace)})`}</span>
              </p>
            ))}
            <p className="text-xs text-[var(--muted-foreground)]">{`from ${data.n} timed answers`}</p>
          </div>
          <ul aria-label="Advice" className="m-0 list-disc space-y-1 pl-5 text-[15px]">
            {data.insights.map(line => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          {data.slowest.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-sm font-semibold">Slowest kinds of question</h3>
              <ul aria-label="Slowest kinds of question" className="m-0 list-none space-y-1.5 p-0">
                {data.slowest.map(r => (
                  <li key={r.id} className="text-sm">
                    <b>{r.name}</b>
                    {` · ${clock(r.avg)} average, ${r.ratio.toFixed(1)}× the pace · ${r.n} answers`}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {rows.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-sm font-semibold">Time by skill (the line marks the test&apos;s pace)</h3>
              <ul className="m-0 list-none space-y-2 p-0">
                {rows.map(r => (
                  <PaceBar key={r.id} row={r} max={max} />
                ))}
              </ul>
            </div>
          )}
          {data.difficulty.length > 0 && (
            <p className="text-sm text-[var(--muted-foreground)]">{data.difficulty.map(d => `${d.level[0].toUpperCase()}${d.level.slice(1)}: ${clock(d.avg)}`).join(' · ')}</p>
          )}
        </>
      )}
    </section>
  )
}
