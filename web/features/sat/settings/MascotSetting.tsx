'use client'

import React, { useEffect, useState } from 'react'
import { mascotEnabled, setMascotEnabled } from '@/lib/mascot'

/** Otto is a small pixel octopus in the corner. Some people find any movement distracting, so he can be switched off. */
export function MascotSetting() {
  const [on, setOn] = useState(true)
  useEffect(() => setOn(mascotEnabled()), [])
  return (
    <label className="flex items-start gap-2 text-sm">
      <input
        type="checkbox"
        checked={on}
        onChange={e => {
          setOn(e.target.checked)
          setMascotEnabled(e.target.checked)
        }}
        className="mt-1"
      />
      <span>
        <span className="block font-medium">Show Otto in the corner</span>
        <span className="block text-[var(--muted-foreground)]">
          A small octopus who cheers for right answers and droops for wrong ones. He hops around only on menu pages, never during a question, and stays still if your computer is set to reduce motion.
        </span>
      </span>
    </label>
  )
}
