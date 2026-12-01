'use client'

import React, { useEffect, useRef, useState } from 'react'
import { satApi } from '../api'
import { loadDesmos, registerCalculator, setCalculatorOpen } from '@/lib/desmos'
import { FloatingPanel } from './FloatingPanel'

let saved: unknown = null // what was on the graph when the window was closed, so it comes back the same

/** The Desmos graphing calculator in a window you can drag and resize. The student and the tutor both put expressions on it. */
export function DesmosCalculator() {
  const host = useRef<HTMLDivElement>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let cancelled = false
    let stop: (() => void) | null = null
    void (async () => {
      try {
        const { key } = await satApi.desmosConfig()
        if (!key) return setProblem('Add your Desmos key first: open the Desmos page and paste it in.')
        const Desmos = await loadDesmos(key)
        if (cancelled || !host.current) return
        const calc = Desmos.GraphingCalculator(host.current, { keypad: true, expressions: true, settingsMenu: false, zoomButtons: true, expressionsCollapsed: false })
        if (saved) calc.setState(saved)
        registerCalculator(calc)
        setReady(true)
        const watcher = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => calc.resize())
        watcher?.observe(host.current)
        stop = () => {
          watcher?.disconnect()
          saved = calc.getState()
          registerCalculator(null)
          calc.destroy()
        }
      } catch (e) {
        if (!cancelled) setProblem((e as Error).message)
      }
    })()
    return () => {
      cancelled = true
      stop?.()
    }
  }, [])

  return (
    <FloatingPanel title="Calculator" storageKey="sat-calculator-rect" onClose={() => setCalculatorOpen(false)} bare>
      {problem ? (
        <p role="alert" className="p-4 text-sm text-[var(--bad)]">
          {problem}
        </p>
      ) : (
        <>
          <div ref={host} data-testid="desmos-host" className="h-full w-full" />
          {!ready && <p className="absolute inset-x-0 top-16 text-center text-sm text-[var(--muted-foreground)]">Loading the calculator…</p>}
        </>
      )}
    </FloatingPanel>
  )
}
