'use client'

import React, { type ReactNode } from 'react'
import { SatMath } from '../SatMath'

/**
 * The reference sheet shown with every math question on the digital SAT: ten figures with their formulas, then
 * three facts. The figures are drawn here (not copied), in the same arrangement as the official sheet.
 */

const T = ({ x, y, children, anchor = 'middle' }: { x: number; y: number; children: ReactNode; anchor?: 'start' | 'middle' | 'end' }) => (
  <text x={x} y={y} textAnchor={anchor} fontSize="11" fontStyle="italic" fill="currentColor" fontFamily="Georgia, 'Times New Roman', serif">
    {children}
  </text>
)
const stroke = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.4, strokeLinejoin: 'round' as const, strokeLinecap: 'round' as const }
const dashed = { ...stroke, strokeWidth: 1, strokeDasharray: '3 3' }

const FIGURES: { name: string; tex: string; art: ReactNode }[] = [
  {
    name: 'Circle',
    tex: '$A = \\pi r^2$ and $C = 2\\pi r$',
    art: (
      <>
        <circle cx="60" cy="45" r="32" {...stroke} />
        <line x1="60" y1="45" x2="92" y2="45" {...stroke} />
        <circle cx="60" cy="45" r="1.6" fill="currentColor" />
        <T x={76} y={40}>r</T>
      </>
    ),
  },
  {
    name: 'Rectangle',
    tex: '$A = \\ell w$',
    art: (
      <>
        <rect x="16" y="20" width="88" height="48" {...stroke} />
        <T x={60} y={84}>ℓ</T>
        <T x={112} y={48} anchor="start">w</T>
      </>
    ),
  },
  {
    name: 'Triangle',
    tex: '$A = \\tfrac{1}{2} b h$',
    art: (
      <>
        <polygon points="14,74 106,74 82,14" {...stroke} />
        <line x1="82" y1="14" x2="82" y2="74" {...dashed} />
        <polyline points="82,67 75,67 75,74" {...stroke} strokeWidth="0.9" />
        <T x={90} y={48} anchor="start">h</T>
        <T x={60} y={86}>b</T>
      </>
    ),
  },
  {
    name: 'Pythagorean theorem',
    tex: '$c^2 = a^2 + b^2$',
    art: (
      <>
        <polygon points="14,74 106,74 106,14" {...stroke} />
        <polyline points="106,66 98,66 98,74" {...stroke} strokeWidth="0.9" />
        <T x={60} y={86}>b</T>
        <T x={114} y={48} anchor="start">a</T>
        <T x={52} y={38}>c</T>
      </>
    ),
  },
  {
    name: 'Special right triangles',
    tex: '',
    art: null,
  },
  {
    name: 'Rectangular solid',
    tex: '$V = \\ell w h$',
    art: (
      <>
        <rect x="14" y="34" width="62" height="42" {...stroke} />
        <polyline points="14,34 36,16 98,16 76,34" {...stroke} />
        <polyline points="98,16 98,58 76,76" {...stroke} />
        <polyline points="14,76 36,58 98,58" {...dashed} />
        <line x1="36" y1="16" x2="36" y2="58" {...dashed} />
        <T x={45} y={88}>ℓ</T>
        <T x={92} y={72} anchor="start">w</T>
        <T x={104} y={40} anchor="start">h</T>
      </>
    ),
  },
  {
    name: 'Cylinder',
    tex: '$V = \\pi r^2 h$',
    art: (
      <>
        <ellipse cx="55" cy="18" rx="32" ry="9" {...stroke} />
        <path d="M23 18 V68 A32 9 0 0 0 87 68 V18" {...stroke} />
        <path d="M23 68 A32 9 0 0 1 87 68" {...dashed} />
        <line x1="55" y1="18" x2="87" y2="18" {...stroke} />
        <T x={71} y={14}>r</T>
        <T x={94} y={46} anchor="start">h</T>
      </>
    ),
  },
  {
    name: 'Sphere',
    tex: '$V = \\tfrac{4}{3}\\pi r^3$',
    art: (
      <>
        <circle cx="60" cy="45" r="32" {...stroke} />
        <path d="M28 45 A32 9 0 0 0 92 45" {...stroke} />
        <path d="M28 45 A32 9 0 0 1 92 45" {...dashed} />
        <line x1="60" y1="45" x2="92" y2="45" {...stroke} />
        <circle cx="60" cy="45" r="1.6" fill="currentColor" />
        <T x={76} y={41}>r</T>
      </>
    ),
  },
  {
    name: 'Cone',
    tex: '$V = \\tfrac{1}{3}\\pi r^2 h$',
    art: (
      <>
        <path d="M60 8 L24 68 A36 10 0 0 0 96 68 Z" {...stroke} />
        <path d="M24 68 A36 10 0 0 1 96 68" {...dashed} />
        <line x1="60" y1="8" x2="60" y2="68" {...dashed} />
        <line x1="60" y1="68" x2="96" y2="68" {...stroke} />
        <T x={44} y={42}>h</T>
        <T x={78} y={64}>r</T>
      </>
    ),
  },
  {
    name: 'Pyramid',
    tex: '$V = \\tfrac{1}{3} \\ell w h$',
    art: (
      <>
        <polygon points="14,76 78,76 104,58 40,58" {...dashed} />
        <polyline points="14,76 78,76 104,58" {...stroke} />
        <polyline points="55,8 14,76" {...stroke} />
        <polyline points="55,8 78,76" {...stroke} />
        <polyline points="55,8 104,58" {...stroke} />
        <line x1="55" y1="8" x2="55" y2="67" {...dashed} />
        <T x={46} y={92}>ℓ</T>
        <T x={96} y={76} anchor="start">w</T>
        <T x={60} y={42} anchor="start">h</T>
      </>
    ),
  },
]

