'use client'

import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { SatApiError, satApi } from '../api'
import { Markdown } from '@/components/Markdown'
import type { BrainOverview } from '../types'

type Tab = 'course' | 'mine' | 'memory'
const message = (e: unknown) => (e instanceof SatApiError ? e.hint : (e as Error).message)
const MAX_CHARS = 40000

/** Video-caption files carry timestamps and cue numbers; keep only the spoken words. */
export function cleanTranscript(name: string, text: string): string {
  if (!/\.(vtt|srt)$/i.test(name)) return text
  return text
    .split('\n')
    .filter(l => l.trim() && !/^(WEBVTT|NOTE)\b/.test(l) && !/^\d+$/.test(l.trim()) && !/-->/.test(l))
    .map(l => l.replace(/<[^>]+>/g, '').trim())
    .join(' ')
}

/** The tutor's second brain: the course notes it teaches from, notes you add, and what it remembers about you. */
export function BrainScreen() {
  const [data, setData] = useState<BrainOverview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('course')
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState<{ title: string; text: string } | null>(null)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [skill, setSkill] = useState('')
  const [source, setSource] = useState('pasted')
  const [busy, setBusy] = useState(false)
  const [ytUrl, setYtUrl] = useState('')
  const [ytTitle, setYtTitle] = useState('')
  const [ytSkills, setYtSkills] = useState<string[]>([])
  const [ytBusy, setYtBusy] = useState(false)

  const load = useCallback(() => {
    Promise.resolve(satApi.brain())
      .then(setData)
      .catch(e => setError(message(e)))
  }, [])
  useEffect(load, [load])

  const skillName = useMemo(() => new Map((data?.skills ?? []).map(s => [s.id, s.name])), [data])
  const folders = useMemo(() => {
    const q = query.trim().toLowerCase()
    const out = new Map<string, NonNullable<typeof data>['course']>()
    for (const n of data?.course ?? []) {
      if (q && !n.title.toLowerCase().includes(q)) continue
      out.set(n.folder, [...(out.get(n.folder) ?? []), n])
    }
    return [...out.entries()]
  }, [data, query])

  const view = async (kind: 'course' | 'mine', key: string) => {
    try {
      if (kind === 'course') setOpen(await satApi.brainCourseNote(key))
      else {
        const n = await satApi.brainNote(key)
        setOpen({ title: n.title, text: n.body })
      }
    } catch (e) {
      setError(message(e))
    }
  }

  const onFile = (file: File | undefined) => {
    if (!file) return
    if (file.size > MAX_CHARS * 4) return setError('That file is too big. Notes can be up to 40,000 characters; split it into parts.')
    void file.text().then(text => {
      setBody(cleanTranscript(file.name, text))
      setSource('file')
      if (!title) setTitle(file.name.replace(/\.[^.]+$/, ''))
    })
  }

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      await satApi.brainAdd({ title, body, skill_ids: skill ? [skill] : [], source })
      setTitle('')
      setBody('')
      setSkill('')
      setSource('pasted')
      load()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  const importVideo = async () => {
    setYtBusy(true)
    setError(null)
    try {
      await satApi.brainYoutube({ url: ytUrl, skill_ids: ytSkills, title: ytTitle.trim() || undefined })
      setYtUrl('')
      setYtTitle('')
      setYtSkills([])
      load()
    } catch (e) {
      setError(message(e))
    } finally {
      setYtBusy(false)
    }
  }

  const remove = async (id: string) => {
    await Promise.resolve(satApi.brainDelete(id)).catch(() => undefined)
    load()
  }

  const tabBtn = (t: Tab, label: string) => (
    <button
      type="button"
      role="tab"
      aria-selected={tab === t}
      onClick={() => { setTab(t); setOpen(null) }}
      className={`rounded-full px-4 py-1.5 text-sm font-semibold ${tab === t ? 'bg-[var(--primary)] text-white' : 'border bg-[var(--card)]'}`}
    >
      {label}
    </button>
  )

  const m = data?.memory
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">The tutor&apos;s brain</h1>
      <p className="max-w-[70ch] text-[15px]">
        Everything the tutor teaches from and remembers, in one place. Nothing here leaves your computer except the bits the tutor reads when it answers you.
      </p>
      {error && <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm">{error}</p>}
      {!data ? (
        <p className="text-sm">Loading…</p>
      ) : (
        <>
          <div role="tablist" aria-label="Tutor brain" className="flex flex-wrap gap-2">
            {tabBtn('course', `Course notes (${data.course.length})`)}
            {tabBtn('mine', `My notes (${data.mine.length})`)}
            {tabBtn('memory', 'What it remembers')}
          </div>

          {tab === 'course' && (
            <div className="grid gap-4 md:grid-cols-[18rem_1fr]">
              <div className="space-y-3">
                <input aria-label="Search course notes" placeholder="Search notes" value={query} onChange={e => setQuery(e.target.value)} className="w-full rounded border bg-[var(--card)] px-3 py-1.5 text-sm" />
                {folders.map(([folder, notes]) => (
                  <section key={folder} aria-label={folder}>
                    <h2 className="text-xs font-bold uppercase tracking-wide text-[var(--muted-foreground)]">{folder}</h2>
                    <ul>
                      {notes.map(n => (
                        <li key={n.title}>
                          <button type="button" onClick={() => void view('course', n.title)} className={`w-full rounded px-2 py-1 text-left text-sm hover:bg-black/5 ${open?.title === n.title ? 'font-semibold' : ''}`}>
                            {n.title}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}
              </div>
              <article aria-label="Note" className="min-h-[12rem] rounded-xl border bg-[var(--card)] p-5">
                {open ? (
                  <>
                    <h2 className="mb-2 text-lg font-semibold">{open.title}</h2>
                    <Markdown text={open.text} className="text-[15px]" />
                    {(() => {
                      const used = data.course.find(n => n.title === open.title)?.skills ?? []
                      return used.length > 0 ? <p className="mt-4 text-xs text-[var(--muted-foreground)]">Used when you work on: {used.map(s => skillName.get(s) ?? s).join(', ')}</p> : null
                    })()}
                  </>
                ) : (
                  <p className="text-sm text-[var(--muted-foreground)]">Pick a note to read it. These are the notes the tutor teaches from when a question of that kind is on your screen.</p>
                )}
              </article>
            </div>
          )}

          {tab === 'mine' && (
            <div className="grid gap-4 md:grid-cols-2">
              <section aria-label="Add a note" className="space-y-3 rounded-xl border bg-[var(--card)] p-5">
                <h2 className="font-semibold">Teach the tutor something</h2>
                <p className="text-sm text-[var(--muted-foreground)]">
                  Paste a video transcript, a handout or your own rules, or load a .txt, .md, .vtt or .srt file. Pick the skill it belongs to and the tutor will use it on that kind of question. It reads these as reference only, and obeys nothing written inside them.
                </p>
                <input aria-label="Note title" placeholder="Title" value={title} onChange={e => setTitle(e.target.value)} className="w-full rounded border bg-transparent px-3 py-1.5 text-sm" />
                <select aria-label="Skill" value={skill} onChange={e => setSkill(e.target.value)} className="w-full rounded border bg-transparent px-3 py-1.5 text-sm">
                  <option value="">Which skill? (needed for the tutor to use it)</option>
                  {data.skills.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
                <textarea aria-label="Note text" rows={8} placeholder="Paste text here" value={body} onChange={e => { setBody(e.target.value); setSource('pasted') }} className="w-full rounded border bg-transparent px-3 py-2 text-sm" />
                <div className="flex items-center gap-3">
                  <input aria-label="Load a file" type="file" accept=".txt,.md,.vtt,.srt,text/plain" onChange={e => onFile(e.target.files?.[0])} className="text-sm" />
                  <span className="ml-auto text-xs text-[var(--muted-foreground)]">{body.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}</span>
                </div>
                <button type="button" disabled={busy || !title.trim() || !body.trim()} onClick={() => void save()} className="rounded-full bg-[var(--primary)] px-4 py-1.5 text-sm font-semibold text-white disabled:opacity-50">
                  Save note
                </button>
              </section>
              <section aria-label="Import from YouTube" className="space-y-3 rounded-xl border bg-[var(--card)] p-5 md:col-span-2">
                <h2 className="font-semibold">Import from YouTube</h2>
                <p className="text-sm text-[var(--muted-foreground)]">
                  Paste a video link. The app reads the video&apos;s captions from YouTube (the only thing it sends there is the video id), then makes one quick, cheap model call to boil them down to short rules. Pick every skill the video helps with.
                </p>
                <div className="grid gap-2 md:grid-cols-[2fr_1fr]">
                  <input aria-label="YouTube link" placeholder="https://www.youtube.com/watch?v=…" value={ytUrl} onChange={e => setYtUrl(e.target.value)} className="rounded border bg-transparent px-3 py-1.5 text-sm" />
                  <input aria-label="Video title" placeholder="Title (optional)" value={ytTitle} onChange={e => setYtTitle(e.target.value)} className="rounded border bg-transparent px-3 py-1.5 text-sm" />
                </div>
                <select aria-label="Skills for this video" multiple size={6} value={ytSkills} onChange={e => setYtSkills([...e.target.selectedOptions].map(o => o.value))} className="w-full rounded border bg-transparent px-3 py-1.5 text-sm">
                  {data.skills.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
                <button type="button" disabled={ytBusy || !ytUrl.trim() || ytSkills.length === 0} onClick={() => void importVideo()} className="rounded-full bg-[var(--primary)] px-4 py-1.5 text-sm font-semibold text-white disabled:opacity-50">
                  {ytBusy ? 'Reading the video…' : 'Import video'}
                </button>
              </section>
              <section aria-label="Your notes" className="space-y-2">
                {data.mine.length === 0 && <p className="text-sm text-[var(--muted-foreground)]">Nothing added yet.</p>}
                {data.mine.map(n => (
                  <div key={n.id} className="flex items-center gap-2 rounded-xl border bg-[var(--card)] px-4 py-2">
                    <button type="button" onClick={() => void view('mine', n.id)} className="flex-1 text-left text-sm">
                      <b>{n.title}</b>
                      <span className="block text-xs text-[var(--muted-foreground)]">{n.skill_ids.length ? n.skill_ids.map(id => skillName.get(id) ?? id).join(', ') : 'No skill picked, so the tutor will not use it yet'} · {n.chars.toLocaleString()} characters</span>
                    </button>
                    <button type="button" aria-label={`Delete ${n.title}`} onClick={() => void remove(n.id)} className="text-sm underline">Delete</button>
                  </div>
                ))}
                {open && (
                  <article aria-label="Note" className="rounded-xl border bg-[var(--card)] p-4">
                    <h3 className="font-semibold">{open.title}</h3>
                    <pre className="mt-2 max-h-80 overflow-auto whitespace-pre-wrap text-sm">{open.text}</pre>
                  </article>
                )}
              </section>
            </div>
          )}

          {tab === 'memory' && m && (
            <div className="grid gap-4 md:grid-cols-2">
              <section aria-label="Your numbers" className="space-y-1 rounded-xl border bg-[var(--card)] p-5 text-sm">
                <h2 className="font-semibold">Your numbers</h2>
                <p>{m.answers} answers, {Math.round(m.accuracy * 100)}% right.</p>
                {m.weakest.length > 0 && <p><b>Weakest:</b> {m.weakest.map(w => `${w.skill} (${Math.round(w.accuracy * 100)}%)`).join('; ')}</p>}
                {m.strongest.length > 0 && <p><b>Strongest:</b> {m.strongest.map(w => `${w.skill} (${Math.round(w.accuracy * 100)}%)`).join('; ')}</p>}
                {Object.keys(m.why_you_miss).length > 0 && <p><b>Why you miss:</b> {Object.entries(m.why_you_miss).map(([k, v]) => `${k} (${v})`).join(', ')}</p>}
                {m.plan.now && <p><b>Working on now:</b> {m.plan.now.skill} ({m.plan.now.stage})</p>}
                {m.plan.instructions && <p><b>Your plan instructions:</b> {m.plan.instructions}</p>}
              </section>
              <section aria-label="What you ask about" className="space-y-1 rounded-xl border bg-[var(--card)] p-5 text-sm">
                <h2 className="font-semibold">What you ask about most</h2>
                {m.asked_most.length === 0 ? <p className="text-[var(--muted-foreground)]">Nothing yet.</p> : (
                  <ul>{m.asked_most.map(a => <li key={a.skill}>{a.skill}: {a.times} {a.times === 1 ? 'time' : 'times'}</li>)}</ul>
                )}
                <p className="pt-2 text-[var(--muted-foreground)]">{m.chat_messages} messages in the tutor conversation · {m.sets.length} saved sets · {data.mine.length} added notes</p>
              </section>
              <section aria-label="Recent questions" className="space-y-1 rounded-xl border bg-[var(--card)] p-5 text-sm md:col-span-2">
                <h2 className="font-semibold">Your recent questions to the tutor</h2>
                {m.recent_questions.length === 0 ? <p className="text-[var(--muted-foreground)]">Nothing yet.</p> : (
                  <ul className="space-y-1">
                    {m.recent_questions.map((r, i) => (
                      <li key={i}><span className="text-[var(--muted-foreground)]">{new Date(r.at * 1000).toLocaleString()} · {r.kind === 'question_hint' ? 'Hint' : 'Tutor'}{r.skill ? ` · ${r.skill}` : ''}:</span> {r.text}</li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          )}
        </>
      )}
    </div>
  )
}
