import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { OfficialExplanation } from '../features/sat/practice/OfficialExplanation'

const result = { attempt_id: 'a1', correct: false, correct_answer: 'B', rationale_text: null, rationale_image: true }

describe('a picture explanation', () => {
  it('can be opened large, outside the narrow panel it sits in, and closed again', () => {
    const { container } = render(<OfficialExplanation questionId="q1" result={result as never} />)
    expect(screen.queryByRole('dialog')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /enlarge/i }))
    const dialog = screen.getByRole('dialog')
    expect(container.contains(dialog)).toBe(false)
    expect(dialog.querySelector('img')?.getAttribute('src')).toContain('q1')
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /enlarge/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})
