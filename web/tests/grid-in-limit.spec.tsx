import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'

import { clampGridIn, QuestionCard } from '@/features/sat/practice/QuestionCard'
import type { PublicQuestion } from '@/features/sat/types'

const gridQuestion: PublicQuestion = {
  id: 'g1', skill_id: 'linear-equations-in-one-variable', kind: 'grid_in', difficulty: 'easy', stem_latex: 'What is x?', choices: null,
}

it('keeps a positive grid-in answer to the real SAT limit of 5 characters', () => {
  expect(clampGridIn('123456')).toBe('12345')
  expect(clampGridIn('1234.5678')).toBe('1234.')   // the decimal point counts as one of the 5
})

it('allows a 6th character only for a leading minus sign', () => {
  expect(clampGridIn('-123456')).toBe('-12345')
  expect(clampGridIn('-1234.5')).toBe('-1234.')
})

it('strips characters the real answer box would never accept', () => {
  expect(clampGridIn('12a3%')).toBe('123')
})

it('the rendered answer box cannot be typed past the real limit', () => {
  render(<QuestionCard question={gridQuestion} onSubmit={vi.fn()} />)
  const box = screen.getByPlaceholderText('e.g. 3/4 or 0.75')
  fireEvent.change(box, { target: { value: '123456789' } })
  expect(box).toHaveValue('12345')
})

it('takes only one decimal point or fraction slash', () => {
  expect(clampGridIn('1.2.3')).toBe('1.23')
  expect(clampGridIn('1/2/3')).toBe('1/23')
  expect(clampGridIn('1./2')).toBe('1.2')
})
