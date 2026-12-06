'use client'

import React, { useEffect, useRef, type ReactNode } from 'react'
import { SatMath } from '../SatMath'
import { applyDesmosAction, parseDesmosBlocks } from '@/lib/desmos'

/** The tutor's little badge, the same blue square the Learn DECA chat uses. */
export function TutorBadge({ size = 26 }: { size?: number }) {
  return (
    <span
      aria-hidden="true"
      className="flex shrink-0 items-center justify-center rounded-[7px] bg-[var(--primary)] font-bold text-white"
      style={{ width: size, height: size, fontSize: size * 0.5 }}
    >
      S
    </span>
  )
}

/** One message. The student's sit on the right in blue; the tutor's read like a page, in the serif face, with no box. */
export function Bubble({ role, children, text, serif = true, delay = 0 }: { role: 'user' | 'assistant'; children?: ReactNode; text?: string; serif?: boolean; delay?: number }) {
  if (role === 'user') {
    return (
      <div className="anim-msg ml-auto max-w-[84%] whitespace-pre-wrap break-words rounded-2xl rounded-br-sm bg-[var(--primary)] px-3.5 py-2 text-sm leading-relaxed text-white">
        {text ?? children}
      </div>
    )
  }
  const { text: shown, actions } = text !== undefined ? parseDesmosBlocks(text) : { text: undefined, actions: [] }
  return (
    <div className={`anim-msg max-w-[94%] text-[var(--foreground)] ${serif ? 'font-serif text-[15px] leading-relaxed' : 'text-[15px] leading-[1.65]'}`} style={delay ? { animationDelay: `${delay}ms` } : undefined}>
      {shown !== undefined ? shown && <SatMath text={shown} className="[&_p]:my-1.5" /> : children}
      {actions.map((a, i) => (
        <div key={i} className="mt-2 flex items-center gap-2.5 rounded-xl border bg-[var(--primary-soft)] px-3 py-2 font-sans text-[13px] leading-snug">
          <span className="min-w-0 flex-1">
            <span className="block font-semibold">{a.note ?? 'Try this on the calculator'}</span>
            <span className="block truncate text-[var(--muted-foreground)]">{a.expressions.join('   ·   ')}</span>
          </span>
          <button type="button" onClick={() => applyDesmosAction(a)} className="shrink-0 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white transition-all hover:brightness-110 active:scale-[0.97]">
            Show on calculator
          </button>
        </div>
      ))}
    </div>
  )
}

/** The "tutor is thinking" graphic: a small spark that turns and pulses, and three dots that wave. */
export function Thinking({ label = 'Thinking' }: { label?: string }) {
  return (
    <div role="status" aria-label={`${label}…`} className="anim-msg flex items-center gap-2.5 text-[13px] font-medium text-[var(--muted-foreground)]">
      <span className="spark relative inline-flex h-6 w-6 items-center justify-center" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="22" height="22" fill="var(--primary)">
          <path d="M12 1l2.2 7.8L22 11l-7.8 2.2L12 21l-2.2-7.8L2 11l7.8-2.2z" />
        </svg>
      </span>
      <span>
        {label}
        <span className="dots ml-1" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
      </span>
    </div>
  )
}

/** Keeps the newest message in view as the conversation grows. */
export function useStickToBottom(dep: unknown) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = ref.current
    if (el) el.scrollTo?.({ top: el.scrollHeight, behavior: 'smooth' })
  }, [dep])
  return ref
}

/** The message box: a rounded card with a round send button, like the Learn DECA chat. Enter sends, Shift+Enter adds a line. */
export function Composer({
  value,
  onChange,
  onSend,
  busy,
  placeholder,
  label,
  note,
  anchorId = 'hint',
}: {
  value: string
  onChange: (v: string) => void
  onSend: () => void
  busy: boolean
  placeholder: string
  label: string
  note?: string
  /** Which tutor window this box belongs to: the octopus stands on the box of the window he is in. */
  anchorId?: string
}) {
  return (
    <form
      data-tutor-anchor={anchorId}
      className="rounded-2xl border bg-[var(--card)] p-2.5 shadow-sm transition-shadow focus-within:shadow-md focus-within:ring-1 focus-within:ring-[var(--primary)]"
      onSubmit={e => {
        e.preventDefault()
        onSend()
      }}
    >
      <textarea
        aria-label={label}
        value={value}
        rows={2}
        maxLength={1000}
        disabled={busy}
        onChange={e => onChange(e.target.value)}
        onKeyDown={e => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            onSend()
          }
        }}
        placeholder={placeholder}
        className="block w-full resize-none bg-transparent px-1 text-sm leading-relaxed outline-none focus-visible:outline-none placeholder:text-[var(--muted-foreground)] disabled:opacity-60"
      />
      <div className="mt-1 flex items-center gap-2 text-xs text-[var(--muted-foreground)]">
        {note && <span>{note}</span>}
        <button
          type="submit"
          aria-label="Send"
          disabled={busy || !value.trim()}
          className="ml-auto flex h-8 w-8 items-center justify-center rounded-full border bg-[var(--card)] text-[var(--foreground)] transition-colors hover:bg-[var(--primary)] hover:text-white disabled:opacity-40 disabled:hover:bg-[var(--card)] disabled:hover:text-[var(--foreground)]"
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </button>
      </div>
    </form>
  )
}
