import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import { SatMath } from '@/features/sat/SatMath'

const text = 'For the linear function ![equation](/api/bank/image/cb-1/eq0?h=1.766&v=-0.25) , the graph of ![equation](/api/bank/image/cb-1/eq1?h=2.288&v=-0.65)  in the xy-plane. Which equation defines it?'

it('shows each equation as a small picture inside the sentence, sized and raised to match the words', async () => {
  const { container } = render(<SatMath text={text} />)
  await waitFor(() => expect(screen.getAllByTestId('equation')).toHaveLength(2))
  const [first, second] = screen.getAllByTestId('equation') as HTMLImageElement[]
  expect(first.getAttribute('src')).toBe('/api/bank/image/cb-1/eq0?h=1.766&v=-0.25')
  expect(first.style.height).toBe('1.766em')
  expect(first.style.verticalAlign).toBe('-0.25em')
  expect(second.style.height).toBe('2.288em')
  // the words around them are real text that can be selected
  expect(container.textContent).toContain('For the linear function')
  expect(container.textContent).toContain('Which equation defines it?')
  expect(container.querySelectorAll('p').length).toBe(1)   // inline, not on lines of their own
})

it('only draws pictures from the question bank, and ignores any other image address', async () => {
  const { container } = render(<SatMath text="See ![x](https://example.com/track.png) and ![y](/api/other/thing.png) here." />)
  await waitFor(() => expect(container.textContent).toContain('See'))
  expect(container.querySelectorAll('img')).toHaveLength(0)
})

it('a picture with a silly size is shown at its natural size instead of breaking the page', async () => {
  render(<SatMath text="x ![e](/api/bank/image/cb-1/eq0?h=999&v=0) y" />)
  const img = (await screen.findByTestId('equation')) as HTMLImageElement
  expect(img.style.height).toBe('')
})