/** The two special right triangles share one cell, as on the official sheet. */
function SpecialTriangles() {
  return (
    <svg viewBox="0 0 240 90" role="img" aria-label="30-60-90 and 45-45-90 triangles" className="h-24 w-full">
      {/* 30-60-90 */}
      <polygon points="10,74 108,74 108,17" {...stroke} />
      <polyline points="108,66 100,66 100,74" {...stroke} strokeWidth="0.9" />
      <T x={30} y={70} anchor="start">30°</T>
      <T x={96} y={34} anchor="end">60°</T>
      <T x={116} y={48} anchor="start">x</T>
      <T x={59} y={86}>x√3</T>
      <T x={50} y={38}>2x</T>
      {/* 45-45-90 */}
      <polygon points="150,74 226,74 150,12" {...stroke} />
      <polyline points="150,66 158,66 158,74" {...stroke} strokeWidth="0.9" />
      <T x={198} y={70} anchor="start">45°</T>
      <T x={154} y={34} anchor="start">45°</T>
      <T x={144} y={48} anchor="end">s</T>
      <T x={188} y={86}>s</T>
      <T x={198} y={40} anchor="start">s√2</T>
    </svg>
  )
}

const FACTS = [
  'The number of degrees of arc in a circle is $360$.',
  'The number of radians of arc in a circle is $2\\pi$.',
  'The sum of the measures in degrees of the angles of a triangle is $180$.',
]

export function ReferenceSheet({ onClose }: { onClose: () => void }) {
  const normal = FIGURES.filter(f => f.name !== 'Special right triangles')
  const cell = (f: (typeof FIGURES)[number]) => (
    <li key={f.name} className="flex flex-col items-center gap-1 text-center">
      <svg viewBox="0 0 120 96" role="img" aria-label={f.name} className="h-24 w-full">
        {f.art}
      </svg>
      <SatMath text={f.tex} className="text-sm [&_p]:my-0" />
    </li>
  )
  return (
    <div role="dialog" aria-modal="true" aria-label="Reference sheet" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="max-h-[90vh] w-full max-w-4xl space-y-4 overflow-y-auto rounded-lg border bg-[var(--background,#fff)] p-5 shadow-xl">
        <div className="flex items-center justify-between border-b pb-3">
          <h2 className="text-lg font-semibold">Reference</h2>
          <button type="button" onClick={onClose} className="rounded-md border px-3 py-1 text-sm">
            Close
          </button>
        </div>
        <ul aria-label="Formulas" className="m-0 grid list-none grid-cols-2 gap-x-4 gap-y-5 p-0 sm:grid-cols-4">
          {normal.slice(0, 4).map(cell)}
          <li className="col-span-2 flex flex-col items-center gap-1 text-center sm:col-span-4">
            <SpecialTriangles />
            <SatMath
              text="$30^\circ$-$60^\circ$-$90^\circ$ sides $x,\ x\sqrt{3},\ 2x$ $\quad$ $45^\circ$-$45^\circ$-$90^\circ$ sides $s,\ s,\ s\sqrt{2}$"
              className="text-sm [&_p]:my-0"
            />
          </li>
          {normal.slice(4).map(cell)}
        </ul>
        <ul aria-label="Facts" className="m-0 list-disc space-y-1 border-t pt-3 pl-5 text-sm">
          {FACTS.map(f => (
            <li key={f}>
              <SatMath text={f} className="[&_p]:my-0" />
            </li>
          ))}
        </ul>
        <p className="text-xs text-[var(--muted-foreground,#6b7280)]">Length, area and volume formulas as printed on the digital SAT reference sheet.</p>
      </div>
    </div>
  )
}
