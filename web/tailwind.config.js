/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'media',
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}', './features/**/*.{ts,tsx}'],
  theme: { extend: { fontFamily: { sans: ['var(--font-sans)'], serif: ['var(--font-serif)'] } } },
  plugins: [],
}
