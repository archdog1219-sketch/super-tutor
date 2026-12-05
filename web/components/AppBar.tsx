'use client'

import React, { useEffect, useRef } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { ThemeToggle } from './ThemeToggle'
import { toggleTutor, useTutorState } from '@/lib/tutorStore'

const LINKS = [
  { href: '/study', label: 'Study plan' },
  { href: '/practice', label: 'Free practice' },
  { href: '/review', label: 'Review misses' },
  { href: '/plan', label: 'Progress', narrow: true },
  { href: '/desmos', label: 'Desmos', narrow: true },
  { href: '/settings', label: 'Settings' },
]
/** The rest live under "More", so the bar fits a small window without hiding anything. */
/** Below 880px wide the bar can't fit every main link: these move into More. */
const NARROW = [
  { href: '/plan', label: 'Progress' },
  { href: '/desmos', label: 'Desmos' },
]
const MORE = [
  { href: '/brain', label: 'Tutor brain' },
  { href: '/flagged', label: 'Flagged' },
  { href: '/gameplan', label: 'Test day plan' },
  { href: '/score', label: 'Predicted score' },
  { href: '/bank', label: 'Question bank' },
  { href: '/import', label: 'Add results' },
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
  const more = useRef<HTMLDetailsElement>(null)
  useEffect(() => more.current?.removeAttribute('open'), [path]) // a new page closes the menu
  useEffect(() => {
    const close = (e: Event) => {
      if (!more.current?.open) return
      if (e instanceof KeyboardEvent ? e.key !== 'Escape' : more.current.contains(e.target as Node)) return
      const hadFocus = more.current.contains(document.activeElement)
      more.current.removeAttribute('open')
      if (hadFocus) more.current.querySelector('summary')?.focus() // don't leave focus on a hidden link
    }
    document.addEventListener('pointerdown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('keydown', close)
    }
  }, [])
  return (
    <header className="sticky top-0 z-40 flex h-[52px] items-center gap-3 bg-[var(--bar)] px-4 text-white">
      <Link href="/study" className="flex shrink-0 items-center gap-2 whitespace-nowrap text-lg font-extrabold tracking-tight">
        <Logo />
        <span className="max-[1100px]:sr-only">Super Tutor</span>
      </Link>
      <nav aria-label="Main" className="ml-auto flex items-center gap-1">
        {LINKS.map(l => (
          <Link
            key={l.href}
            href={l.href}
            aria-current={path.startsWith(l.href) ? 'page' : undefined}
            className={`${'narrow' in l ? 'max-[879px]:hidden ' : ''}shrink-0 whitespace-nowrap rounded px-2 py-1.5 text-sm font-medium ${path.startsWith(l.href) ? 'bg-white/15 text-white' : 'text-slate-300 hover:text-white'}`}
          >
            {l.label}
          </Link>
        ))}
        <details ref={more} className="relative">
          <summary
            className={`flex cursor-pointer list-none items-center gap-1 whitespace-nowrap rounded px-2 py-1.5 text-sm font-medium ${MORE.some(l => path.startsWith(l.href)) ? 'bg-white/15 text-white' : 'text-slate-300 hover:text-white'}`}
          >
            More
            <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="currentColor" strokeWidth="1.5" fill="none" /></svg>
          </summary>
          <div className="absolute right-0 top-full z-50 mt-1 min-w-44 rounded-md border border-[var(--border)] bg-[var(--card)] py-1 text-[var(--foreground)] shadow-lg">
            {NARROW.map(l => (
              <Link
                key={l.href}
                href={l.href}
                onClick={() => more.current?.removeAttribute('open')}
                aria-current={path.startsWith(l.href) ? 'page' : undefined}
                className={`hidden max-[879px]:block whitespace-nowrap px-3 py-1.5 text-sm hover:bg-black/5 dark:hover:bg-white/10 ${path.startsWith(l.href) ? 'font-semibold' : ''}`}
              >
                {l.label}
              </Link>
            ))}
            {MORE.map(l => (
              <Link
                key={l.href}
                href={l.href}
                onClick={() => more.current?.removeAttribute('open')}
                aria-current={path.startsWith(l.href) ? 'page' : undefined}
                className={`block whitespace-nowrap px-3 py-1.5 text-sm hover:bg-black/5 dark:hover:bg-white/10 ${path.startsWith(l.href) ? 'font-semibold' : ''}`}
              >
                {l.label}
              </Link>
            ))}
          </div>
        </details>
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
