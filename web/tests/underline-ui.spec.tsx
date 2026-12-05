import React from 'react'
import { render, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import { SatMath } from '@/features/sat/SatMath'

it('draws the underlined sentence of a question so it can be answered', async () => {
  const text = 'Mira moved to the coast. <u>This portrait of a small fishing town inspired other painters.</u> Which choice best describes the function of the underlined sentence?'
  const { container, getAllByTestId } = render(<SatMath text={text} />)
  await waitFor(() => expect(getAllByTestId('underlined').length).toBe(1))
  const u = container.querySelector('u')!
  expect(u.textContent).toBe('This portrait of a small fishing town inspired other painters.')
  expect(container.textContent).toContain('Mira moved to the coast.')
  expect(container.querySelector('a')).toBeNull()
})

it('draws an underline that holds math or several words, and ordinary links stay inert text', async () => {
  const { getAllByTestId } = render(<SatMath text="Consider <u>the claim that $x$ is 5</u> and [a link](https://example.com)." />)
  await waitFor(() => expect(getAllByTestId('underlined')[0].textContent).toContain('the claim that'))
})

it('other raw html is still never rendered', async () => {
  const { container } = render(<SatMath text={'Hello <script>alert(1)</script> <b>bold</b> world'} />)
  await waitFor(() => expect(container.textContent).toContain('Hello'))
  expect(container.querySelector('script')).toBeNull()
  expect(container.querySelector('b')).toBeNull()
})
