'use client'

import { BankUploader } from '@/features/sat/bank/BankUploader'

export default function BankPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Question bank</h1>
      <p className="text-sm text-[var(--muted-foreground,#6b7280)]">
        Upload a PDF of SAT questions you own. Your AI tutor reads it and files each question by skill.
      </p>
      <BankUploader />
    </div>
  )
}
