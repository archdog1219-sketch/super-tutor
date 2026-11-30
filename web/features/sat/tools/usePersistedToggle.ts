import { useCallback, useState } from 'react'

const read = (key: string): boolean => {
  try {
    return typeof window !== 'undefined' && window.localStorage.getItem(key) === '1'
  } catch {
    return false
  }
}

/** An on/off setting that is remembered between questions (and between visits). Storage being unavailable just means it resets. */
export function usePersistedToggle(key: string): [boolean, (next: boolean | ((prev: boolean) => boolean)) => void] {
  const [on, setOn] = useState(() => read(key))
  const set = useCallback(
    (next: boolean | ((prev: boolean) => boolean)) => {
      setOn(prev => {
        const value = typeof next === 'function' ? next(prev) : next
        try {
          window.localStorage.setItem(key, value ? '1' : '0')
        } catch {
          /* private window or blocked storage: keep it for this session only */
        }
        return value
      })
    },
    [key]
  )
  return [on, set]
}
