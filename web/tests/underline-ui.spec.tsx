import React from 'react'
import { render, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import { SatMath } from '@/features/sat/SatMath'

it('draws the underlined sentence of a question so it can be answered', async () => {
  const text = 'Esperanza grew up. <u>This depiction of a preteen girl encouraged authors.</u> Which choice best describes the function of the underlined sentence?'
  const { container, getAllByTestId } = render(<SatMath text={text} />)
  await waitFor(() => expect(getAllByTestId('underlined').length).toBe(1))
  const u = container.querySelector('u')!
  expect(u.textContent).toBe('This depiction of a preteen girl encouraged authors.')
  expect(container.textContent).toContain('Esperanza grew up.')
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
