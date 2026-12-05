import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { QuestionCard } from '@/features/sat/practice/QuestionCard'

const base = {
  id: 'cb-1', skill_id: 'command-of-evidence', kind: 'mcq', difficulty: 'easy', section: 'rw', stem_latex: 'Which choice best completes the sentence using the table?',
  passage_latex: 'According to the table, the surface area of Fenwick Lake is \\_\\_\\_\\_\\_\\_',
  choices: [{ label: 'A', text_latex: '51.8 square miles.' }, { label: 'B', text_latex: '27.9 square miles.' }],
}

it('shows the graph as a picture above real text, with the answers as real text too', () => {
  render(<QuestionCard question={{ ...base, figure: true } as never} onSubmit={vi.fn()} />)
  const img = screen.getByTestId('figure') as HTMLImageElement
  expect(img.src).toContain('/bank/image/cb-1/figure')
  expect(screen.getByText(/According to the table/)).toBeInTheDocument()
  expect(screen.getByText('51.8 square miles.')).toBeInTheDocument()
  fireEvent.click(screen.getByLabelText(/27.9 square miles/))
  expect(screen.getByRole('button', { name: 'Submit' })).toBeEnabled()
})

it('a question without a graph shows no picture', () => {
  render(<QuestionCard question={base as never} onSubmit={vi.fn()} />)
  expect(screen.queryByTestId('figure')).toBeNull()
})
