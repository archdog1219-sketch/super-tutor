/** @type {import('tailwindcss').Config} */
module.exports = {
  // dark follows the toggle (data-theme) and, until it is used, the system setting
  darkMode: ['variant', ['@media (prefers-color-scheme: dark) { &:not([data-theme="light"] *) }', '&:is([data-theme="dark"] *)']],
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}', './features/**/*.{ts,tsx}'],
  theme: { extend: { fontFamily: { sans: ['var(--font-sans)'], serif: ['var(--font-serif)'] }, borderColor: { DEFAULT: 'var(--border)' } } },
  plugins: [],
}
