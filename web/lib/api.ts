/** One place that knows where the local server is. In the packaged app the page and the API share an origin. */
const BASE = process.env.NEXT_PUBLIC_API_BASE ?? ''

export const apiUrl = (path: string) => `${BASE}${path}`
export const apiFetch = (url: string, init?: RequestInit) => fetch(url, init)
