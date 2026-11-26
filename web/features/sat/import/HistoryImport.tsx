'use client'

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { SatApiError, satApi } from '../api'
import type { HistoryPreview, SatSource } from '../types'

interface Props {
  source: SatSource
  /** Called after answers were saved, so a parent can refresh. */
  onDone?: () => void
}

const WHERE: Record<SatSource, string> = {
  practice_test: 'your score report (Bluebook, a College Board practice test, or a school test)',
  prep_course: 'your course or app (Khan Academy, a tutoring site, a school course)',
  other: 'whatever you have: a spreadsheet, a list of what you missed, screenshots',
}

const buttonCls = 'rounded border px-3 py-1.5 text-sm'

/** Any AI chat can turn results into the app's format: copy a prompt, paste its reply back, check it, import it. */
export function HistoryImport({ source, onDone }: Props) {
  const [prompt, setPrompt] = useState('')
  const [reply, setReply] = useState('')
  const [copied, setCopied] = useState<'prompt' | 'fix' | null>(null)
  const [check, setCheck] = useState<HistoryPreview | null>(null)
  const [added, setAdded] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setPrompt('')
    setReply('')
    setCheck(null)
    setAdded(null)
    setError(null)
    satApi.handoffPrompt(source).then(r => setPrompt(r.prompt)).catch(() => setError('Could not load the prompt. Try again.'))
  }, [source])

  const copy = async (text: string, which: 'prompt' | 'fix') => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(which)
    } catch {
      setError('Could not copy. Select the text and copy it by hand.')
    }
  }
  const run = async (task: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    try {
      await task()
    } catch (e) {
      setError(e instanceof SatApiError ? e.hint : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (added !== null)
    return (
      <section aria-label="Import finished" className="space-y-3">
        <p className="text-base font-semibold">
          {added > 0 ? `Added ${added} answers.` : 'Those answers are already in the app, so nothing new was added.'}
        </p>
        <div className="flex gap-2">
          <Link href="/plan" className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
            See my plan
          </Link>
          <Link href="/practice" className={`${buttonCls} py-2`}>
            Start practicing
          </Link>
        </div>
      </section>
    )

  return (
    <section aria-label="Import your results" className="space-y-5">
      <div className="space-y-2">
        <h3 className="font-semibold">1. Copy this prompt</h3>
        <p className="max-w-[70ch] text-sm text-[var(--muted-foreground)]">
          Paste it into an AI chat you already use (ChatGPT, Claude, Gemini), then give it {WHERE[source]}. It will reply with your
          results in a format this app can read.
        </p>
        <textarea readOnly aria-label="Prompt to copy" value={prompt} rows={5} className="w-full rounded border bg-[var(--card)] p-2 font-mono text-xs" />
        <div className="flex items-center gap-3">
          <button type="button" onClick={() => void copy(prompt, 'prompt')} disabled={!prompt} className={buttonCls}>
            Copy the prompt
          </button>
          {copied === 'prompt' && <span role="status" className="text-sm text-[var(--ok)]">Copied</span>}
        </div>
      </div>

      <div className="space-y-2">
        <h3 className="font-semibold">2. Paste its reply here</h3>
        <textarea
          aria-label="Paste the reply here"
          value={reply}
          onChange={e => {
            setReply(e.target.value)
            setCheck(null)
          }}
          rows={6}
          className="w-full rounded border bg-[var(--card)] p-2 font-mono text-xs"
        />
        <button
          type="button"
          disabled={!reply.trim() || busy}
          onClick={() => void run(async () => setCheck(await satApi.previewHistory(reply)))}
          className={buttonCls}
        >
          Check it
        </button>
      </div>

      {error && (
        <p role="alert" className="rounded border border-red-500/40 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}

      {check && !check.ok && (
        <div role="alert" className="space-y-2 rounded border border-red-500/40 bg-red-500/10 p-3 text-sm">
          <p className="font-semibold">That reply could not be read.</p>
          <ul className="list-disc pl-5">
            {check.errors.slice(0, 5).map(e => (
              <li key={e}>{e}</li>
            ))}
          </ul>
          {check.fix_prompt && (
            <button type="button" onClick={() => void copy(check.fix_prompt!, 'fix')} className={buttonCls}>
              Copy a message to send back
            </button>
          )}
          {copied === 'fix' && <span className="ml-2 text-[var(--ok)]">Copied. Send it to the AI and paste its new reply above.</span>}
        </div>
      )}

      {check?.ok && check.preview && (
        <div className="space-y-3 rounded border bg-[var(--card)] p-4">
          <p className="text-[15px]">
            {`Found ${check.preview.total} answers from ${check.preview.tests} test${check.preview.tests === 1 ? '' : 's'}: ${check.preview.misses} wrong.`}
            {check.preview.unmapped_skills > 0 &&
              ` ${check.preview.unmapped_skills} skill${check.preview.unmapped_skills === 1 ? '' : 's'} couldn't be matched; those still count toward your total.`}
          </p>
          <button
            type="button"
            data-bouncy
            disabled={busy}
            onClick={() => void run(async () => (setAdded((await satApi.commitHistory(reply)).inserted), onDone?.()))}
            className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white"
          >
            {`Import ${check.preview.total} answers`}
          </button>
        </div>
      )}
    </section>
  )
}
