'use client'

import React from 'react'
import { SatMath } from '../SatMath'

const ROWS: { label: string; tex: string }[] = [
  { label: 'Circle', tex: '$A = \\pi r^2$ and $C = 2\\pi r$' },
  { label: 'Rectangle', tex: '$A = \\ell w$' },
  { label: 'Triangle', tex: '$A = \\tfrac{1}{2} b h$' },
  { label: 'Right triangle', tex: '$a^2 + b^2 = c^2$' },
  {
    label: 'Special right triangles',
    tex: '$30^\\circ$-$60^\\circ$-$90^\\circ$: sides $x,\\ x\\sqrt{3},\\ 2x$; $45^\\circ$-$45^\\circ$-$90^\\circ$: sides $s,\\ s,\\ s\\sqrt{2}$',
  },
  { label: 'Rectangular solid', tex: '$V = \\ell w h$' },
  { label: 'Cylinder', tex: '$V = \\pi r^2 h$' },
  { label: 'Sphere', tex: '$V = \\tfrac{4}{3}\\pi r^3$' },
  { label: 'Cone', tex: '$V = \\tfrac{1}{3}\\pi r^2 h$' },
  { label: 'Pyramid', tex: '$V = \\tfrac{1}{3} \\ell w h$' },
]
const FACTS = [
  'The number of degrees of arc in a circle is $360$.',
  'The number of radians of arc in a circle is $2\\pi$.',
  'The sum of the measures in degrees of the angles of a triangle is $180$.',
]

export function ReferenceSheet({ onClose }: { onClose: () => void }) {
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Reference sheet"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
    >
      <div className="max-h-[85vh] w-full max-w-xl space-y-3 overflow-y-auto rounded-lg bg-[var(--background,#fff)] p-5 shadow-xl">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Reference</h2>
          <button type="button" onClick={onClose} className="rounded-md border px-3 py-1 text-sm">
            Close
          </button>
        </div>
        <ul className="space-y-2">
          {ROWS.map(row => (
            <li key={row.label} className="grid grid-cols-[10rem_1fr] items-baseline gap-3 text-sm">
              <span className="font-medium">{row.label}</span>
              <SatMath text={row.tex} />
            </li>
          ))}
        </ul>
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {FACTS.map(f => (
            <li key={f}>
              <SatMath text={f} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
