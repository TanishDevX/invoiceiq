/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          'Inter',
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          'Roboto',
          '"Helvetica Neue"',
          'Arial',
          'sans-serif',
        ],
      },
      colors: {
        slate: {
          50: '#f8fafc',
          100: '#f1f5f9',
          200: '#e2e8f0',
          300: '#cbd5e1',
          400: '#94a3b8',
          500: '#64748b',
          600: '#475569',
          700: '#334155',
          800: '#1e293b',
          900: '#0f172a',
        },
        decision: {
          approve: { DEFAULT: '#10b981', light: '#ecfdf5', border: '#a7f3d0', text: '#065f46' },
          review:  { DEFAULT: '#f59e0b', light: '#fffbeb', border: '#fde68a', text: '#78350f' },
          hold:    { DEFAULT: '#0284c7', light: '#f0f9ff', border: '#bae6fd', text: '#0369a1' },
          reject:  { DEFAULT: '#f43f5e', light: '#fff1f2', border: '#fecdd3', text: '#881337' },
        },
      },
    },
  },
  plugins: [],
}
