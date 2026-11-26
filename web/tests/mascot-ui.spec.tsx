import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'

vi.mock('next/navigation', () => ({ usePathname: () => '/practice/' }))
vi.mock('@/lib/otto', () => ({ paint: vi.fn() }))

import { Mascot } from '@/components/Mascot'
import { MascotSetting } from '@/features/sat/settings/MascotSetting'
import { emitMascot, mascotEnabled } from '@/lib/mascot'
import { paint } from '@/lib/otto'

beforeEach(() => {
  localStorage.clear()
  vi.mocked(paint).mockClear()
})

it('shows Otto in the corner, hidden from screen readers', () => {
  render(<Mascot />)
  const otto = screen.getByTestId('otto')
  expect(otto).toHaveAttribute('aria-hidden', 'true')
  expect(otto.className).toContain('pointer-events-none')
})

it('draws the mood that matches what just happened', () => {
  render(<Mascot />)
  act(() => emitMascot('correct'))
  act(() => {
    window.dispatchEvent(new Event('resize'))
  })
  expect(vi.mocked(paint).mock.calls.at(-1)?.[2]).toMatchObject({ state: 'happy' })
  act(() => emitMascot('wrong'))
  act(() => {
    window.dispatchEvent(new Event('resize'))
  })
  expect(vi.mocked(paint).mock.calls.at(-1)?.[2]).toMatchObject({ state: 'sad' })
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
