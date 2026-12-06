import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'

import { clampGridIn, gridInProblem, QuestionCard } from '@/features/sat/practice/QuestionCard'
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

it('keeps a malformed answer as typed and says what is wrong, instead of rewriting it', () => {
  expect(clampGridIn('1.2.3')).toBe('1.2.3')
  expect(clampGridIn('1 1/2')).toBe('1 1/2')
  expect(clampGridIn('1 ')).toBe('1 ')                       // typing "1 1/2" key by key must not turn into 11/2
  expect(clampGridIn(clampGridIn('1 ') + '1')).toBe('1 1')
  for (const bad of ['1.2.3', '1/2/3', '1./2', '3/', '/4', '1 1/2']) expect(gridInProblem(bad)).not.toBeNull()
  for (const ok of ['3', '-7', '0.75', '.5', '3/4', '-3/4', '12.']) expect(gridInProblem(ok)).toBeNull()
})

it('cannot submit a malformed grid-in answer, and explains a refused character', () => {
  render(<QuestionCard question={gridQuestion} onSubmit={vi.fn()} />)
  const box = screen.getByPlaceholderText('e.g. 3/4 or 0.75')
  fireEvent.change(box, { target: { value: '3/' } })
  expect(screen.getByRole('button', { name: 'Submit' })).toBeDisabled()
  expect(screen.getByText(/Finish the fraction/)).toBeInTheDocument()
  fireEvent.change(box, { target: { value: '1e5' } })
  expect(box).toHaveValue('15')
  expect(screen.getByText(/only takes digits/)).toBeInTheDocument()
})
