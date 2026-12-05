'use client'

import React, { useEffect, useRef, useState } from 'react'
import { satApi } from '../api'
import { registerCalculator, setCalculatorOpen, type DesmosAction } from '@/lib/desmos'
import { FloatingPanel } from './FloatingPanel'

/** Where the calculator page is served from. It runs in a sandboxed frame so Desmos's code is kept apart from the rest of the app. */
export const FRAME_URL = '/desmos-frame.html'

let saved: unknown = null // what was on the graph when the window was last closed, so it comes back the same

/**
 * The Desmos graphing calculator in a window you can drag and resize. The student and the tutor both put expressions on it.
 * The calculator itself runs inside a sandboxed frame; this window and the frame only exchange a few plain messages.
 */
export function DesmosCalculator() {
  const frame = useRef<HTMLIFrameElement>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let cancelled = false
    let key: string | null = null
    let expressions: string[] = []
    const post = (message: unknown) => frame.current?.contentWindow?.postMessage(message, '*')

    void satApi
      .desmosConfig()
      .then(({ key: got }) => {
        if (cancelled) return
        key = got
        if (!got)
          setProblem(
            window.location.pathname.startsWith('/desmos')
              ? 'Add your Desmos key first: paste it in the Calculator key box on this page (press "Make more questions" to see it).'
              : 'Add your Desmos key first: open the Desmos page and paste it in.'
          )
      })
      .catch(() => !cancelled && setProblem("The calculator's key could not be read."))

    const onMessage = (event: MessageEvent) => {
      if (event.source !== frame.current?.contentWindow) return // only our own calculator frame is listened to
      const m = event.data as { type?: string; expressions?: unknown; state?: unknown; message?: unknown } | null
      if (!m || typeof m !== 'object') return
      if (m.type === 'ready') {
        void satApi.desmosConfig().then(({ key: fresh }) => (fresh ?? key) && post({ type: 'init', key: fresh ?? key, state: saved }))
      } else if (m.type === 'loaded') {
        setReady(true)
        registerCalculator({ apply: (action: DesmosAction) => post({ type: 'apply', action }), read: () => expressions })
      } else if (m.type === 'update') {
        expressions = Array.isArray(m.expressions) ? m.expressions.filter((e): e is string => typeof e === 'string') : []
        saved = m.state ?? saved
      } else if (m.type === 'error') {
        setProblem(typeof m.message === 'string' ? m.message : 'The calculator could not start.')
      }
    }
    window.addEventListener('message', onMessage)
    return () => {
      cancelled = true
      window.removeEventListener('message', onMessage)
      registerCalculator(null)
    }
  }, [])

  return (
    <FloatingPanel title="Calculator" storageKey="sat-calculator-rect" onClose={() => setCalculatorOpen(false)} bare>
      {problem ? (
        <p role="alert" className="p-4 text-sm text-[var(--bad)]">
          {problem}
        </p>
      ) : (
        <div className="relative h-full w-full">
          <iframe ref={frame} src={FRAME_URL} title="Desmos graphing calculator" sandbox="allow-scripts" className="h-full w-full border-0 bg-white" />
          {!ready && <p className="pointer-events-none absolute inset-x-0 top-16 text-center text-sm text-[var(--muted-foreground)]">Loading the calculator…</p>}
        </div>
      )}
    </FloatingPanel>
  )
}
