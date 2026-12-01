'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { openTutor } from '@/lib/tutorStore'

/** The old "Ask tutor" page. The tutor now lives in a window opened from the blue button at the top, so old links open it. */
export default function CoachPage() {
  const router = useRouter()
  useEffect(() => {
    openTutor()
    router.replace('/study')
  }, [router])
  return <p className="text-sm text-[var(--muted-foreground)]">Opening the tutor…</p>
}
