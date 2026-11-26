'use client'

import React, { useEffect, useState } from 'react'
import { satApi } from '../api'
import type { MixChoice } from '../types'

interface Area {
  id: string
  name: string
}

function Choice({ label, value, areas, onChange }: { label: string; value: string; areas: Area[]; onChange: (id: string) => void }) {
  const options = [{ id: 'random', name: 'Random' }, ...areas]
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-base font-semibold">{label}</legend>
      <div role="radiogroup" aria-label={`${label} area`} className="flex flex-wrap gap-2">
        {options.map(o => (
          <label
            key={o.id}
            className={`cursor-pointer rounded border px-3 py-2 text-sm ${value === o.id ? 'border-[var(--primary)] bg-[var(--primary-soft)] font-semibold' : 'border-[var(--border)] bg-[var(--card)] hover:border-[var(--primary)]'}`}
          >
            <input
              type="radio"
              name={label}
              value={o.id}
              checked={value === o.id}
              onChange={() => onChange(o.id)}
              aria-label={o.name}
              className="sr-only"
            />
            {o.name}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

/** Pick one math area and one English area, or Random to draw from the whole section. */
export function MixSetup({ onStart, onBack }: { onStart: (choice: MixChoice) => void; onBack: () => void }) {
  const [math, setMath] = useState('random')
  const [rw, setRw] = useState('random')
  const [areas, setAreas] = useState<{ math: Area[]; rw: Area[] }>({ math: [], rw: [] })

  useEffect(() => {
    satApi
      .mastery('mixed')
      .then(view =>
        setAreas({
          math: view.domains.filter(d => d.section === 'math').map(d => ({ id: d.id, name: d.name })),
          rw: view.domains.filter(d => d.section === 'rw').map(d => ({ id: d.id, name: d.name })),
        })
      )
      .catch(() => undefined)
  }, [])

  return (
    <section aria-label="Set up mixed practice" className="space-y-5">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold">Practice a mix</h1>
        <p className="max-w-[64ch] text-sm text-[var(--muted-foreground,#6b7280)]">
          Choose a math area and an English area to drill, or pick Random to get any kind of question from that section.
          You&apos;ll get math and English questions in turn, starting easy and working up to hard.
        </p>
      </div>
      <Choice label="Math" value={math} areas={areas.math} onChange={setMath} />
      <Choice label="English" value={rw} areas={areas.rw} onChange={setRw} />
      <div className="flex gap-3">
        <button type="button" data-bouncy onClick={() => onStart({ math, rw })} className="rounded bg-[var(--primary)] px-5 py-2 text-sm font-medium text-white">
          Start mixed practice
        </button>
        <button type="button" onClick={onBack} className="rounded border px-4 py-2 text-sm">
          Back
        </button>
      </div>
    </section>
  )
}
