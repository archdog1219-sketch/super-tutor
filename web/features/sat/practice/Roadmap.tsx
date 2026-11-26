'use client'

import React from 'react'
import type { MasteryView, RoadmapArea, RoadmapItem } from '../types'

interface Props {
  mastery: MasteryView
  /** An area picked by hand on the roadmap; null follows the current one. */
  selected: string | null
  onSelect: (domainId: string | null) => void
  onStartQuiz: (quizId: string) => void
  onSkip: (domainId: string) => void
  onUnskip: (domainId: string) => void
  onChangeTrack: () => void
}

const stepBase = 'flex items-center gap-2 border px-3 py-1.5 text-sm first:rounded-l last:rounded-r -ml-px first:ml-0'

function Marker({ children, tone }: { children: React.ReactNode; tone: 'done' | 'current' | 'todo' }) {
  const cls =
    tone === 'done' || tone === 'current'
      ? 'border-[var(--primary)] bg-[var(--primary)] text-white'
      : 'border-current text-[var(--muted-foreground)]'
  return (
    <span aria-hidden="true" className={`flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full border-[1.5px] text-xs font-bold ${cls}`}>
      {children}
    </span>
  )
}

function Step({ item, number, current, area, onStartQuiz }: { item: RoadmapItem; number: number; current: boolean; area: RoadmapArea; onStartQuiz: (id: string) => void }) {
  if (item.kind !== 'skill') {
    const label = item.kind === 'test' ? 'Area test' : 'Checkpoint'
    const passed = item.status === 'passed'
    return (
      <li data-testid={`box-${item.id}`} data-status={item.status} className="contents">
        <button
          type="button"
          aria-label={`${label} quiz`}
          title={passed ? `${label} (passed)` : `${label}: you can take it any time`}
          onClick={() => item.quiz_id && onStartQuiz(item.quiz_id)}
          className={`${stepBase} bg-[var(--card)] hover:border-[var(--primary)] ${passed ? 'border-[var(--ok)] text-[var(--ok)]' : 'border-[var(--border)] text-[var(--muted-foreground)]'} ${item.status === 'ready' ? 'font-semibold !text-[var(--foreground)]' : ''}`}
        >
          {passed && <span aria-hidden="true">✓</span>}
          {label}
        </button>
      </li>
    )
  }
  const done = item.status === 'done'
  return (
    <li
      data-testid={`box-${item.id}`}
      data-status={item.status}
      aria-current={current ? 'step' : undefined}
      className={`${stepBase} ${current ? 'border-[var(--primary)] bg-[var(--primary-soft)] font-bold shadow-[inset_0_-3px_0_var(--primary)]' : 'border-[var(--border)] bg-[var(--card)]'} ${done || current ? '' : 'text-[var(--muted-foreground)]'}`}
    >
      <Marker tone={done ? 'done' : current ? 'current' : 'todo'}>{done ? '✓' : number}</Marker>
      {item.name}
    </li>
  )
}

/** Five boxes for a skill's last five answers, oldest first. */
export function Pips({ recent, window }: { recent: boolean[]; window: number }) {
  const label = recent.length ? `Your last ${recent.length} answers on this skill: ${recent.map(r => (r ? 'right' : 'wrong')).join(', ')}` : 'No answers on this skill yet'
  return (
    <div role="img" aria-label={label} className="flex gap-1.5">
      {Array.from({ length: window }, (_, i) => {
        const r = recent[i]
        return (
          <span
            key={i}
            data-testid="pip"
            data-result={r === undefined ? 'none' : r ? 'right' : 'wrong'}
            className={`flex h-[26px] w-[26px] items-center justify-center rounded border text-[13px] font-extrabold ${r === undefined ? 'border-[var(--border)] bg-[var(--card)]' : r ? 'border-[var(--ok)] bg-[var(--ok)] text-white' : 'border-[var(--bad)] bg-[var(--bad)] text-white'}`}
          >
            {r === undefined ? '' : r ? '✓' : '✗'}
          </span>
        )
      })}
    </div>
  )
}

