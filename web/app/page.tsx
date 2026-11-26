'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { satApi } from '@/features/sat/api'

/** Send first-time students to setup and returning ones to their study plan. */
export default function SatIndex() {
  const router = useRouter()
  useEffect(() => {
    satApi
      .profile()
      .then(profile => router.replace(profile.onboarded ? '/study' : '/setup'))
      .catch(() => router.replace('/setup'))
  }, [router])
  return null
}
