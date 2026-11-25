/** The UI is exported as plain files and served by the local Python server, so the app needs no Node at run time. */
const dev = process.env.NODE_ENV !== 'production'

/** @type {import('next').NextConfig} */
export default {
  output: dev ? undefined : 'export',
  trailingSlash: true,
  images: { unoptimized: true },
  // During development the API runs on its own port; in the packaged app both share one origin.
  ...(dev ? { rewrites: async () => [{ source: '/api/:path*', destination: 'http://127.0.0.1:18801/api/:path*' }] } : {}),
}
