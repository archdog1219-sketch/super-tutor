'use client'

import React, { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { SatMath } from '../SatMath'
import { DeepConfirm } from '../DeepConfirm'
import { OfficialExplanation } from '../practice/OfficialExplanation'
import { Bubble, Thinking, TutorBadge, useStickToBottom } from '../chat/ChatParts'
import { clearTutor, closeTutor, explainQuestion, sendTutorMessage, useTutorState, type Answered, type TutorMsg } from '@/lib/tutorStore'
import { useTutorPresence } from '@/lib/tutorPresence'
import { raiseWindow, useWindowLayer } from '@/lib/windowStack'

const SUGGESTIONS = [
  { label: 'Build me a study plan', text: 'Build me a study plan that starts with my weakest areas.' },
  { label: 'Make a set of hard geometry questions', text: 'Make me a set of 5 hard geometry questions.' },
  { label: 'Teach me Desmos regression', text: 'Show me how to do a regression in Desmos, step by step.' },
  { label: 'What should I work on?', text: 'What should I work on next, based on my results?' },
]

const VERDICT: Record<string, { box: string; title: string }> = {
  on_time: { box: 'border-green-600/40 bg-green-600/10', title: 'On pace' },
  rushed: { box: 'border-amber-500/40 bg-amber-500/10', title: 'A bit rushed' },
  over: { box: 'border-amber-500/40 bg-amber-500/10', title: 'Over time' },
  way_over: { box: 'border-red-500/40 bg-red-500/10', title: 'Well over time' },
}

const Spark = ({ size = 16 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M12 1l2.2 7.8L22 11l-7.8 2.2L12 21l-2.2-7.8L2 11l7.8-2.2z" />
  </svg>
)

function Card({ children, className = '', delay = 0 }: { children: React.ReactNode; className?: string; delay?: number }) {
  return (
    <div className={`anim-msg max-w-[94%] rounded-2xl border px-3.5 py-3 text-sm leading-snug ${className}`} style={delay ? { animationDelay: `${delay}ms` } : undefined}>
      {children}
    </div>
  )
}

function Message({ msg, onDeeper }: { msg: TutorMsg; onDeeper: (target: Answered) => void }) {
  if (msg.role === 'user')
    return (
      <div className="anim-msg ml-auto max-w-[85%] whitespace-pre-wrap break-words rounded-3xl rounded-br-lg bg-[var(--muted)] px-4 py-2.5 text-[15px] leading-7">
        {msg.text}
      </div>
    )
  switch (msg.kind) {
    case 'text':
      return <Bubble role="assistant" text={msg.text} serif={false} />
    case 'explanation':
      return (
        <div className="anim-msg max-w-[94%]">
          <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-[var(--primary)]">
            <Spark size={12} /> {msg.earlier ? 'Explanation of the previous question' : 'Explanation'}
          </p>
          <Bubble role="assistant" text={msg.text} serif={false} />
        </div>
      )
    case 'timing': {
      const v = VERDICT[msg.verdict] ?? VERDICT.on_time
      return (
        <Card className={v.box}>
          <p className="font-semibold">{`Timing: ${v.title}`}</p>
          <p>{msg.message}</p>
          {msg.tip && <p className="mt-1 text-[var(--muted-foreground)]">{msg.verdict === "rushed" ? msg.tip : `To be faster on this kind of question: ${msg.tip}`}</p>}
        </Card>
      )
    }
    case 'official':
      return (
        <div className="anim-msg max-w-[94%]">
          <OfficialExplanation questionId={msg.questionId} result={msg.result} />
        </div>
      )
    case 'method':
      return (
        <Card className="bg-[var(--card)]">
          <p className="font-semibold">How to do it on Desmos</p>
          <p className="whitespace-pre-line">{msg.text}</p>
        </Card>
      )
    case 'offer':
      return (
        <Card className="bg-[var(--primary-soft)]">
          <p className="mb-2 font-medium">Want it explained another way?</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => void explainQuestion(false, { questionId: msg.questionId, answer: msg.answer })} className="rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white transition-all hover:brightness-110 active:scale-[0.97]">
              Explain with AI
            </button>
            <button type="button" onClick={() => onDeeper({ questionId: msg.questionId, answer: msg.answer })} className="rounded-lg border bg-[var(--card)] px-3 py-1.5 text-xs font-medium transition-colors hover:bg-[var(--muted)]">
              Explain deeper
            </button>
          </div>
        </Card>
      )
    case 'changes':
      return (
        <Card className="border-[var(--primary)]/30 bg-[var(--primary-soft)]">
          <ul className="space-y-1">
            {msg.changes.map((c, i) => (
              <li key={i} className="flex gap-2">
                <span aria-hidden="true" className="text-[var(--primary)]">✓</span>
                <span>{c}</span>
              </li>
            ))}
          </ul>
        </Card>
      )
    case 'set':
      return (
        <Card className="flex items-center gap-3 bg-[var(--card)] shadow-sm">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--primary-soft)] text-[var(--primary)]">
            <Spark />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate font-semibold">{msg.set.title}</span>
            <span className="block text-xs text-[var(--muted-foreground)]">{`${msg.set.count} question${msg.set.count === 1 ? '' : 's'}${msg.set.desmos ? ' · with Desmos' : ''}`}</span>
          </span>
          <Link href={`/practice?set=${encodeURIComponent(msg.set.id)}`} onClick={closeTutorOnNarrow} className="shrink-0 rounded-lg bg-[var(--primary)] px-3 py-1.5 text-xs font-semibold text-white transition-all hover:brightness-110 active:scale-[0.97]">
            Practice this set
          </Link>
        </Card>
      )
  }
}

