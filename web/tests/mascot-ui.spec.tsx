import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

vi.mock('next/navigation', () => ({ usePathname: () => '/practice/' }))
vi.mock('@/lib/otto', () => ({ paint: vi.fn(), paintRagdoll: vi.fn() }))

import { Mascot } from '@/components/Mascot'
import { MascotSetting } from '@/features/sat/settings/MascotSetting'
import { emitMascot, mascotEnabled, onMascot } from '@/lib/mascot'
import { resetTutorPresence, tutorOpened } from '@/lib/tutorPresence'
import { paint } from '@/lib/otto'

beforeEach(() => {
  resetTutorPresence()
  tutorOpened() // he only appears while a tutor chat is open
  localStorage.clear()
  vi.mocked(paint).mockClear()
})

it('shows Otto in the corner, hidden from screen readers', () => {
  render(<Mascot />)
  const otto = screen.getByTestId('otto')
  expect(otto).toHaveAttribute('aria-hidden', 'true')
  expect(otto.className).toContain('pointer-events-none')
})

it('draws the mood that matches what just happened', async () => {
  render(<Mascot />)
  act(() => emitMascot('correct'))
  await vi.waitFor(() => expect(vi.mocked(paint).mock.calls.at(-1)?.[2]).toMatchObject({ state: 'happy' }), { timeout: 1500 })
  act(() => emitMascot('wrong'))
  await vi.waitFor(() => expect(vi.mocked(paint).mock.calls.at(-1)?.[2]).toMatchObject({ state: 'sad' }), { timeout: 1500 })
})

it('a click pokes him, and the poke shows', async () => {
  const seen: string[] = []
  const off = onMascot(e => seen.push(e))
  render(<Mascot />)
  const canvas = screen.getByTestId('otto').querySelector('canvas')!
  fireEvent.pointerDown(canvas, { clientX: 100, clientY: 100 })
  fireEvent.pointerUp(window, { clientX: 100, clientY: 100 })
  expect(seen).toContain('poke')
  await vi.waitFor(() => expect(vi.mocked(paint).mock.calls.at(-1)?.[2]).toMatchObject({ state: 'poke' }), { timeout: 1500 })
  off()
})

it('he stays in the chat: dragging him does nothing, and only a click pokes him', () => {
  const seen: string[] = []
  const off = onMascot(e => seen.push(e))
  render(<Mascot />)
  const canvas = screen.getByTestId('otto').querySelector('canvas')!
  fireEvent.pointerDown(canvas, { clientX: 100, clientY: 100 })
  fireEvent.pointerMove(window, { clientX: 160, clientY: 60 })
  fireEvent.pointerUp(window, { clientX: 160, clientY: 60 })
  expect(seen).not.toContain('poke')
  off()
})

it('does not draw anything when he is switched off, and comes back when switched on', () => {
  localStorage.setItem('supertutor.mascot', 'off')
  render(<><Mascot /><MascotSetting /></>)
  expect(screen.queryByTestId('otto')).toBeNull()
  fireEvent.click(screen.getByRole('checkbox', { name: /Show Otto in the corner/ }))
  expect(screen.getByTestId('otto')).toBeInTheDocument()
  expect(mascotEnabled()).toBe(true)
  fireEvent.click(screen.getByRole('checkbox', { name: /Show Otto in the corner/ }))
  expect(screen.queryByTestId('otto')).toBeNull()
  expect(mascotEnabled()).toBe(false)
})

it('the settings switch reflects the saved choice', () => {
  localStorage.setItem('supertutor.mascot', 'off')
  render(<MascotSetting />)
  expect(screen.getByRole('checkbox', { name: /Show Otto in the corner/ })).not.toBeChecked()
})

it('only shows up while a tutor chat is open', () => {
  resetTutorPresence()
  const { rerender } = render(<Mascot />)
  expect(screen.queryByTestId('otto')).toBeNull()
  act(() => tutorOpened())
  rerender(<Mascot />)
  expect(screen.getByTestId('otto')).toBeInTheDocument()
})
