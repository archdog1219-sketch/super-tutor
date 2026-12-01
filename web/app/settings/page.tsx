'use client'

import { DesmosKeyForm } from '@/features/sat/tools/DesmosKeyForm'
import { ProviderSettings } from '@/features/sat/settings/ProviderSettings'
import { UsageMeter } from '@/features/sat/settings/UsageMeter'
import { HelperSettings } from '@/features/sat/settings/HelperSettings'
import { MascotSetting } from '@/features/sat/settings/MascotSetting'

export default function SettingsPage() {
  return (
    <div className="space-y-8">
      <h1 className="text-xl font-semibold">Settings</h1>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">AI service</h2>
        <ProviderSettings />
        <HelperSettings />
      </section>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Desmos calculator</h2>
        <DesmosKeyForm />
      </section>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Otto</h2>
        <MascotSetting />
      </section>
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Usage so far</h2>
        <p className="text-sm text-[var(--muted-foreground)]">Estimates, counted by this app. Your provider&apos;s own dashboard is the final word.</p>
        <UsageMeter />
      </section>
    </div>
  )
}