const closeTutorOnNarrow = () => {
  if (typeof window !== 'undefined' && window.innerWidth < 768) closeTutor() // narrower than that it covers the whole page
}

/** The tutor: opened from the blue button at the top, or by itself when a question is finished. It sees the question on screen but never gives away an open one. */
export function TutorWindow() {
  const { open, messages, busy, error, screen } = useTutorState()
  const [draft, setDraft] = useState('')
  const [confirmDeep, setConfirmDeep] = useState<Answered | null>(null) // the question an "Explain deeper" offer belongs to
  const scroller = useStickToBottom(`${messages.length}:${busy}`)
  const box = useRef<HTMLTextAreaElement>(null)
  useTutorPresence(open, 'tutor')
  const layer = useWindowLayer('tutor-window', open)

  useEffect(() => {
    document.body.dataset.tutor = open ? 'open' : ''
    return () => {
      document.body.dataset.tutor = ''
    }
  }, [open])
  useEffect(() => {
    if (open) box.current?.focus()
  }, [open])
  useEffect(() => {
    const el = box.current
    if (el) {
      el.style.height = 'auto'
      el.style.height = `${Math.min(el.scrollHeight, 160)}px`
    }
  }, [draft])

  if (!open) return null
  const send = (text: string) => {
    if (!text.trim() || busy) return
    setDraft('')
    void sendTutorMessage(text)
  }
  const looking = screen ? `${screen.question.skill_name ?? 'Question'}${screen.result ? ' · answered' : ' · open'}` : null

  return (
    <aside
      data-tutor-window
      aria-label="Tutor"
      onPointerDownCapture={() => raiseWindow('tutor-window')}
      style={{ zIndex: layer }}
      className="anim-drawer fixed bottom-0 right-0 top-[52px] flex w-[min(440px,100vw)] flex-col md:max-lg:w-[340px] border-l bg-[var(--card)] shadow-[var(--shadow)]"
    >
      <header className="flex items-center gap-2.5 border-b px-4 py-3">
        <TutorBadge size={28} />
        <div className="min-w-0 flex-1 leading-tight">
          <h2 className="text-sm font-semibold">Tutor</h2>
          {looking ? (
            <p className="truncate text-xs text-[var(--muted-foreground)]" data-testid="tutor-context">
              {`Looking at: ${looking}`}
            </p>
          ) : (
            <p className="text-xs text-[var(--muted-foreground)]">Plans, practice sets, Desmos and ideas</p>
          )}
        </div>
        <button type="button" onClick={clearTutor} aria-label="New chat" title="New chat" className="rounded-lg p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" />
          </svg>
        </button>
        <button type="button" onClick={closeTutor} aria-label="Close tutor" className="rounded-lg px-2 py-0.5 text-xl leading-none text-[var(--muted-foreground)] transition-colors hover:bg-[var(--muted)]">
          ×
        </button>
      </header>

      <div ref={scroller} className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-5 py-5">
        {messages.length === 0 && !busy && (
          <div className="m-auto w-full max-w-sm space-y-5 py-6 text-center">
            <span className="anim-pop mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--primary)] text-white">
              <Spark size={24} />
            </span>
            <h3 className="anim-rise font-serif text-2xl">What are we working on?</h3>
            <div className="grid gap-2">
              {SUGGESTIONS.map((s, i) => (
                <button
                  key={s.label}
                  type="button"
                  onClick={() => send(s.text)}
                  className="anim-rise rounded-xl border bg-[var(--card)] px-3.5 py-2.5 text-left text-sm transition-all hover:-translate-y-0.5 hover:bg-[var(--muted)] hover:shadow-sm"
                  style={{ animationDelay: `${120 + i * 70}ms` }}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map(m => (
          <Message key={m.id} msg={m} onDeeper={setConfirmDeep} />
        ))}
        {busy && <Thinking />}
        {error && (
          <p role="alert" className="anim-msg rounded-xl bg-[var(--bad)]/10 px-3 py-2 text-sm text-[var(--bad)]">
            {error}
          </p>
        )}
      </div>

      <div className="px-4 pb-4 pt-9">
        <form
          data-tutor-anchor="tutor"
          className="rounded-3xl border bg-[var(--card)] px-4 pb-2.5 pt-3 shadow-sm transition-shadow focus-within:shadow-md focus-within:ring-1 focus-within:ring-[var(--primary)]"
          onSubmit={e => {
            e.preventDefault()
            send(draft)
          }}
        >
          <textarea
            ref={box}
            aria-label="Message the tutor"
            rows={1}
            maxLength={1000}
            value={draft}
            disabled={busy}
            onChange={e => setDraft(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                send(draft)
              }
            }}
            placeholder={screen ? 'Ask about this question, your plan, or make a set…' : 'Ask anything, or ask me to make a set…'}
            className="block max-h-40 w-full resize-none bg-transparent text-[15px] leading-7 outline-none focus-visible:outline-none placeholder:text-[var(--muted-foreground)] disabled:opacity-60"
          />
          <div className="mt-1 flex items-center gap-2 text-xs text-[var(--muted-foreground)]">
            <span>{screen && !screen.result ? 'Open question: I won’t give its answer until you’ve tried it' : 'Enter to send, Shift+Enter for a new line'}</span>
            <button
              type="submit"
              aria-label="Send"
              disabled={busy || !draft.trim()}
              className="ml-auto flex h-9 w-9 items-center justify-center rounded-full bg-[var(--primary)] text-white transition-all hover:brightness-110 active:scale-90 disabled:bg-[var(--muted)] disabled:text-[var(--muted-foreground)]"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 19V5M5 12l7-7 7 7" />
              </svg>
            </button>
          </div>
        </form>
      </div>
      {confirmDeep && (
        <DeepConfirm
          title="Use your most capable model for a deeper explanation?"
          onCancel={() => setConfirmDeep(null)}
          onConfirm={() => {
            setConfirmDeep(null)
            void explainQuestion(true, confirmDeep)
          }}
        />
      )}
    </aside>
  )
}