/** Where you are: the areas, the skills in this area in order, and what finishes the skill you are on. */
export function Roadmap({ mastery, selected, onSelect, onStartQuiz, onSkip, onUnskip, onChangeTrack }: Props) {
  const shown = selected ?? mastery.current
  const area = mastery.domains.find(d => d.id === shown)
  const skills = area?.items.filter(i => i.kind === 'skill') ?? []
  const doneSkills = skills.filter(i => i.status === 'done').length
  const skill = skills.find(i => i.id === area?.current_skill)
  const test = area?.items.find(i => i.kind === 'test')
  let n = 0

  return (
    <section aria-label="Where you are" className="space-y-3 rounded border bg-[var(--card)] px-5 py-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
        <div role="group" aria-label="Areas" className="flex flex-wrap gap-x-5">
          {mastery.domains.map(d => (
            <button
              key={d.id}
              type="button"
              aria-current={d.id === shown ? 'step' : undefined}
              onClick={() => onSelect(d.id === mastery.current ? null : d.id)}
              className={`border-b-[3px] py-1.5 text-sm font-semibold ${d.id === shown ? 'border-[var(--primary)] text-[var(--foreground)]' : 'border-transparent text-[var(--muted-foreground)] hover:text-[var(--foreground)]'} ${d.status === 'mastered' ? '!text-[var(--ok)]' : ''}`}
            >
              {d.name}
              {d.status === 'mastered' && <span aria-hidden="true"> ✓</span>}
              {d.status === 'skipped' && <span className="font-normal"> (skipped)</span>}
            </button>
          ))}
        </div>
        <div className="ml-auto flex gap-2">
          {area && area.status === 'skipped' && (
            <button type="button" onClick={() => onUnskip(area.id)} className="rounded border px-3 py-1 text-xs">
              Resume this area
            </button>
          )}
          {area && area.status !== 'skipped' && area.status !== 'mastered' && (
            <button type="button" onClick={() => onSkip(area.id)} className="rounded border px-3 py-1 text-xs">
              Skip this area
            </button>
          )}
          <button type="button" onClick={onChangeTrack} className="rounded border px-3 py-1 text-xs">
            Change what I&apos;m practicing
          </button>
        </div>
      </div>

      {area ? (
        <>
          <ol aria-label={`${area.name}: ${doneSkills} of ${skills.length} skills done`} className="m-0 flex list-none flex-wrap p-0">
            {area.items.map(item => (
              <Step key={item.id} item={item} number={item.kind === 'skill' ? ++n : 0} current={item.id === area.current_skill} area={area} onStartQuiz={onStartQuiz} />
            ))}
          </ol>
          {area.status === 'mastered' ? (
            <p className="text-sm">{`${area.name} is mastered.`}</p>
          ) : area.status === 'skipped' ? (
            <p className="text-sm">{`${area.name} is skipped. You can still practice it any time.`}</p>
          ) : skill ? (
            <div className="flex flex-wrap items-center gap-4">
              <Pips recent={skill.recent} window={mastery.skill_window} />
              <p className="max-w-[52ch] text-[15px]">
                <b className="font-extrabold">Finish this skill:</b>{' '}
                {skill.recent_n === 0
                  ? `get ${mastery.skill_needed} of your last ${mastery.skill_window} right.`
                  : `get ${mastery.skill_needed} of your last ${mastery.skill_window} right. You have ${skill.recent_correct}.`}{' '}
                <span className="text-[13px] text-[var(--muted-foreground)]">{`${area.name}: ${doneSkills} of ${skills.length} skills done.`}</span>
              </p>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-[15px]">{`Every skill in ${area.name} is done. Take the area test to master it.`}</p>
              {test?.quiz_id && (
                <button type="button" onClick={() => onStartQuiz(test.quiz_id!)} className="rounded bg-[var(--primary)] px-4 py-2 text-sm font-medium text-white">
                  {`Take the ${area.name} area test`}
                </button>
              )}
            </div>
          )}
        </>
      ) : (
        <p className="text-sm">Every area is mastered or skipped. Practice is drawing from your weakest skills.</p>
      )}
    </section>
  )
}
