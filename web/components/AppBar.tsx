'use client'

import React from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { ThemeToggle } from './ThemeToggle'
import { toggleTutor, useTutorState } from '@/lib/tutorStore'

const LINKS = [
  { href: '/study', label: 'Study plan' },
  { href: '/practice', label: 'Free practice' },
  { href: '/desmos', label: 'Desmos' },
  { href: '/brain', label: 'Tutor brain' },
  { href: '/review', label: 'Review misses' },
  { href: '/flagged', label: 'Flagged' },
  { href: '/gameplan', label: 'Test day plan' },
  { href: '/plan', label: 'Progress' },
  { href: '/score', label: 'Predicted score' },
  { href: '/bank', label: 'Question bank' },
  { href: '/import', label: 'Add results' },
  { href: '/settings', label: 'Settings' },
]

function Logo() {
  return (
    <svg width="28" height="28" viewBox="0 0 30 30" aria-hidden="true">
      <circle cx="15" cy="15" r="12" fill="none" stroke="#2f5bea" strokeWidth="4" />
      <path d="M15 3a12 12 0 0 1 10.4 6" stroke="#ffe259" strokeWidth="4" fill="none" strokeLinecap="round" />
      <path d="M9.5 15.5l4 4 7-8" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function AppBar() {
  const path = usePathname() ?? ''
  const { open } = useTutorState()
  return (
    <header className="sticky top-0 z-40 flex h-[52px] items-center gap-4 bg-[var(--bar)] px-5 text-white">
      <Link href="/study" className="flex shrink-0 items-center gap-2 whitespace-nowrap text-lg font-extrabold tracking-tight">
        <Logo />
        Super Tutor
      </Link>
      <nav aria-label="Main" className="ml-auto flex min-w-0 gap-1 overflow-x-auto [scrollbar-width:none]">
        {LINKS.map(l => (
          <Link
            key={l.href}
            href={l.href}
            aria-current={path.startsWith(l.href) ? 'page' : undefined}
            className={`shrink-0 whitespace-nowrap rounded px-2.5 py-1.5 text-sm font-medium ${path.startsWith(l.href) ? 'bg-white/15 text-white' : 'text-slate-300 hover:text-white'}`}
          >
            {l.label}
          </Link>
        ))}
      </nav>
      <button
        type="button"
        aria-pressed={open}
        onClick={toggleTutor}
        className={`ml-1 flex shrink-0 items-center gap-2 rounded-full px-4 py-1.5 text-sm font-semibold text-white shadow-sm transition-all hover:brightness-110 active:scale-95 ${open ? 'bg-[var(--primary)] ring-2 ring-white/40' : 'bg-[var(--primary)]'}`}
      >
        <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M12 1l2.2 7.8L22 11l-7.8 2.2L12 21l-2.2-7.8L2 11l7.8-2.2z" />
        </svg>
        Tutor
      </button>
      <ThemeToggle />
    </header>
  )
}
