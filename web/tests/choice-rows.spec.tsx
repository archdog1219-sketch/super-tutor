import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'


import { QuestionCard } from '@/features/sat/practice/QuestionCard'
import type { PublicQuestion } from '@/features/sat/types'


const letters = ['A', 'B', 'C', 'D']
const textQuestion: PublicQuestion = {
  id: 't1', skill_id: 'linear-functions', kind: 'mcq', difficulty: 'easy', stem_latex: 'Solve.',
  choices: letters.map(label => ({ label, text_latex: `option ${label}` })),
}
const pictureRows: PublicQuestion = {
  id: 'p1', skill_id: 'linear-functions', kind: 'mcq', difficulty: 'easy', stem_latex: 'Solve.',
  image: true, choice_images: true,
  choices: letters.map(label => ({ label, text_latex: '' })),
}
const wholePicture: PublicQuestion = { ...pictureRows, id: 'p2', choice_images: false }

it('selects a text answer from anywhere on its row', () => {
  const onSubmit = vi.fn()
  render(<QuestionCard question={textQuestion} onSubmit={onSubmit} />)
  fireEvent.click(screen.getByText('option C'))
  expect(screen.getByRole('radio', { name: /option C/ })).toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  expect(onSubmit).toHaveBeenCalledWith('C', expect.any(Number))
})

it('shows a picture question as the stem plus four answer rows, not the whole picture and letter tiles', () => {
  render(<QuestionCard question={pictureRows} onSubmit={vi.fn()} />)
  expect(screen.getByAltText('Question')).toHaveAttribute('src', '/api/bank/image/p1/question/stem')
  for (const l of letters)
    expect(screen.getByAltText(`Choice ${l}`)).toHaveAttribute('src', `/api/bank/image/p1/question/${l}`)
  expect(screen.getAllByRole('radio')).toHaveLength(4)
})

it('selects a picture answer by clicking the answer itself', () => {
  const onSubmit = vi.fn()
  render(<QuestionCard question={pictureRows} onSubmit={onSubmit} />)
  fireEvent.click(screen.getByAltText('Choice B'))
  expect(screen.getByRole('radio', { name: /Choice B/ })).toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
  expect(onSubmit).toHaveBeenCalledWith('B', expect.any(Number))
})

it('crosses a whole answer out, picture or text, and brings it back', () => {
  for (const q of [textQuestion, pictureRows]) {
    const { unmount } = render(<QuestionCard question={q} onSubmit={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Eliminate answers' }))
    expect(screen.queryByTestId('strike-B')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Eliminate choice B' }))
    expect(screen.getByTestId('strike-B')).toBeInTheDocument()
    expect(screen.getByTestId('row-B')).toHaveAttribute('data-eliminated', 'true')
    expect(screen.getByTestId('row-C')).toHaveAttribute('data-eliminated', 'false')
    fireEvent.click(screen.getByRole('button', { name: 'Restore choice B' }))
    expect(screen.queryByTestId('strike-B')).toBeNull()
    unmount()
    window.localStorage.clear() // the eliminate tool is remembered between questions on purpose
  }
})

it('an eliminated answer can still be chosen', () => {
  render(<QuestionCard question={textQuestion} onSubmit={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Eliminate answers' }))
  fireEvent.click(screen.getByRole('button', { name: 'Eliminate choice B' }))
  fireEvent.click(screen.getByText('option B'))
  expect(screen.getByRole('radio', { name: /option B/ })).toBeChecked()
})

it('falls back to the whole picture with letter tiles when it cannot be split', () => {
  render(<QuestionCard question={wholePicture} onSubmit={vi.fn()} />)
  expect(screen.getByAltText('Question')).toHaveAttribute('src', '/api/bank/image/p2/question')
  expect(screen.queryByAltText('Choice A')).toBeNull()
  expect(screen.getAllByRole('radio')).toHaveLength(4)
})

it('puts the question on one side and the answers on the other, like the real test', () => {
  const q = { id: 'x1', skill_id: 'circles', kind: 'mcq', difficulty: 'easy', stem_latex: 'What is $x$?', image: true, choice_images: true, choices: ['A', 'B', 'C', 'D'].map(label => ({ label, text_latex: '' })) } as never
  render(<QuestionCard question={q} onSubmit={() => undefined} />)
  const split = screen.getByTestId('split')
  expect(split.className).toContain('md:grid-cols-')
  const [left, right] = Array.from(split.children) as HTMLElement[]
  expect(left.querySelector('img[alt="Question"]')).not.toBeNull()
  expect(right.querySelector('input[type="radio"]')).not.toBeNull()
  expect(left.querySelector('input[type="radio"]')).toBeNull()
})

import { needsStack } from '@/features/sat/practice/QuestionCard'

it('stacks the answers under the question when a long answer would not fit beside it at the common picture scale', () => {
  expect(needsStack(400, [120, 150, 90, 200])).toBe(false)      // short answers sit beside the question
  expect(needsStack(400, [120, 150, 90, 420])).toBe(true)       // one long answer: all at the same size, under the question
  expect(needsStack(700, [100])).toBe(true)                      // a wide question picture
  expect(needsStack(null, [])).toBe(false)
})
