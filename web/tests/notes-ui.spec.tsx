import React from 'react'
import { render, waitFor } from '@testing-library/react'
import { expect, it } from 'vitest'
import { SatMath } from '@/features/sat/SatMath'

it('shows the notes of a rhetorical synthesis question as real bullet points', async () => {
  const text = 'While researching a topic, a student has taken the following notes:\n\n- Fact one.\n- Fact two.\n- Fact three.'
  const { container } = render(<SatMath text={text} />)
  await waitFor(() => expect(container.querySelectorAll('li').length).toBe(3))
  expect(container.querySelector('ul')).not.toBeNull()
})
