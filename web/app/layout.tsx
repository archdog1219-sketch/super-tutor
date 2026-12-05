import type { ReactNode } from 'react'
import { Public_Sans, Source_Serif_4 } from 'next/font/google'
import { AppBar } from '@/components/AppBar'
import { PlanBanner } from '@/features/sat/PlanBanner'
import { Mascot } from '@/components/Mascot'
import { TutorWindow } from '@/features/sat/tutor/TutorWindow'
import { THEME_INIT_SCRIPT } from '@/components/ThemeToggle'
import './globals.css'

// Fonts are downloaded once at build time and bundled, so the running app never contacts a font server.
const sans = Public_Sans({ subsets: ['latin'], variable: '--font-sans', display: 'swap' })
const serif = Source_Serif_4({ subsets: ['latin'], variable: '--font-serif', display: 'swap' })

export const metadata = { title: 'Super Tutor', description: 'A private study app with an AI tutor.' }

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-screen">
        <AppBar />
        <TutorWindow />
        <Mascot />
        <main className="paper min-h-[calc(100vh-52px)]">
          <div className="mx-auto w-full max-w-[78rem] space-y-5 px-4 py-6 sm:px-8"><PlanBanner />{children}</div>
        </main>
      </body>
    </html>
  )
}
