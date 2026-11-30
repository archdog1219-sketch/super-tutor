import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { QuestionCard } from '@/features/sat/practice/QuestionCard'

const base = {
  id: 'cb-1', skill_id: 'command-of-evidence', kind: 'mcq', difficulty: 'easy', section: 'rw', stem_latex: 'Which choice most effectively uses data from the table to complete the comparison?',
  passage_latex: 'Looking at the table, the total area of Nambé Pueblo is \\_\\_\\_\\_\\_\\_',
  choices: [{ label: 'A', text_latex: '47.3 square miles.' }, { label: 'B', text_latex: '32.4 square miles.' }],
}

it('shows the graph as a picture above real text, with the answers as real text too', () => {
  render(<QuestionCard question={{ ...base, figure: true } as never} onSubmit={vi.fn()} />)
  const img = screen.getByTestId('figure') as HTMLImageElement
  expect(img.src).toContain('/bank/image/cb-1/figure')
  expect(screen.getByText(/Looking at the table/)).toBeInTheDocument()
  expect(screen.getByText('47.3 square miles.')).toBeInTheDocument()
  fireEvent.click(screen.getByLabelText(/32.4 square miles/))
  expect(screen.getByRole('button', { name: 'Submit' })).toBeEnabled()
})

it('a question without a graph shows no picture', () => {
  render(<QuestionCard question={base as never} onSubmit={vi.fn()} />)
  expect(screen.queryByTestId('figure')).toBeNull()
})
